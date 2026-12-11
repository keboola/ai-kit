---
name: sl-validate
description: Validate a Keboola semantic layer model — check for duplicate names, dangling references, constraint orphans, AGG-on-STRING, SUM-on-PCT, and optionally phantom fields against actual Snowflake schemas. Use when the user says "validate the model", "check the SL", "is the model clean", etc.
allowed-tools:
  - Bash
  - AskUserQuestion
argument-hint: "[project-alias] [--deep]"
---

# Validate Semantic Layer Model

Load the `semantic-layer` skill and follow its **Two clients, one rule** and **Auth & Setup**.
`MS` below stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/semantic-layer/scripts/metastore.py"` (scripts/metastore.py of that skill).

## 1. Resolve project + model

The argument is the kbagent alias; without one, `kbagent --json project list` and ask. Pick the
model with `kbagent --json semantic-layer model list --project ALIAS`. Without kbagent, use
`KBC_TOKEN`/`KBC_STACK_URL` and `MS models`.

## 2. Run the checks

```bash
kbagent --json semantic-layer validate --project ALIAS --model MODEL [--deep]
# without kbagent (no --deep):
MS validate --model UUID
```

Both apply the rules under **Validation Rules** in the `semantic-layer` skill. kbagent returns
`data.errors` and `data.warnings` as `{type, item, detail}` objects and `data.valid`; `MS`
prints `{"errors": [...], "warnings": [...]}` and exits 3 when there are errors.

## 3. Deep check (--deep flag)

`--deep` needs kbagent. It reads every dataset's table from Storage and adds PHANTOM FIELD,
REL PHANTOM, METRIC PHANTOM, AGG ON STRING and FQN_MISMATCH (a stored `fqn` that is not the
table's warehouse location). Without kbagent, skip it and report: *"Basic validation passed.
Install kbagent for deep schema checks (phantom fields, type mismatches, stale FQNs)."*

Report a final count: `N errors, M warnings` or `✓ model is valid`.
