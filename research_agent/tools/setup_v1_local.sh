#!/usr/bin/env bash
# Explicit operator-run install/download; runtime never retrieves models.
set -euo pipefail
umask 077
export OLLAMA_HOST=http://127.0.0.1:11434
export HF_HUB_DISABLE_TELEMETRY=1
cd "$(dirname "$0")/.."
if ! command -v ollama >/dev/null 2>&1; then
  echo "Install and open Ollama from https://ollama.com/download/mac first." >&2
  exit 1
fi
if ! ollama list >/dev/null 2>&1; then
  echo "Start the local Ollama application/service first." >&2
  exit 1
fi
PYTHON="${PYTHON:-}"
if [ -z "$PYTHON" ]; then
  if command -v python3.12 >/dev/null 2>&1; then PYTHON=python3.12
  elif command -v python3.11 >/dev/null 2>&1; then PYTHON=python3.11
  else echo "Install Python 3.12 (e.g. brew install python@3.12), then restart setup." >&2; exit 1; fi
fi
"$PYTHON" -c 'import sys; assert sys.version_info[:2] in ((3,11),(3,12)), "Use 3.11 or 3.12"'
VENV="$HOME/.venvs/nse-research-v1"
MODELS="$HOME/.local/share/nse-research-models"
MODEL="${NSE_OLLAMA_MODEL:-qwen2.5:7b}"
case "$MODEL" in qwen2.5:7b|qwen2.5:3b) ;; *) echo "Unsupported model tag." >&2; exit 1;; esac
"$PYTHON" -m venv "$VENV"
"$VENV/bin/python" -m pip install -r requirements.txt -r requirements-v1-ml.txt -r requirements-v1-web.txt
# Explicit opt-in by invoking this script. No private financial documents are sent.
ollama pull "$MODEL"
NSE_MODELS="$MODELS" "$VENV/bin/python" - <<'PY'
import os
from pathlib import Path
from huggingface_hub import snapshot_download
root = Path(os.environ["NSE_MODELS"])
root.mkdir(parents=True, exist_ok=True)
for repo,name in (("BAAI/bge-small-en-v1.5","bge-small"),("cross-encoder/ms-marco-MiniLM-L6-v2","reranker")):
    snapshot_download(repo_id=repo, local_dir=str(root/name), token=False,
        allow_patterns=["*.json","*.txt","model.safetensors","1_Pooling/*","README.md","LICENSE*"])
    if not (root/name/"model.safetensors").is_file():
        raise RuntimeError("Expected safetensors weight file absent")
print("Model directories:", root)
PY
echo "Setup finished. Activate with: source \"$VENV/bin/activate\""
echo "Local LLM: $MODEL"
