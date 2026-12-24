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


def _thread_config():
    """Set conservative native thread limits *inside* a fresh worker."""
    import os
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def _normalized_arrays(docs, query):
    """Validate vectors before either exact search backend."""
    import numpy as np
    docs = np.ascontiguousarray(docs, dtype=np.float32)
    query = np.ascontiguousarray(query, dtype=np.float32)
    if (docs.ndim != 2 or not len(docs) or query.shape != (1, docs.shape[1])
        or not np.isfinite(docs).all() or not np.isfinite(query).all()
        or not np.allclose(np.linalg.norm(docs, axis=1), 1, atol=1e-4)
        or not np.allclose(np.linalg.norm(query, axis=1), 1, atol=1e-4)):
        raise ValueError("Invalid normalized embeddings")
    return docs, query


def exact_inner_product(docs, query):
    """Exact cosine search for L2-normalized vectors."""
    import numpy as np
    docs, query = _normalized_arrays(docs, query)
    scores = (docs @ query[0]).tolist()
    if not np.isfinite(scores).all():
        raise ValueError("Invalid similarity scores")
    return scores


def _model_worker(connection, kind, path, backend):
    """Only this spawned process imports native ML libraries and loads weights."""
    try:
        _thread_config()
        # Keep CLI JSON stdout clean even if native libraries print from the child.
        import os
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), 1)
        import torch
        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        import numpy as np
        from sentence_transformers import SentenceTransformer, CrossEncoder
        if kind == "dense":
            model = SentenceTransformer(path, device="cpu", local_files_only=True,
                        trust_remote_code=False, model_kwargs={"use_safetensors":True})
            model.max_seq_length = min(model.max_seq_length,512)
            if backend == "faiss":
                import faiss
                faiss.omp_set_num_threads(1)
        else:
            model = CrossEncoder(path, device="cpu", max_length=512,
                        local_files_only=True, trust_remote_code=False,
                        model_kwargs={"use_safetensors":True})
        connection.send(("ready", None))
        while True:
            query, texts = connection.recv()
            if kind == "dense":
                docs = np.ascontiguousarray(model.encode(texts, normalize_embeddings=True,
                                convert_to_numpy=True, show_progress_bar=False),dtype=np.float32)
                q = np.ascontiguousarray(model.encode([query], normalize_embeddings=True,
                                convert_to_numpy=True, show_progress_bar=False),dtype=np.float32)
                if backend == "faiss":
                    docs,q = _normalized_arrays(docs,q)
                    index = faiss.IndexFlatIP(docs.shape[1])
                    index.add(docs)
                    distances, positions = index.search(q,len(texts))
                    scores = [None] * len(texts)
                    for i,score in zip(positions[0],distances[0],strict=True):
                        if not 0 <= int(i) < len(texts) or scores[int(i)] is not None:
                            raise ValueError("Invalid FAISS result")
                        scores[int(i)] = float(score)
                else:
                    scores = exact_inner_product(docs,q)
            else:
                scores = [float(v) for v in model.predict([(query,t) for t in texts],
                                                             show_progress_bar=False)]
            connection.send(("scores", scores))
    except EOFError:
        pass
    except Exception as exc:
        # No source contents, file paths, or raw exception strings cross this boundary.
        try:
            connection.send(("error",type(exc).__name__))
        except (BrokenPipeError,OSError):
            pass
    finally:
        connection.close()


class _Worker:
    """Bounded, persistent spawn worker: a native signal cannot kill the parent."""
    def __init__(self, kind, path, backend, *, target=_model_worker, timeout=120):
        import atexit
        import multiprocessing
        import threading
        ctx = multiprocessing.get_context("spawn")
        self.timeout = timeout
        self.lock = threading.Lock()
        self.connection, child = ctx.Pipe()
        self.process = ctx.Process(target=target,args=(child,kind,str(path),backend),daemon=True)
        try:
            self.process.start()
        except BaseException:
            self.connection.close()
            child.close()
            raise
        child.close()
        try:
            self._receive("ready")
        except BaseException:
            self.close()
            raise
        atexit.register(self.close)

    def _receive(self, expected):
        if not self.connection.poll(self.timeout):
            raise RuntimeError("Local ML worker timed out")
        try:
            kind,payload = self.connection.recv()
        except (EOFError,OSError) as exc:
            self.process.join(timeout=.2)
            raise RuntimeError(f"Local ML worker terminated (exit {self.process.exitcode})") from exc
        if kind != expected:
            raise RuntimeError("Local ML worker failed" + (f" ({payload})" if kind=="error" else ""))
        return payload

    def rank(self, query, texts):
        if not isinstance(query,str) or not 1 <= len(query) <= 1000 or not 1 <= len(texts) <= 10000:
            raise ValueError("Invalid worker ranking request")
        if any(not isinstance(t,str) or len(t)>16000 for t in texts) or sum(map(len,texts))>1000000:
            raise ValueError("Oversized worker evidence")
        with self.lock:
            try:
                if not self.process.is_alive():
                    raise RuntimeError("Local ML worker is unavailable")
                self.connection.send((query,texts))
                values = self._receive("scores")
                import math
                if (not isinstance(values,list) or len(values)!=len(texts)
                    or any(type(v) not in (float,int) or not math.isfinite(v) for v in values)):
                    raise ValueError("Invalid worker similarity results")
                return values
            except (ValueError,RuntimeError,OSError,EOFError):
                self.close()
                raise RuntimeError("Local ML worker ranking failed; restart diagnostics") from None

    def close(self):
        import atexit
        atexit.unregister(self.close)
        self.connection.close()
        self.process.join(timeout=.3)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(timeout=2)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(timeout=2)


def dense_backend(explicit=None):
    import os
    import platform
    backend = explicit or os.getenv("NSE_DENSE_BACKEND") or ("numpy" if platform.system()=="Darwin" else "faiss")
    if backend not in ("numpy","faiss"):
        raise ValueError("NSE_DENSE_BACKEND must be numpy or faiss")
    return backend


class LocalDense:
    def __init__(self, directory, *, backend=None):
        path, digest = fingerprint(directory)
        # A Mac crash trace showed multiple libomp runtimes during PyTorch layer
        # normalization. Avoid loading FAISS in that process by default.
        backend = dense_backend(backend)
        self.version = {"backend":"sentence-transformers+"+backend,"model_sha256":digest,
                        "sentence_transformers":importlib.metadata.version("sentence-transformers"),
                        "worker":"spawn","cpu_threads":1,
                        "torch":importlib.metadata.version("torch")}
        if backend=="faiss":
            self.version["faiss_cpu"]=importlib.metadata.version("faiss-cpu")
        self.worker=_Worker("dense",path,backend)

    def rank(self,query,passages):
        if not passages:
            return []
        return [(p.id,s) for p,s in zip(passages,self.worker.rank(query,[p.text for p in passages]),strict=True)]

    def close(self):
        self.worker.close()


class LocalReranker:
    def __init__(self,directory):
        path,digest=fingerprint(directory)
        self.version={"backend":"cross-encoder","model_sha256":digest,
                      "sentence_transformers":importlib.metadata.version("sentence-transformers"),
                      "worker":"spawn","cpu_threads":1,"torch":importlib.metadata.version("torch")}
        self.worker=_Worker("reranker",path,"numpy")

    def rank(self,query,passages):
        if not passages:
            return []
        return [(p.id,s) for p,s in zip(passages,self.worker.rank(query,[p.text for p in passages]),strict=True)]

    def close(self):
        self.worker.close()
