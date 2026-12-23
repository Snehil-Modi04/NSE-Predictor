"""Bounded parser subprocess entry point."""
import json
import sys

from .parser import MAX_BYTES, ExtractionError, extract_pdf
from .profiles import PROFILES, load_profile

if __name__ == "__main__":
    try:
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        p = load_profile(json.loads(sys.argv[sys.argv.index("--profile-json")+1])) if "--profile-json" in sys.argv else PROFILES[sys.argv[1]]
        if p.symbol != sys.argv[1]:
            raise ValueError("Profile issuer mismatch")
        print(json.dumps(extract_pdf(data, p, include_comparatives="--all-quarters" in sys.argv[2:]), ensure_ascii=False))
    except (ExtractionError, KeyError, ValueError, TypeError):
        raise SystemExit(2)
