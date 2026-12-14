#!/bin/bash
# Gemini via OpenRouter on the 800-question plain set. Settings come from .env
#   ./gemini800.sh estimate    cost estimate per technique, no API calls
#   ./gemini800.sh pilot       20 questions x 4 techniques (a few cents)
#   ./gemini800.sh run         full 800 x 4 techniques (resumes if stopped; run again to continue)
#   ./gemini800.sh score       execution accuracy of the results
set -euo pipefail
cd "$(dirname "$0")"
OUT_DIR="$(grep -E '^OUT_DIR=' .env | cut -d= -f2)"; OUT_DIR="${OUT_DIR:-outputs_800_gemini}"
case "${1:-}" in
estimate) for t in zero_shot few_shot cot react; do python3 run_openrouter.py --technique $t --dry-run; done ;;
pilot)    for t in zero_shot few_shot cot react; do python3 run_openrouter.py --technique $t --limit 20 --out "${OUT_DIR}_pilot/$t.jsonl"; done ;;
run)      for t in zero_shot few_shot cot react; do python3 run_openrouter.py --technique $t; done ;;
score)    python3 exec_eval/exec_eval_800.py "$OUT_DIR" ;;
*) sed -n 2,7p "$0" ;;
esac
