#!/bin/bash
# One script for the 800-question plain-set test.   Run from the project folder on your Mac:
#   ./800.sh push     copy code + question file to the cluster
#   ./800.sh run      submit all 4 models x 4 techniques (800 questions each)
#   ./800.sh status   show queue + rows done per output file
#   ./800.sh pull     copy results back
#   ./800.sh score    execution accuracy on the pulled results
# Override if needed:  HOST=user@host  DEST=~/conf_experiments  SBATCH_ARGS="--partition=gpu --account=x"
set -euo pipefail
HOST="${HOST:-ithasa@arcc2.uc.edu}"; DEST="${DEST:-conf_experiments}"
MODELS=(Qwen/Qwen3.5-9B mistralai/Ministral-3-8B-Instruct-2512 meta-llama/Llama-3.1-8B-Instruct zai-org/GLM-4-9B-0414)
CLUSTER_HF_HOME="${CLUSTER_HF_HOME:-/home/ithasa/hf_cache}"   # where the model weights were downloaded (jobs run offline)
OUT="${OUT:-outputs_800}"; cd "$(dirname "$0")"

case "${1:-}" in
push)
  rsync -avz fedgql run_inference.py slurm FedBenchQL_800_model_input.jsonl 800.sh "$HOST:$DEST/" ;;
run)
  # partition/GPU flags as used for the earlier full runs (Qwen3.5 only works on A100; others on A100 or H100)
  ssh "$HOST" "cd $DEST && for m in ${MODELS[*]}; do
      case \$m in
        Qwen/*) P='-p gpu-a100 --gres=gpu:a100:1' ;;
        *)      P='-p gpu-a100,gpu-h100 --gres=gpu:1' ;;
      esac
      env HF_HOME=$CLUSTER_HF_HOME PY_MODULE=python/3.11.11 VLLM_USE_FLASHINFER_SAMPLER=0 VLLM_ENGINE_READY_TIMEOUT_S=3600 \\
        MODEL=\$m PROMPT_STYLE=plain INPUT=FedBenchQL_800_model_input.jsonl OUT_DIR=$OUT \\
        sbatch \$P --mem=64G --time=08:00:00 --job-name=p800-\$(basename \$m) ${SBATCH_ARGS:-} slurm/infer.sbatch
    done; squeue -u \$USER" ;;
status)
  ssh "$HOST" "cd $DEST && squeue -u \$USER -o '%.10i %.22j %.3t %.9M %R'; wc -l ${OUT}/*.jsonl 2>/dev/null | tail -20" ;;
pull)
  rsync -avz "$HOST:$DEST/$OUT/" "$OUT/" ;;
score)
  python3 exec_eval/exec_eval_800.py "$OUT" ;;
*) sed -n 2,11p "$0" ;;
esac
