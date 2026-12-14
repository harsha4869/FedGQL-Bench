---
pretty_name: FedBenchQL
language:
- en
license: cc-by-4.0
task_categories:
- text-generation
tags:
- graphql
- apollo-federation
- text-to-query
- code-generation
size_categories:
- n<1K
configs:
- config_name: default
  data_files:
  - split: test
    path: test.jsonl
---

# FedBenchQL

A benchmark for generating GraphQL queries over **federated** (Apollo Federation) schemas from natural-language questions.
It has 800 questions over 12 federated graphs. Each question comes with a gold GraphQL query.

> License: CC BY 4.0 for the data (see `LICENSE`). TODO before upload: check that the source schemas allow redistribution.

## Fields

| field | type | description |
|---|---|---|
| `id` | string | Unique question ID (`FGQ3-xxxx`). |
| `database` | string | Federated graph the question targets (name of the supergraph project). |
| `question` | string | The natural-language question (plain wording). This is the model input. |
| `original_question` | string | The earlier, more heavily paraphrased wording of the same question. |
| `gold_query` | string | Gold GraphQL query. Passes graphql-js validation and Apollo QueryPlanner. |
| `category` | string | Primary category: Cross-Subgraph Join (169), Multi-Hop (152), Nested (144), Filter (132), Combined (121), Comparison (82). |
| `secondary_categories` | list[string] | Extra categories the query also exercises. |
| `subgraphs` | list[string] | Subgraphs the query touches. |
| `num_subgraphs`, `fetch_count`, `plan_depth` | int | Query-plan statistics from the Apollo QueryPlanner. |
| `nesting_depth`, `num_fields`, `num_filters` | int | Structure of the gold query. |
| `features` | list[string] | Special constructs used (for example `nested_filter`, `alias_compare`, `named_fragment`, `union_fragments`). Empty if none. |

The subgraph schemas (SDL) are not in this file. Models need the schema of the target graph as context, so ship or link
the schemas for the 12 graphs with the dataset.

## Splits

Only a `test` split (800 rows). Questions per graph: travel 67, dev-platform 67, accounting 67, video 67, news 67, payments 67, crm 67, music 67, ride-hailing 66, automotive 66, e-commerce 66, real-estate 66.

## Evaluation

Three scores, all on the full 800 questions:
- **Strict**: query text is identical to gold after parse and re-print.
- **EX (execution accuracy)**: the generated query, run on the federated gateway, returns exactly the same `data` as the gold query (no errors, JSON compared with sorted keys, list order kept). Runs use a mock-data backend that answers any ID with deterministic synthetic data, so gold and prediction see the same data.
- **Lenient**: same fields and nesting, ignoring operation name, arguments, variables, aliases and field order.

## Loading

```python
from datasets import load_dataset
ds = load_dataset("ithasa/FedGQL-Bench", split="test")
print(ds[0]["question"]); print(ds[0]["gold_query"])
```

## Disclosure: company names

The 12 graphs are named by domain (travel, dev-platform, accounting, video, news, payments, crm, music, ride-hailing, automotive, e-commerce, real-estate), not by company. Some company and product names still appear in the data and are kept as they are:

- **Schema enum values and mock data.** Values such as `PAYPAL` (payment method and provider enums), `NYT` (article source enum), `VOLVO_APP`, and mock records such as `octocat@github.com`, `cdn.spotify.com` and "Volvo Cars San Francisco". Changing them would change the schemas and the gold answers.
- **Model outputs and logs** released with the paper. These contain text written by the models (for example "like Zillow's") and startup banners from the gateways.

These names are used only to describe or fill in generic example data. All trademarks and brand names belong to their owners. This benchmark is not affiliated with, sponsored by or endorsed by any of them, and it contains no real customer or production data: all records are synthetic.

TODO (authors): state where the 12 schemas came from, and confirm that the source licenses allow redistributing them.

## Citation

TODO
