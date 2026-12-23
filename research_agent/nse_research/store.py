"""Append-only pilot catalogue with receipt-time and review-time filtering."""
from contextlib import closing, contextmanager
import fcntl
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import os
import sqlite3

from .profiles import METRICS, PERIOD_END, PROFILES, quarter_columns, WINDOW, quarter_start, load_profile, profile_spec
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
APP_ID = 0x4E534552
ROOT = Path(__file__).resolve().parents[2]
TERMS = {
    "TCS": "https://www.tcs.com/who-we-are/legal/legal-disclaimer",
    "INFY": "https://www.infosys.com/terms-of-use.html",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def clock(value):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("Offset-aware timestamp required")
    return t.astimezone(timezone.utc).isoformat(timespec="microseconds")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def read_json(path):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError("Duplicate JSON key")
            out[k] = v
        return out
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=unique)


def _location(data_dir):
    root = Path(data_dir).expanduser().resolve()
    if root == ROOT or ROOT in root.parents:
        raise ValueError("Choose a private research data directory outside this checkout")
    db = root / "research.sqlite3"
    if db.is_symlink():
        raise ValueError("Unexpected database symlink")
    return root, db


def _private(path):
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Research directory/database must be owned by you with no group or other access")


def connect(data_dir, *, write=False):
    root, path = _location(data_dir)
    if write:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        _private(root)
        if not path.exists():
            path.touch(mode=0o600, exist_ok=True)
        _private(path)
        db = sqlite3.connect(path, timeout=5)
    else:
        _private(root)
        _private(path)
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        app = db.execute("PRAGMA application_id").fetchone()[0]
        v = db.execute("PRAGMA user_version").fetchone()[0]
        if write and app == v == 0 and not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('table','view','trigger')"
        ).fetchone():
            guards = " ".join(
                f"CREATE TRIGGER {name}_{op.lower()} BEFORE {op} ON {name} "
                "BEGIN SELECT RAISE(ABORT,'Append-only catalogue'); END;"
                for name in ("documents", "candidates", "reviews", "revocations")
                for op in ("UPDATE", "DELETE")
            )
            db.executescript(f"""
                BEGIN IMMEDIATE;
                PRAGMA application_id={APP_ID};
                PRAGMA user_version={SCHEMA_VERSION};
                CREATE TABLE documents (
                    id TEXT PRIMARY KEY, symbol TEXT NOT NULL,
                    sha256 TEXT UNIQUE NOT NULL, received_at TEXT NOT NULL,
                    metadata TEXT NOT NULL, permission TEXT NOT NULL,
                    raw BLOB
                );
                CREATE INDEX doc_time ON documents(symbol,received_at);
                CREATE TABLE candidates (
                    document_id TEXT NOT NULL REFERENCES documents(id),
                    metric TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(document_id,metric)
                );
                CREATE TABLE reviews (
                    document_id TEXT PRIMARY KEY REFERENCES documents(id),
                    id TEXT UNIQUE NOT NULL, reviewed_at TEXT NOT NULL,
                    attestation TEXT NOT NULL
                );
                CREATE TABLE revocations (
                    document_id TEXT PRIMARY KEY REFERENCES documents(id),
                    revoked_at TEXT NOT NULL
                );
                {guards}
                COMMIT;
            """)
        elif (app, v) != (APP_ID, SCHEMA_VERSION):
            raise ValueError("Unrecognized research catalogue")
        expected = {f"{table}_{op}" for table in ("documents", "candidates", "reviews", "revocations")
                    for op in ("update", "delete")}
        if not expected <= {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}:
            raise ValueError("Catalogue integrity guards missing")
        if not write:
            db.execute("PRAGMA query_only=ON")
        return db
    except Exception:
        db.close()
        raise


@contextmanager
def catalogue(data_dir, *, write=False):
    """Serialize all supported CLI catalogue reads/writes on the private directory."""
    root, _ = _location(data_dir)
    if write:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private(root)
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        with closing(connect(data_dir, write=write)) as db:
            yield db
    finally:
        os.close(fd)


def _id(prefix, symbol, sha, suffix=""):
    return f"{prefix}-{symbol}-{sha}{suffix}"


def import_document(data_dir, profile, raw, extracted, *, parser_version, authorization, retain=False, supersedes=None):
    from .parser import number, MAX_BYTES
    sha = digest(raw)
    if not authorization.strip() or len(authorization) > 500 or not raw.startswith(b"%PDF-") or len(raw) > MAX_BYTES:
        raise ValueError("Document use authorization and valid receipt required")
    doc_id = _id("doc", profile.symbol, sha)
    if not isinstance(extracted,list) or not extracted:
        raise ValueError("Empty extraction")
    extended = "period_end" in extracted[0]
    mapping = dict((q,j) for j,q in quarter_columns(profile))
    all_periods = tuple(mapping)
    periods = all_periods if extended and len(extracted)>2 else all_periods[:1]
    slots = [(c.get("period_end", PERIOD_END), c["metric"]) for c in extracted]
    if sorted(slots) != sorted((period, metric) for period in periods for metric in METRICS):
        raise ValueError("Incomplete or duplicate extraction")
    if profile != load_profile(profile_spec(profile)) or not re.fullmatch(r"pilot1b?-pdfplumber-[A-Za-z0-9_.-]+", parser_version):
        raise ValueError("Unrecognized source profile or parser")
    for c in extracted:
        if set(c) != ({"metric","page","table","parent","row","column","value","raw_value","raw_unit","unit","bbox"} | ({"period_end"} if extended else set())):
            raise ValueError("Malformed extracted candidate")
        owner = c["metric"] == "profit_owners"
        if (c["page"] != profile.page or c["table"] != profile.table or c["column"] != profile.headers[mapping[c.get("period_end", PERIOD_END)]]
            or c["row"] != (profile.owner if owner else "revenue from operations")
            or c["parent"] != (profile.parent if owner else "income statement")
            or c["raw_unit"] != "INR_crore" or c["unit"] != "INR_crore"
            or c["value"] != number(c["raw_value"])
            or not isinstance(c["bbox"], list) or len(c["bbox"]) != 4
            or not all(type(x) in (float,int) and 0 <= x <= 20000 for x in c["bbox"])
            or c["bbox"][0] >= c["bbox"][2] or c["bbox"][1] >= c["bbox"][3]):
            raise ValueError("Candidate fails source-profile validation")
    with catalogue(data_dir, write=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT id,symbol FROM documents WHERE sha256=?", (sha,)).fetchone()
        if old:
            if old["symbol"] != profile.symbol:
                raise ValueError("Same bytes already registered to a different issuer")
            old_slots = {r[0] for r in db.execute("SELECT metric FROM candidates WHERE document_id=?", (old["id"],))}
            new_slots = {slot_key(c) for c in extracted}
            prior = json.loads(db.execute("SELECT metadata FROM documents WHERE id=?", (old["id"],)).fetchone()[0])
            old_payloads = {r[0]:r[1] for r in db.execute("SELECT metric,payload FROM candidates WHERE document_id=?", (old["id"],))}
            if (old_slots != new_slots or prior["supersedes"] != supersedes or prior["parser_version"] != parser_version
                or prior["source_url"] != profile.url or old_payloads != {slot_key(c):canonical(c) for c in extracted}):
                raise ValueError("Existing document has a different immutable coverage or correction registration; use another private catalogue for comparative re-import")
            return old["id"], False
        # Conservative local observation time. The caller cannot supply a historical receipt.
        received_at = clock(now())
        if supersedes is not None:
            prior = db.execute("""SELECT d.symbol,d.metadata,r.reviewed_at FROM documents d
                                  JOIN reviews r ON d.id=r.document_id
                                  WHERE d.id=? AND d.id NOT IN (SELECT document_id FROM revocations)""", (supersedes,)).fetchone()
            if not prior or prior["symbol"] != profile.symbol or prior["reviewed_at"] > received_at:
                raise ValueError("Correction predecessor must be an eligible reviewed document of the same issuer")
            prior_meta = json.loads(prior["metadata"])
            prior_slots = {r[0] for r in db.execute("SELECT metric FROM candidates WHERE document_id=?", (supersedes,))}
            if prior_meta["source_url"] != profile.url or prior_slots != {slot_key(c) for c in extracted}:
                raise ValueError("Correction must match the prior source and entire covered slot set")
        metadata = dict(id=doc_id, issuer_id=profile.issuer_id, symbol=profile.symbol,
                        source_url=profile.url, sha256=sha, kind="correction" if supersedes else "results", published_bound=None,
                        precision="unknown", publication_proof=None, received_at=received_at,
                        rights_id=profile.rights_id, parser_version=parser_version, supersedes=supersedes)
        permission = dict(terms_url=TERMS[profile.symbol], authorization=authorization,
                          retention="private-copy" if retain else "metadata-only",
                          checked_at=received_at, origin="operator-attested-local-file", profile=profile_spec(profile))
        db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?)",
                   (doc_id, profile.symbol, sha, received_at, canonical(metadata),
                    canonical(permission), raw if retain else None))
        db.executemany("INSERT INTO candidates VALUES(?,?,?)",
                       [(doc_id, slot_key(c), canonical(c)) for c in extracted])
    return doc_id, True


def slot_key(cell):
    return cell["metric"] if "period_end" not in cell else cell["metric"]+"@"+cell["period_end"]


def review_keys(cell):
    return REVIEW_KEYS + (("period_end",) if "period_end" in cell else ())


REVIEW_KEYS = ("metric", "page", "table", "parent", "row", "column", "value", "unit")


def candidate_report(data_dir, document_id):
    with catalogue(data_dir) as db:
        row = db.execute("SELECT metadata FROM documents WHERE id=? AND id NOT IN (SELECT document_id FROM revocations)",
                         (document_id,)).fetchone()
        if not row:
            raise ValueError("Document unavailable")
        cells = [json.loads(r[0]) for r in db.execute(
            "SELECT payload FROM candidates WHERE document_id=? ORDER BY metric", (document_id,))]
        return dict(document=json.loads(row[0]), candidates=cells, status="candidate_only")


def approve(data_dir, raw, attestation, *, correction_notice=None):
    """Bind an operator's independent source check to the exact received bytes."""
    basic = {"document_id", "sha256", "reviewer", "source_url", "cells"}
    if set(attestation) not in (basic, basic | {"supersedes", "correction_proof"}):
        raise ValueError("Unexpected review fields")
    reviewer = attestation["reviewer"]
    if not isinstance(reviewer, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", reviewer):
        raise ValueError("Reviewer ID required")
    sha = digest(raw)
    if sha != attestation["sha256"]:
        raise ValueError("Review file hash mismatch")
    with catalogue(data_dir, write=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        doc_id = attestation["document_id"]
        row = db.execute("SELECT * FROM documents WHERE id=? AND id NOT IN (SELECT document_id FROM revocations)",
                         (doc_id,)).fetchone()
        if not row or row["sha256"] != sha:
            raise ValueError("No matching eligible document")
        metadata = json.loads(row["metadata"])
        if metadata["supersedes"]:
            if attestation.get("supersedes") != metadata["supersedes"]:
                raise ValueError("Correction review must explicitly attest predecessor")
            evidence = attestation.get("correction_proof")
            if not isinstance(evidence,dict) or set(evidence)!={"url","sha256","issuer","predecessor_sha256","replacement_sha256","slots","page"}:
                raise ValueError("Correction notice requires explicit identity and scope")
            proof = urlsplit(evidence["url"])
            host = "www.tcs.com" if row["symbol"]=="TCS" else "www.infosys.com"
            if (proof.scheme != "https" or proof.netloc not in (host,"nsearchives.nseindia.com","www.bseindia.com","www.nseindia.com")
                or not proof.path.strip("/") or proof.fragment or proof.query
                or len(evidence["url"]) > 220 or not correction_notice or not correction_notice.startswith(b"%PDF-")
                or len(correction_notice)>30*1024*1024 or digest(correction_notice)!=evidence["sha256"]
                or evidence["issuer"]!=row["symbol"] or evidence["replacement_sha256"]!=sha
                or type(evidence["page"]) is not int or not 1<=evidence["page"]<=100):
                raise ValueError("Operator-attested official correction notice and exact identity required")
            # Confirm the cited physical page exists. The trusted reviewer still
            # establishes the meaning and authenticity of the official notice.
            import io
            import pdfplumber
            try:
                with pdfplumber.open(io.BytesIO(correction_notice)) as notice:
                    if not evidence["page"]<=len(notice.pages)<=100:
                        raise ValueError("Correction notice page is out of range")
            except Exception as exc:
                raise ValueError("Invalid correction notice or page") from exc
            pred = db.execute("SELECT sha256 FROM documents WHERE id=?", (metadata["supersedes"],)).fetchone()
            slots = sorted(r[0] for r in db.execute("SELECT metric FROM candidates WHERE document_id=?", (doc_id,)))
            if not pred or evidence["predecessor_sha256"]!=pred[0] or evidence["slots"]!=slots:
                raise ValueError("Correction proof does not bind predecessor and full scope")
        elif set(attestation) != basic or correction_notice is not None:
            raise ValueError("Unexpected correction attestation")
        if metadata["source_url"] != attestation["source_url"]:
            raise ValueError("Source URL mismatch")
        expected = [json.loads(r[0]) for r in db.execute(
            "SELECT payload FROM candidates WHERE document_id=? ORDER BY metric", (doc_id,))]
        expected = sorted([{k: c[k] for k in review_keys(c)} for c in expected], key=slot_key)
        supplied = attestation["cells"]
        if not isinstance(supplied, list) or any(not isinstance(c, dict) or set(c) != set(review_keys(c)) for c in supplied):
            raise ValueError("Malformed cell checks")
        if sorted(supplied, key=slot_key) != expected:
            raise ValueError("Independent cell checks do not match parser output")
        att = canonical(attestation)
        review_id = "review-" + digest(att.encode())
        old = db.execute("SELECT id FROM reviews WHERE document_id=?", (doc_id,)).fetchone()
        if old:
            if old["id"] != review_id:
                raise ValueError("A different immutable review already exists")
            return review_id
        stamp = clock(now())
        if stamp < row["received_at"]:
            raise ValueError("Review predates registration")
        db.execute("INSERT INTO reviews VALUES(?,?,?,?)", (doc_id, review_id, stamp, att))
        return review_id


def compare(data_dir, *, as_of, mode="observed", quarter_ends=(PERIOD_END,)):
    """Produce the v0.1 Phase 0 bundle. No SQL or free-form question input."""
    cut = clock(as_of)
    if mode not in ("public", "observed") or cut > now():
        raise ValueError("Invalid mode or future cutoff")
    quarter_ends = tuple(quarter_ends)
    if not quarter_ends or tuple(sorted(set(quarter_ends))) != quarter_ends or any(q not in WINDOW for q in quarter_ends):
        raise ValueError("Use unique sorted quarter ends within the pilot window")
    documents, cells, facts, claims, gaps = {}, {}, [], [], []
    with catalogue(data_dir) as db:
        db.execute("BEGIN")  # Pin a single consistent read.
        rows = db.execute("""
            SELECT d.id,d.symbol,d.sha256,d.received_at,d.metadata,r.id AS review_id,r.reviewed_at,r.attestation,c.metric,c.payload
            FROM documents d JOIN candidates c ON d.id=c.document_id
            LEFT JOIN reviews r ON d.id=r.document_id
            WHERE d.received_at <= ?
            ORDER BY d.symbol,d.received_at,d.id,c.metric
        """, (cut,)).fetchall() if mode == "observed" else []
        revoked = {r[0] for r in db.execute("SELECT document_id FROM revocations")}
        # A reviewed correction supersedes its predecessor at its review cutoff.
        # A revoked correction still blocks fallback to known superseded values.
        superseded = {json.loads(r["metadata"])["supersedes"] for r in rows
                      if r["review_id"] and r["reviewed_at"] <= cut and json.loads(r["metadata"])["supersedes"]}
        active = [r for r in rows if r["id"] not in revoked and r["id"] not in superseded]
        for period in quarter_ends:
          for symbol in PROFILES:
            for metric in METRICS:
                candidates = [r for r in active if r["symbol"] == symbol
                              and json.loads(r["payload"])["metric"] == metric
                              and json.loads(r["payload"]).get("period_end", PERIOD_END) == period]
                eligible = [r for r in candidates if mode == "observed" and r["received_at"] <= cut]
                verified = [r for r in eligible if r["review_id"] and r["reviewed_at"] <= cut]
                def anchor(r):
                    doc = json.loads(r["metadata"])
                    c = json.loads(r["payload"])
                    cid = _id("cell", symbol, r["sha256"], "-" + str(METRICS.index(metric)) + ("" if period==PERIOD_END else "-" + period.replace("-","")))
                    documents[doc["id"]] = doc
                    cells[cid] = dict(id=cid, document_id=doc["id"], page=c["page"], table=c["table"],
                                      parent=c["parent"], row=c["row"], column=c["column"],
                                      raw_value=c["raw_value"], raw_unit=c["raw_unit"], note=(
                                          "Operator-attested correction notice: " + json.loads(r["attestation"])["correction_proof"]["url"]
                                          + "#page=" + str(json.loads(r["attestation"])["correction_proof"]["page"])
                                          + " SHA256=" + json.loads(r["attestation"])["correction_proof"]["sha256"]
                                          if doc["supersedes"] else None))
                    return cid, c
                def gap(reason, refs=()):
                    gaps.append(dict(symbol=symbol, period_end=period, metric=metric,
                                     reason=reason, cell_ids=list(refs)))
                if not candidates:
                    gap("missing")
                elif not verified or len(verified) != len(eligible):
                    gap("unverified")
                elif len(verified) > 8:
                    gap("unverified")
                elif len({json.loads(r["payload"])["value"] for r in verified}) > 1:
                    gap("conflict", [anchor(r)[0] for r in verified])
                else:
                    r = verified[0]
                    cid, c = anchor(r)
                    fid = _id("fact", symbol, r["sha256"], "-" + str(METRICS.index(metric)) + ("" if period==PERIOD_END else "-" + period.replace("-","")))
                    facts.append(dict(id=fid, cell_id=cid, period_start=quarter_start(period), period_end=period,
                                      scope="consolidated", basis="Ind_AS", duration="quarter", metric=metric,
                                      definition_id=metric+"-ind-as-v1", value=c["value"], unit=c["unit"],
                                      review_id=r["review_id"]))
                    claims.append(dict(id="claim-"+str(len(claims)+1), kind="fact", value_id=fid, cell_ids=[cid]))
    # Hash the selected evidence and disposition, not future or disallowed documents.
    manifest = digest(canonical([list(documents.values()), list(cells.values()), facts, gaps]).encode())
    req = dict(request_id="pilot-"+digest(canonical([cut,mode,quarter_ends]).encode())[:24],
               question="Compare consolidated revenue and parent-attributable profit for the selected quarters.",
               as_of=cut, mode=mode, symbols=list(PROFILES), quarter_ends=list(quarter_ends), metrics=list(METRICS))
    return dict(version="0.1", request=req, manifest_sha256=manifest, documents=list(documents.values()),
                cells=list(cells.values()), facts=facts, calculations=[],
                answer=dict(status="partial" if claims and gaps else "answered" if claims else "abstained",
                            claims=claims, gaps=gaps))


def revoke(data_dir, document_id):
    """Immediately exclude an unauthorized source from all subsequent queries."""
    with catalogue(data_dir, write=True) as db, db:
        if not db.execute("SELECT 1 FROM documents WHERE id=?", (document_id,)).fetchone():
            raise ValueError("Unknown document")
        db.execute("INSERT OR IGNORE INTO revocations SELECT id,? FROM documents WHERE id=?", (now(), document_id))
