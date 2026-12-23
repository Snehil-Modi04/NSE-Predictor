"""Bounded parser subprocess entry point."""
import json
import sys

from .parser import MAX_BYTES, ExtractionError, extract_pdf
from .profiles import PROFILES

if __name__ == "__main__":
    try:
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        print(json.dumps(extract_pdf(data, PROFILES[sys.argv[1]]), ensure_ascii=False))
    except (ExtractionError, KeyError):
        raise SystemExit(2)
