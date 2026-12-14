#!/bin/bash
# One-time setup. Run on a login node (needs internet):  bash setup_env.sh
# Override via env: ENV_DIR, MODEL, HF_HOME, CUDA_MODULE, PY_MODULE
set -euo pipefail

PROJ="$(cd "$(dirname "$0")" && pwd)"
ENV_DIR="${ENV_DIR:-$PROJ/.venv}"
MODEL="${MODEL:-Qwen/Qwen2.5-Coder-32B-Instruct}"
export HF_HOME="${HF_HOME:-$PROJ/.hf_cache}"   # put on a fast/large filesystem ($SCRATCH) if home quota is small

# Cluster modules (names vary per cluster: check `module avail`). Failures are non-fatal.
[ -n "${PY_MODULE:-}" ]   && module load "$PY_MODULE"
[ -n "${CUDA_MODULE:-}" ] && module load "$CUDA_MODULE"

command -v python3 >/dev/null || { echo "python3 not found; set PY_MODULE"; exit 1; }
python3 -c 'import sys; assert sys.version_info>=(3,9), "need python>=3.9"'

python3 -m venv "$ENV_DIR"
source "$ENV_DIR/bin/activate"
pip install -U pip wheel
pip install -r "$PROJ/requirements.txt"

echo "Downloading $MODEL to $HF_HOME ..."
huggingface-cli download "$MODEL"

echo "Done. Next: sbatch slurm/infer.sbatch"
