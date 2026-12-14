#!/bin/bash
# Usage: ./deploy.sh <ssh-host-alias-or-user@host> [remote_dir]     (default remote_dir: ~/conf_experiments)
set -euo pipefail
HOST="${1:?usage: ./deploy.sh <ssh-host> [remote_dir]}"; DEST="${2:-~/conf_experiments}"
rsync -avz --exclude '.venv' --exclude '.hf_cache' --exclude 'outputs' --exclude 'logs' --exclude '__pycache__' --exclude '.git' \
  "$(cd "$(dirname "$0")" && pwd)/" "$HOST:$DEST/"
echo "Next on the cluster:  cd $DEST && PY_MODULE=... CUDA_MODULE=... bash setup_env.sh && python smoke_test.py && LIMIT=30 sbatch slurm/infer.sbatch"
