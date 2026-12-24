"""Local-only, confirmation-gated browser adapter for the v1 research agent."""
from __future__ import annotations

import argparse
import ipaddress
import json
import logging
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool

DEFAULT_PORT = 8765
MAX_BODY = 24 * 1024
MAX_PENDING = 16
PLAN_TTL = 300
INDEX_HTML = Path(__file__).parent / "v1_static" / "index.html"
LOG = logging.getLogger(__name__)
PLANNING_SOURCES = ("model", "offline", "offline_fallback")
FALLBACK_REASONS = ("invalid_plan", "scope_mismatch", "provider_unavailable", "provider_declined")


def _public_planning(trace) -> dict:
    """Only convey structured, non-private operational planning metadata."""
    if not isinstance(trace, dict):
        return {}
    source = trace.get("planning_source")
    if type(source) is not str or source not in PLANNING_SOURCES:
        return {}
    result = {"planning_source": source}
    reason = trace.get("fallback_reason")
    if source == "offline_fallback" and type(reason) is str and reason in FALLBACK_REASONS:
        result["fallback_reason"] = reason
    return result


class ProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    question: str = Field(min_length=1, max_length=1000)
    mode: Literal["observed", "public"] = "observed"
    as_of: str | None = Field(default=None, max_length=64)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question cannot be empty")
        return value.strip()

    @field_validator("as_of")
    @classmethod
    def validate_cutoff(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError("Cutoff must include a timezone")
        return parsed.astimezone(timezone.utc).isoformat()


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    proposal_id: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")
    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation required")
        return value


def _headers(nonce: str | None = None) -> dict[str, str]:
    csp = (
        "default-src 'none'; "
        f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; "
        if nonce else "default-src 'none'; "
    )
    return {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": csp + "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    }


class LoopbackGuard:
    """Reject non-loopback clients, DNS rebinding, cross-origin requests and oversize bodies."""

    def __init__(self, app, *, port: int):
        self.app = app
        self.hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def reject(status, message):
            await JSONResponse({"error": message}, status_code=status, headers=_headers())(
                scope, receive, send
            )

        async def guarded_send(message):
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message["headers"]}
                message["headers"] += [
                    (key.lower().encode(), val.encode()) for key, val in _headers().items()
                    if key.lower().encode() not in present
                ]
            await send(message)

        headers = {}
        for key, val in scope["headers"]:
            if key in (b"host", b"origin", b"content-length", b"content-type", b"sec-fetch-site"):
                if key in headers:
                    await reject(400, "Malformed request headers")
                    return
                headers[key] = val
        try:
            client = ipaddress.ip_address(scope.get("client", ("", 0))[0])
        except (ValueError, TypeError):
            await reject(403, "Loopback clients only")
            return
        host = headers.get(b"host", b"").decode("latin-1").lower()
        if not client.is_loopback or host not in self.hosts:
            await reject(403, "Loopback host required")
            return
        origin = headers.get(b"origin")
        if origin is not None and origin.decode("latin-1") != "http://" + host:
            await reject(403, "Cross-origin requests are not permitted")
            return
        if headers.get(b"sec-fetch-site") in (b"cross-site", b"same-site") and not (
            scope["method"] == "GET" and scope["path"] == "/"
        ):
            await reject(403, "Cross-origin requests are not permitted")
            return
        if scope["method"] not in ("GET", "POST"):
            await reject(405, "Method not allowed")
            return
        body = b""
        if scope["method"] == "POST":
            if headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower() != b"application/json":
                await reject(415, "JSON requests only")
                return
            length = headers.get(b"content-length")
            if length is not None:
                try:
                    if not length.isdigit() or int(length) > MAX_BODY:
                        raise ValueError
                except ValueError:
                    await reject(413, "Request body too large or invalid")
                    return
            messages = []
            size = 0
            while True:
                message = await receive()
                if message["type"] != "http.request":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > MAX_BODY:
                    await reject(413, "Request body too large")
                    return
                messages.append(chunk)
                if not message.get("more_body", False):
                    break
            body = b"".join(messages)
            if length is not None and int(length) != len(body):
                await reject(400, "Request length mismatch")
                return
            # Reject duplicate keys rather than let the JSON decoder silently overwrite.
            def unique(pairs):
                result = {}
                for key, val in pairs:
                    if key in result:
                        raise ValueError
                    result[key] = val
                return result

            try:
                json.loads(body, object_pairs_hook=unique)
            except (ValueError, UnicodeError, RecursionError):
                await reject(400, "Invalid or ambiguous JSON")
                return

            delivered = False

            async def bounded_receive():
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await receive()

            await self.app(scope, bounded_receive, guarded_send)
        else:
            await self.app(scope, receive, guarded_send)


def create_app(agent, *, method: str = "sparse", port: int = DEFAULT_PORT,
               clock=time.monotonic) -> FastAPI:
    """Create the browser API for an already configured ResearchAgent.

    The server, not the browser, retains the exact proposal. Confirmation is
    one-time, scoped to the input question, cutoff and evidence mode.
    """
    if not 1024 <= port <= 65535 or method not in ("sparse", "dense", "hybrid", "reranked"):
        raise ValueError("Invalid server configuration")
    app = FastAPI(title="NSE Intelligence Desk", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(LoopbackGuard, port=port)
    lock = threading.Lock()
    pending = {}
    index = INDEX_HTML.read_text(encoding="utf-8")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse({"error": "Invalid request fields. Check the displayed format."}, status_code=422)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        # Do not expose the exception, input, private path, or implementation trace.
        LOG.warning("Research UI internal error")
        return JSONResponse({"error": "The research request failed. Check the local setup."}, status_code=500, headers=_headers())

    @app.get("/", response_class=HTMLResponse)
    def home():
        nonce = secrets.token_urlsafe(24)
        return HTMLResponse(index.replace("__CSP_NONCE__", nonce), headers=_headers(nonce))

    @app.get("/api/status")
    def status():
        provenance = getattr(getattr(agent, "planner", None), "provenance", {}) or {}
        if not isinstance(provenance, dict):
            provenance = {}
        provider = provenance.get("provider", "ollama")
        if type(provider) is not str or provider not in ("ollama", "openai", "offline"):
            provider = "unknown"
        return {"method": method, "local_only": True, "plan_ttl_seconds": PLAN_TTL,
                "llm_provider": provider,
                "cloud_evidence": provider == "openai" and provenance.get("cloud_evidence") is True,
                "local_recovery": provider == "ollama" and getattr(agent, "allow_local_fallback", False) is True}

    def purge(now):
        for key in list(pending):
            if pending[key]["expires"] <= now:
                del pending[key]

    def propose_locked(payload):
        if not lock.acquire(blocking=False):
            return JSONResponse({"error": "Another research request is running. Please wait."}, status_code=429)
        try:
            purge(clock())
            as_of = payload.as_of or datetime.now(timezone.utc).isoformat()
            if datetime.fromisoformat(as_of) > datetime.now(timezone.utc):
                return JSONResponse({"error": "The cutoff cannot be in the future."}, status_code=422)
            from .offline import PUBLIC
            import re
            if re.search(PUBLIC, payload.question, re.I) and payload.mode != "public":
                return JSONResponse({"error": "Select public availability mode for this question."}, status_code=422)
            proposal = agent.propose(payload.question)
            result = {key: proposal.get(key) for key in ("status", "plan", "message")}
            result.update({"proposal_id": None, "as_of": as_of, "mode": payload.mode})
            planning = _public_planning(proposal.get("trace"))
            if planning:
                result["planning"] = planning
            if proposal["status"] == "planned":
                if len(pending) >= MAX_PENDING:
                    # Do not retrospectively change or silently execute an existing plan.
                    oldest = min(pending, key=lambda key: pending[key]["expires"])
                    del pending[oldest]
                ident = secrets.token_urlsafe(24)
                pending[ident] = {
                    "question": payload.question,
                    "plan": proposal["plan"], "mode": payload.mode,
                    "as_of": as_of, "expires": clock() + PLAN_TTL, "planning": planning,
                }
                result["proposal_id"] = ident
            return result
        except Exception:
            LOG.warning("Planner unavailable or invalid")
            return JSONResponse({"error": "Unable to plan with the configured model. Check provider setup."}, status_code=503)
        finally:
            lock.release()

    @app.post("/api/plan")
    async def plan(payload: ProposalRequest):
        return await run_in_threadpool(propose_locked, payload)

    def execute_locked(payload):
        if not lock.acquire(blocking=False):
            return JSONResponse({"error": "Another research request is running. Please wait."}, status_code=429)
        try:
            purge(clock())
            item = pending.pop(payload.proposal_id, None)
            if item is None:
                return JSONResponse({"error": "This proposal expired or was already used. Create a new plan."}, status_code=409)
            options = {"mode": item["mode"], "as_of": item["as_of"]}
            if item["planning"].get("planning_source") == "offline_fallback":
                # A recovered plan already passed independent checks. Do not
                # risk a second failing or timed-out inference for highlights.
                options["select_evidence"] = False
            result = agent.execute_confirmed(item["question"], item["plan"], **options)
            # Only the public contract; no planner traces or private prompts.
            public = {key: result.get(key) for key in
                      ("status", "mode", "as_of", "results", "retrieval", "highlights")}
            if item["planning"]:
                public["planning"] = item["planning"]
            # Surface degradation only, using a type-checked operational allowlist.
            trace = result.get("trace")
            if isinstance(trace, dict):
                execution = {}
                if type(trace.get("retrieval_failed")) is bool:
                    execution["retrieval_failed"] = trace["retrieval_failed"]
                if trace.get("selection_status") in ("selected", "unavailable", "not_requested"):
                    execution["selection_status"] = trace["selection_status"]
                public["execution"] = execution
            return public
        except Exception:
            LOG.warning("Verified research execution failed")
            return JSONResponse({"error": "Unable to execute against the local evidence catalogue."}, status_code=503)
        finally:
            lock.release()

    @app.post("/api/execute")
    async def execute(payload: ConfirmRequest):
        return await run_in_threadpool(execute_locked, payload)

    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--method", choices=("sparse", "dense", "hybrid", "reranked"), default="sparse")
    parser.add_argument("--embedding-model")
    parser.add_argument("--reranker-model")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--openai-model", choices=("gpt-6.1-terra",))
    parser.add_argument("--offline", action="store_true", help="Use bounded local rules; no LLM or API calls")
    parser.add_argument("--strict-planner", action="store_true",
                        help="Disable local Ollama planning recovery (useful for model evaluation)")
    parser.add_argument("--allow-cloud-evidence", action="store_true")
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error("Use a port in the range 1024–65535")
    if args.method != "sparse" and not args.embedding_model:
        parser.error("The selected retrieval method requires --embedding-model")
    if args.method == "reranked" and not args.reranker_model:
        parser.error("Reranked retrieval requires --reranker-model")
    from .agent import ResearchAgent
    from .ollama_client import OllamaPlanner
    import uvicorn

    dense = reranker = None
    if args.method != "sparse":
        from .local_models import LocalDense, LocalReranker
        dense = LocalDense(args.embedding_model)
        if args.method == "reranked":
            reranker = LocalReranker(args.reranker_model)
    from .openai_client import make_planner
    planner, selector = make_planner(args.openai_model, args.model, args.allow_cloud_evidence, offline=args.offline)
    agent = ResearchAgent(args.data_dir, planner=planner, method=args.method, dense=dense,
                          reranker=reranker, selector=selector,
                          allow_local_fallback=not args.strict_planner and not args.offline and not args.openai_model)
    app = create_app(agent, method=args.method, port=args.port)
    # One process/worker so the inference lock and confirmed plan store are global.
    # Never expose this local portfolio interface as a public network service.
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1,
                proxy_headers=False, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
