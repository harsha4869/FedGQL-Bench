#!/bin/bash
#SBATCH --job-name=fedgql
#SBATCH --output=logs/%x_%A_%a.out
#SBATCH --error=logs/%x_%A_%a.err
#SBATCH --time=06:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --gres=gpu:1           # 32B bf16 needs ~80GB: A100/H100-80GB, or gpu:2 and TP follows automatically
#SBATCH --array=0-3            # one task per technique (shards=1). For 2 shards/technique: --array=0-7 and SHARDS=2
## Add for your cluster:  #SBATCH --partition=...  #SBATCH --account=...  #SBATCH --constraint=...
##
## sbatch slurm/infer.sbatch                                   # all 4 techniques, full 1200 questions
## LIMIT=30 sbatch --array=0-3 slurm/infer.sbatch              # quick smoke run
## MODEL=Qwen/Qwen2.5-Coder-7B-Instruct sbatch slurm/infer.sbatch
## PROMPT_STYLE=plain INPUT=FedBenchQL_800_model_input.jsonl OUT_DIR=outputs_800 sbatch slurm/infer.sbatch   # 800-question plain set

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(dirname "$0")/..}"

TECHNIQUES=(zero_shot few_shot cot react)
SHARDS="${SHARDS:-1}"
IDX="${SLURM_ARRAY_TASK_ID:-0}"
TECH="${TECHNIQUES[$((IDX / SHARDS))]}"
SHARD=$((IDX % SHARDS))

export MODEL="${MODEL:-Qwen/Qwen2.5-Coder-32B-Instruct}"
export TP="${TP:-${SLURM_GPUS_ON_NODE:-1}}"
export HF_HOME="${HF_HOME:-$PWD/.hf_cache}"
export HF_HUB_OFFLINE=1                       # compute nodes usually have no internet
export VLLM_WORKER_MULTIPROC_METHOD=spawn
export VLLM_USE_DEEP_GEMM="${VLLM_USE_DEEP_GEMM:-0}"   # vLLM 0.21 on H100/H200 fails with "DeepGEMM backend is not available" without this
[ -n "${PY_MODULE:-}" ] && module load "$PY_MODULE"
[ -n "${CUDA_MODULE:-}" ] && module load "$CUDA_MODULE"
source "${ENV_DIR:-$PWD/.venv}/bin/activate"

nvidia-smi --query-gpu=name,memory.total --format=csv
# Output file: outputs/<model>__<technique>.jsonl  (a _shardN suffix is added only when SHARDS > 1)
SUFFIX=""
if [ "$SHARDS" -gt 1 ]; then SUFFIX="_shard${SHARD}"; fi
OUT="${OUT_DIR:-outputs}/$(basename "$MODEL")__${TECH}${SUFFIX}.jsonl"   # set OUT_DIR=outputs_test/x to keep test runs separate
echo "technique=$TECH shard=$SHARD/$SHARDS model=$MODEL tp=$TP out=$OUT"
python run_inference.py --model "$MODEL" --tp "$TP" --technique "$TECH" \
  --shard "$SHARD" --num-shards "$SHARDS" ${INPUT:+--input "$INPUT"} ${LIMIT:+--limit "$LIMIT"} ${REACT_STEPS:+--react-steps "$REACT_STEPS"} \
  --out "$OUT"
