#!/bin/bash
# Usage: ./status.sh   (run on the cluster from ~/conf_experiments)
cd "$(dirname "$0")"
echo "=== QUEUE ==="
squeue -u "$USER" -o "%.12i %.10P %.28j %.3t %.10M %R"
echo; echo "=== TODAY'S JOBS ==="
sacct -u "$USER" -S today -X --format=JobID%14,JobName%30,Partition%9,State,ExitCode,Elapsed | grep -E "fg-|t-" 
echo; echo "=== ERRORS (latest .err per job) ==="
for f in $(ls -t logs/fg-*.err 2>/dev/null | head -n 16); do
  e=$(grep -h -E "Error|DeepGEMM" "$f" | tail -n 1 | cut -c1-160)
  [ -n "$e" ] && echo "$(basename "$f"): $e"
done
echo; echo "=== OUTPUTS (rows, finish reasons, empty) ==="
python3 -I - <<'PY'
import json, glob, collections, os
for p in sorted(glob.glob("outputs/*__*.jsonl")):
    rows = [json.loads(l) for l in open(p) if l.strip()]
    c = collections.Counter(r.get("finish_reason") or r.get("status") for r in rows)
    empty = sum(1 for r in rows if not r["query"].strip())
    n = len(rows); L = c.get("length", 0)
    print(f"{os.path.basename(p):60s} {n:5d}/1200  {dict(c)}  empty={empty}" + ("  <-- many truncated" if n and L / n > 0.05 else ""))
PY
