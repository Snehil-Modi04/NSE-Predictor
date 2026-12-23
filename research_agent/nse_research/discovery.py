"""Phase 1C: offline registry and filing discovery from authorized manifests."""
import csv
import hashlib
import io
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

def valid_isin(value):
    if not isinstance(value, str) or not re.fullmatch(r"IN[A-Z0-9]{9}[0-9]", value):
        return False
    digits = ''.join(str(int(c, 36)) if c.isalpha() else c for c in value)
    return sum(sum(map(int, str(int(c)*(2 if i%2 else 1))))
               for i,c in enumerate(reversed(digits))) % 10 == 0

def registry(raw):
    """Read NSE equity-list CSV; do not infer historical membership."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    headers = [h.strip().upper() for h in (reader.fieldnames or [])]
    if len(headers) != len(set(headers)) or not {"SERIES", "ISIN NUMBER", "SYMBOL", "NAME OF COMPANY"} <= set(headers):
        raise ValueError("invalid registry headers")
    out, symbols = {}, set()
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("malformed registry row")
        row = {k.strip().upper(): v.strip() for k,v in row.items()}
        if row.get("SERIES") not in {"EQ", "BE", "BZ"}:
            continue
        isin, symbol = row["ISIN NUMBER"], row["SYMBOL"]
        if not valid_isin(isin) or not symbol or isin in out or symbol in symbols:
            raise ValueError("invalid or duplicate equity identity")
        out[isin] = {"symbol": symbol, "name": row["NAME OF COMPANY"], "series": row["SERIES"]}
        symbols.add(symbol)
    if not out:
        raise ValueError("empty equity registry")
    return out

def discover(rows, companies, allowed_hosts):
    """Normalize an authorized provider manifest; URLs are not fetched here."""
    seen = set()
    for row in rows:
        isin, url = row["isin"], row["url"]
        parsed = urlsplit(url)
        if (isin not in companies or parsed.scheme != "https"
            or parsed.hostname not in allowed_hosts or parsed.username
            or parsed.password or parsed.port not in (None,443)
            or parsed.fragment):
            raise ValueError("unapproved filing identity or URL")
        key = (isin, url)
        if key not in seen:
            seen.add(key)
            yield {"isin": isin, "url": url, "status": "unverified"}

def receipt(raw, isin, url, authorization):
    """Metadata only: not proof of authenticity or public availability."""
    if not valid_isin(isin) or not authorization.strip() or not raw:
        raise ValueError("missing identity, bytes or authorization")
    return {"isin": isin, "url": url, "sha256": hashlib.sha256(raw).hexdigest(),
            "size": len(raw), "received_at": datetime.now(timezone.utc).isoformat(),
            "authorization": authorization, "status": "unverified"}
