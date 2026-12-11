---
name: sl-show
description: Inspect a Keboola semantic layer model — list datasets, metrics, relationships, constraints, and glossary. Use when the user wants to see what's in the semantic layer, browse metrics, or check model contents.
allowed-tools:
  - Bash
  - AskUserQuestion
argument-hint: "[project-alias] [--type metric|dataset|relationship|constraint|glossary]"
---

# Show Semantic Layer Model

Load the `semantic-layer` skill and follow its **Two clients, one rule** and **Auth & Setup**.
`MS` below stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/semantic-layer/scripts/metastore.py"` (scripts/metastore.py of that skill).

## 1. Resolve the project

With kbagent (`command -v kbagent`), use the argument as the alias; without one, run
`kbagent --json project list` and use the only alias or ask. Without kbagent, use
`KBC_TOKEN`/`KBC_STACK_URL` (`MS whoami` confirms).

## 2. Pick a model

`kbagent --json semantic-layer model list --project ALIAS` (without kbagent: `MS models`) — use
the only model if there is one; ask if there are several.

## 3. Fetch the model

```bash
kbagent --json semantic-layer show --project ALIAS --model MODEL [--type TYPE]
# without kbagent:
MS show --model UUID [--type TYPE]
```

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
