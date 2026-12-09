---
name: sl-show
description: Inspect a Keboola semantic layer model — list datasets, metrics, relationships, constraints, and glossary. Use when the user wants to see what's in the semantic layer, browse metrics, or check model contents.
allowed-tools:
  - Bash
  - AskUserQuestion
argument-hint: "[project-alias] [--type metric|dataset|relationship|constraint|glossary]"
---

# Show Semantic Layer Model

Load the `semantic-layer` skill; `MS` below stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/semantic-layer/scripts/metastore.py"` (scripts/metastore.py of that skill).

## 1. Resolve the project

Follow **Auth & Setup** in the `semantic-layer` skill. Use the argument as the kbagent alias if
given (`MS --project ALIAS …`). Without one, use `KBC_TOKEN`/`KBC_STACK_URL` if they are set
(`MS whoami` confirms); otherwise, with kbagent installed, run `MS projects` and use the only
alias or ask.

## 2. Pick a model

`MS [--project ALIAS] models` — use the only model if there is one; ask if there are several.

## 3. Fetch the model

`MS [--project ALIAS] show --model UUID [--type TYPE]` — fetches all five item types in parallel.

## 4. Display

If `--type` was given, show that section in full detail. Otherwise show grouped summary:

```
Model: <name>  |  <project alias>

Datasets (N):      · <name> — <tableId>  [<N> fields]
Metrics (N):       · <name> — <sql preview, first 60 chars>
Relationships (N): · <name>: <from_table> → <to_table>  [<type>]
Constraints (N):   · <name>  [<severity>]  metrics: <list>
Glossary (N):      · <term>: <definition preview>
```
