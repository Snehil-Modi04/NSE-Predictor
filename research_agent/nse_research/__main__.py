"""Local CLI. Only explicit approved input paths, no autonomous network access."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

from . import store
from .parser import MAX_BYTES, PARSER_VERSION
from .profiles import PROFILES


def read_pdf(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if not raw.startswith(b"%PDF-") or len(raw) > MAX_BYTES:
        raise ValueError("Invalid or oversized PDF")
    return raw


def extract_isolated(raw, symbol):
    # Separate process limits time and inherited environment. Full OS sandboxing is
    # deferred before any service accepts untrusted external PDFs.
    p = subprocess.run([sys.executable, "-m", "nse_research.worker", symbol], input=raw,
                       capture_output=True, timeout=25, check=False,
                       env={"PATH": os.defpath, "PYTHONIOENCODING": "utf-8"})
    if p.returncode != 0 or len(p.stdout) > 65536:
        raise ValueError("Parser rejected the PDF; no financial observations imported")
    return json.loads(p.stdout)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--data-dir", default=str(Path.home()/".local/share/nse-research-agent"))
    sub = a.add_subparsers(dest="cmd", required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("symbol", choices=PROFILES)
    ingest.add_argument("pdf", type=Path)
    ingest.add_argument("--authorization", required=True, help="Record basis for authorized local processing")
    ingest.add_argument("--retain-pdf", action="store_true", help="Only when permission also covers a private archival copy")
    review = sub.add_parser("review")
    review.add_argument("pdf", type=Path)
    review.add_argument("attestation", type=Path)
    compare = sub.add_parser("compare")
    compare.add_argument("--as-of", default=None)
    compare.add_argument("--mode", choices=("observed","public"), default="observed")
    compare.add_argument("--format", choices=("json","markdown"), default="json")
    revoke = sub.add_parser("revoke")
    revoke.add_argument("document_id")
    args = a.parse_args(argv)
    try:
        if args.cmd == "ingest":
            raw = read_pdf(args.pdf)
            extracted = extract_isolated(raw, args.symbol)
            doc, added = store.import_document(args.data_dir, PROFILES[args.symbol], raw, extracted,
                                               parser_version=PARSER_VERSION, authorization=args.authorization,
                                               retain=args.retain_pdf)
            result = store.candidate_report(args.data_dir, doc)
            result["inserted"] = added
        elif args.cmd == "review":
            result = {"review_id": store.approve(args.data_dir, read_pdf(args.pdf),
                                                store.read_json(args.attestation))}
        elif args.cmd == "compare":
            result = store.compare(args.data_dir, as_of=args.as_of or store.now(), mode=args.mode)
            schema = store.read_json(Path(__file__).resolve().parents[1]/"contracts/research.schema.json")
            Draft202012Validator(schema, format_checker=FormatChecker()).validate(result)
        else:
            store.revoke(args.data_dir, args.document_id)
            result = {"status": "excluded"}
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError, sqlite3.Error, ValidationError) as exc:
        print(f"Research request failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    if args.cmd == "compare" and args.format == "markdown":
        from .render import markdown
        print(markdown(result))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
