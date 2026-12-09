---
name: sl-validate
description: Validate a Keboola semantic layer model — check for duplicate names, dangling references, constraint orphans, AGG-on-STRING, SUM-on-PCT, and optionally phantom fields against actual Snowflake schemas. Use when the user says "validate the model", "check the SL", "is the model clean", etc.
allowed-tools:
  - Bash
  - AskUserQuestion
argument-hint: "[project-alias] [--deep]"
---

# Validate Semantic Layer Model

Load the `semantic-layer` skill; `MS` below stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/semantic-layer/scripts/metastore.py"` (scripts/metastore.py of that skill).

## 1. Resolve project + model

Follow **Auth & Setup** in the `semantic-layer` skill: the argument is the kbagent alias;
without one, use `KBC_TOKEN`/`KBC_STACK_URL` if set, else `MS projects` (needs kbagent) and ask. Pick the model with `MS [--project ALIAS] models`.

## 2. Run the checks

```bash
MS [--project ALIAS] validate --model UUID
```

It applies every rule under **Validation Rules** in the `semantic-layer` skill and prints
`{"errors": [...], "warnings": [...]}` (exit 3 when there are errors).

## 3. Deep check (--deep flag)

Needs kbagent and a kbagent alias. If `command -v kbagent` finds nothing, skip it and report:
*"Basic validation passed. Install kbagent for deep schema checks (phantom fields, type
mismatches)."*

```bash
MS --project ALIAS validate --model UUID --deep
```

It reads each dataset's columns with `kbagent storage table-detail` and adds PHANTOM FIELD,
REL PHANTOM, METRIC PHANTOM, AGG ON STRING and TYPE MISMATCH checks.

Report a final count: `N errors, M warnings` or `✓ model is valid`.
