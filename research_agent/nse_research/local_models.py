"""Optional locally downloaded transformer backends; no implicit downloads."""
import hashlib
import importlib.metadata
from pathlib import Path


def fingerprint(directory):
    path = Path(directory).expanduser().resolve(strict=True)
    if not path.is_dir() or not (path / "config.json").is_file() or not (path / "model.safetensors").is_file():
        raise ValueError("Supply a trusted local model snapshot directory")
    # Bind the exact local contents, including weight and tokenizer files.
    h = hashlib.sha256()
    count = 0
    for file in sorted(path.rglob("*")):
        if file.is_dir() or ".cache" in file.relative_to(path).parts:
            continue
        if not file.is_file():
            raise ValueError("Invalid model snapshot entry")
        relative = file.relative_to(path).as_posix().encode()
        h.update(len(relative).to_bytes(4, "big"))
        h.update(relative)
        content = hashlib.sha256()
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(1024*1024), b""):
                content.update(block)
        h.update(content.digest())
        count += 1
    if not count:
        raise ValueError("Empty model snapshot")
    return path, h.hexdigest()


class LocalDense:
    def __init__(self, directory):
        import faiss
        import numpy as np
        from sentence_transformers import SentenceTransformer
        path, digest = fingerprint(directory)
        self.model = SentenceTransformer(str(path), device="cpu", local_files_only=True,
                                        trust_remote_code=False, model_kwargs={"use_safetensors": True})
        self.model.max_seq_length = min(self.model.max_seq_length, 512)
        self.faiss, self.np = faiss, np
        self.version = {"backend": "sentence-transformers+faiss", "model_sha256": digest,
                        "sentence_transformers": importlib.metadata.version("sentence-transformers"),
                        "faiss_cpu": importlib.metadata.version("faiss-cpu")}

    def rank(self, query, passages):
        if not passages:
            return []
        np = self.np
        docs = np.ascontiguousarray(self.model.encode([p.text for p in passages],
                        normalize_embeddings=True, convert_to_numpy=True), dtype=np.float32)
        q = np.ascontiguousarray(self.model.encode([query],
                        normalize_embeddings=True, convert_to_numpy=True), dtype=np.float32)
        if (docs.ndim != 2 or q.shape != (1, docs.shape[1]) or not np.isfinite(docs).all()
                or not np.isfinite(q).all() or not np.allclose(np.linalg.norm(docs, axis=1), 1, atol=1e-4)
                or not np.allclose(np.linalg.norm(q, axis=1), 1, atol=1e-4)):
            raise ValueError("Invalid normalized embeddings")
        index = self.faiss.IndexFlatIP(docs.shape[1])
        index.add(docs)
        scores, positions = index.search(q, len(passages))
        return [(passages[int(i)].id, float(s)) for i, s in zip(positions[0], scores[0])]


class LocalReranker:
    def __init__(self, directory):
        from sentence_transformers import CrossEncoder
        path, digest = fingerprint(directory)
        self.model = CrossEncoder(str(path), device="cpu", max_length=512,
                                  local_files_only=True, trust_remote_code=False,
                                  model_kwargs={"use_safetensors": True})
        self.version = {"backend": "cross-encoder", "model_sha256": digest,
                        "sentence_transformers": importlib.metadata.version("sentence-transformers")}

    def rank(self, query, passages):
        if not passages:
            return []
        scores = self.model.predict([(query, p.text) for p in passages], show_progress_bar=False)
        return [(p.id, float(s)) for p, s in zip(passages, scores, strict=True)]
