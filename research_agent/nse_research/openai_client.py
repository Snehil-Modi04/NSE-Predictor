"""Optional OpenAI Responses provider. Fixed endpoint; key only from environment."""
import http.client
import json
import os
from time import monotonic

from jsonschema import Draft202012Validator, ValidationError

from .ollama_client import OllamaPlanner, strict_json, PROMPT_VERSION

OPENAI_MODEL = "gpt-6.1-terra"
MAX_BYTES = 262144


def provider_schema(schema):
    # Keep full validation locally; send portable supported strict-schema subset.
    if isinstance(schema, list):
        return [provider_schema(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    result = {k: provider_schema(v) for k, v in schema.items()
              if k not in ("uniqueItems", "minItems", "maxItems", "pattern", "minLength", "maxLength")}
    if "enum" in result and "type" not in result and all(isinstance(x, str) for x in result["enum"]):
        result["type"] = "string"
    return result


def api_request(payload, key, timeout=60):
    conn = http.client.HTTPSConnection("api.openai.com", 443, timeout=timeout)
    deadline = monotonic() + timeout
    try:
        conn.request("POST", "/v1/responses", body=json.dumps(payload, allow_nan=False),
                     headers={"Authorization": "Bearer " + key, "Content-Type":"application/json",
                              "Connection":"close"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("OpenAI API request failed (HTTP %d)" % response.status)
        data = bytearray()
        while True:
            if monotonic() >= deadline:
                raise TimeoutError("OpenAI request timed out")
            if conn.sock is not None:
                conn.sock.settimeout(max(.01, deadline-monotonic()))
            part = response.read1(min(8192, MAX_BYTES+1-len(data)))
            if not part:
                break
            data.extend(part)
            if len(data) > MAX_BYTES:
                raise ValueError("Oversized API response")
        return strict_json(bytes(data))
    except http.client.HTTPException as exc:
        raise RuntimeError("Invalid API response") from exc
    finally:
        conn.close()


class OpenAIPlanner(OllamaPlanner):
    """Shares plan/select contracts with local provider; no Ollama transport."""
    def __init__(self, model=OPENAI_MODEL, *, allow_cloud_evidence=False, request=api_request, max_calls=150):
        if model != OPENAI_MODEL or not 1 <= max_calls <= 150:
            raise ValueError("Unsupported API model or request budget")
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not key or "\r" in key or "\n" in key:
            raise RuntimeError("Configure OPENAI_API_KEY in your local environment")
        self.model, self.request, self._key = model, request, key
        self.allow_cloud_evidence = allow_cloud_evidence is True
        self.max_calls, self.calls = max_calls, 0
        self.provenance = {"provider":"openai", "model":model, "prompt_version":PROMPT_VERSION,
                           "cloud_evidence":self.allow_cloud_evidence, "requests":0,
                           "input_tokens":0, "output_tokens":0}

    def _chat(self, system, content, schema):
        if not isinstance(content, dict) or (set(content) != {"question"} and not self.allow_cloud_evidence):
            raise ValueError("External evidence transfer not authorized")
        if self.calls >= self.max_calls:
            raise RuntimeError("API request budget exhausted")
        encoded = json.dumps(content, ensure_ascii=False, allow_nan=False)
        if len(encoded.encode("utf-8")) > 24000:
            raise ValueError("API context budget exceeded")
        payload = {"model":self.model,"instructions":system,"input":encoded,
                   "text":{"format":{"type":"json_schema","name":"research_result","strict":True,
                                     "schema":provider_schema(schema)}},
                   "reasoning":{"effort":"none"},"max_output_tokens":1200,"store":False}
        self.calls += 1
        self.provenance["requests"] = self.calls
        response = self.request(payload, self._key)
        if not isinstance(response, dict) or response.get("status") != "completed" or response.get("error"):
            raise ValueError("Incomplete or failed OpenAI response")
        actual = response.get("model")
        if not isinstance(actual,str) or not (actual == self.model or actual.startswith(self.model+"-")):
            raise ValueError("Unexpected API model")
        self.provenance["reported_model"] = actual
        usage = response.get("usage") or {}
        for key in ("input_tokens","output_tokens"):
            n = usage.get(key)
            if type(n) is int and n >= 0:
                self.provenance[key] += n
        texts = []
        for item in response.get("output", []):
            if item.get("type") == "reasoning":
                continue
            if item.get("type") != "message" or item.get("status") != "completed":
                raise ValueError("Unexpected API output")
            for part in item.get("content",[]):
                if part.get("type") != "output_text" or not isinstance(part.get("text"),str):
                    raise ValueError("Refused or invalid API output")
                texts.append(part["text"])
        if len(texts) != 1:
            raise ValueError("Expected one structured API response")
        value = strict_json(texts[0])
        try:
            Draft202012Validator(schema).validate(value)
        except ValidationError as exc:
            raise ValueError("API output failed full local schema") from exc
        return value


def make_planner(openai_model=None, ollama_model="qwen2.5:7b", allow_cloud_evidence=False, *, verify_local=False, offline=False):
    if offline:
        if openai_model or allow_cloud_evidence:
            raise ValueError("Offline planning cannot use cloud inference or evidence")
        from .offline import OfflinePlanner
        return OfflinePlanner(), None
    if openai_model:
        model = OpenAIPlanner(openai_model, allow_cloud_evidence=allow_cloud_evidence)
        return model, model if allow_cloud_evidence else None
    if allow_cloud_evidence:
        raise ValueError("--allow-cloud-evidence requires --openai-model")
    planner = OllamaPlanner(ollama_model)
    if verify_local:
        planner._verify_local()
    return planner, planner


if __name__ == "__main__":
    # One small paid planning call, no source data, no secret output.
    import argparse
    p = argparse.ArgumentParser(description="Explicit one-call OpenAI connectivity smoke test")
    p.add_argument("--smoke", action="store_true", required=True)
    p.parse_args()
    planner = OpenAIPlanner(max_calls=1)
    from .agent import validate_proposal
    status, plan = validate_proposal(planner.plan("TCS revenue from operations for June 2025"))
    print(json.dumps({"status":status,"plan":plan,"usage":planner.provenance},indent=2))
