# FedGQL-Bench (FedBenchQL)

800 natural-language questions over 12 Apollo Federation graphs, each with a gold GraphQL query.
This repository contains the questions, the subgraph schemas, the runnable federations with mock data, and the scorer.

## Requirements

| Tool | Version |
|---|---|
| Node.js (with npm) | 20 or newer |
| Python | 3.9 or newer, with `venv` (Debian/Ubuntu: `apt install python3-venv`) |
| OS | macOS or Linux |

Ports 4000-4020 must be free while scoring. No GPU or API key is needed to score. The first run downloads npm and pip packages.

## Quick start

```bash
git clone https://github.com/harsha4869/FedGQL-Bench.git
cd FedGQL-Bench
./quickstart.sh
```

This installs the dependencies (into `.venv/` and `gateways/*/node_modules/`), then scores the shipped
Gemini 3.7 Flash run in `outputs_800_gemini/`, first by exact match and then by execution.

## Score your own predictions

Put one or more `.jsonl` files in a folder, one JSON object per line:

```json
{"ID": "FGQ3-0004", "query": "query { payment(id: \"payment-012\") { amount } }"}
```

```bash
./quickstart.sh my_preds
```

Each file is reported as one run. `n` is the number of questions in the file, so check that it is 800 for a full run.

To score only some graphs (after setup):

```bash
.venv/bin/python exec_eval/exec_eval_800.py my_preds travel video --exec
```

## Metrics

| Column | Meaning |
|---|---|
| `match%` | Query text equals the gold query after both are parsed and re-printed. |
| `EX%` | The query returns the same `data` as the gold query on the running federation, with no errors. |
| `exec%` | The query runs without errors. |

The mock data contains dates relative to the current day, so the scorer runs gold and predicted queries in the same pass.
The response files in `exec_eval/800*/` and `exec_eval/gold800/` are a record of earlier runs; the scorer does not read them.
Responses from your runs are written to `exec_eval/runs/`.

## Generate predictions

Questions are in `FedBenchQL_800_model_input.jsonl` (`ID`, `Database`, `NL_Question`).
Four prompting techniques are provided: `zero_shot`, `few_shot`, `cot`, `react`.

**Hosted model through OpenRouter** (costs money):

```bash
./quickstart.sh --setup-only
cp .env.example .env              # then add OPENROUTER_API_KEY
./gemini800.sh estimate           # cost estimate, no API calls
./gemini800.sh pilot              # 20 questions per technique
./gemini800.sh run                # all 800, resumes if stopped
./gemini800.sh score
```

**Local model on a GPU machine:**

```bash
pip install -r requirements-gpu.txt
PROMPT_STYLE=plain python run_inference.py --model <hf-model> --technique zero_shot \
  --input FedBenchQL_800_model_input.jsonl --out my_preds/zero_shot.jsonl
```

**Schema setting.** By default the prompt contains each subgraph's SDL file. Set `SCHEMA_STYLE=combined` to give the model
one flat schema instead, without subgraph boundaries or federation directives. ReAct explores the flat schema through its tools in both settings.

## Layout

| Path | Contents |
|---|---|
| `FedBenchQL_800_gold.jsonl` | Questions, gold queries and query-plan statistics |
| `<graph>/subgraphs/*/schema.graphql` | Schemas used to build the prompts |
| `gateways/<graph>/` | Runnable federation (subgraphs and gateway) |
| `gateways/_mock/preload.cjs` | Returns deterministic synthetic data for any ID |
| `exec_eval/exec_eval_800.py` | Scorer |
| `fedgql/` | Prompt templates, few-shot examples, ReAct tools |

## Troubleshooting

- **`port 40xx is in use`**: stop the process listening on it (`lsof -iTCP:40xx`), then run again.
- **`gateway never came up`**: see the log named in the message.
- **Reinstall one federation**: delete `gateways/<graph>/.installed` and run `./quickstart.sh --setup-only`.

## Licences and disclosure

See [LICENSES.md](LICENSES.md) and [DISCLOSURE.md](DISCLOSURE.md). All data is synthetic.
