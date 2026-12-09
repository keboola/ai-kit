---
name: semantic-layer
description: >-
  Semantic layer reference for Keboola. Auto-loads when the user mentions:
  semantic layer, semantic model, SL, metastore, semantic-metric, semantic-dataset,
  semantic-relationship, semantic-glossary, semantic-constraint,
  inspect model, validate model, threshold constraints, metric sql, model entities,
  add dataset, create metric, update metric, delete metric, remove constraint.
  Provides API reference, payload shapes, CRUD procedures, validation rules, and
  operational gotchas so Claude can work with the metastore directly.
---

# Semantic Layer — Reference

Use the commands in this plugin for structured operations:
`/sl-show` · `/sl-validate` · `/sl-build`

For **add / edit / remove** operations, work conversationally with `scripts/metastore.py`
(below). No slash command needed.

## Working Directory Context

Run `scripts/metastore.py` from the **user's project root** as
`python3 <skill>/scripts/metastore.py …`, where `<skill>` is this skill's base directory. It
writes only where you point it (`snapshot --out`), never into the skill directory.

---

## Auth & Setup

`metastore.py` resolves credentials itself, first match wins:

1. `--project ALIAS` — a project registered in kbagent. List them with
   `python3 <skill>/scripts/metastore.py projects` (runs `kbagent --json project list`).
   Use the alias the user names, the only one if there is one, otherwise ask. **Never
   auto-select among several.**
2. `KBC_TOKEN` + `KBC_STACK_URL` (or `KBC_URL`) environment variables.
3. Neither: ask the user for a **Storage API token** (Keboola UI → Settings → API Tokens) and
   the **connection URL** (e.g. `connection.eu-central-1.keboola.com`), then pass them as
   `KBC_TOKEN=… KBC_STACK_URL=… python3 <skill>/scripts/metastore.py …`.

Check the result with `whoami`: it prints the stack, the metastore URL, the project id and the
Snowflake DB. The metastore host is the connection host with `connection.` swapped for
`metastore.` on every cloud (`connection.keboola.com` → `metastore.keboola.com`); any other host
is an error, not a guess. A kbagent project logged in through the browser has no Storage token
the script can use — it says so; fall back to option 2 or 3.

> kbagent is **not required** for CRUD operations or `/sl-show`/`/sl-validate`.
> It is only needed for `/sl-build` (schema + SQL discovery) and `/sl-validate --deep`
> (phantom-field checks against Snowflake).

---

## metastore.py

Every command prints JSON. Exit 1 = bad input, 2 = API/environment error, 3 = `validate` found
errors.

| Task | Command |
|---|---|
| List models | `models` |
| All items of a model | `show --model UUID [--type metric\|dataset\|relationship\|glossary\|constraint]` |
| Validate | `validate --model UUID [--deep]` (remote) or `validate --file MODEL.json [--schemas SCHEMAS.json]` (local) |
| Add an item | `create <type> --model UUID --data JSON\|@file` |
| Add a model | `create-model --name N --dialect Snowflake\|BigQuery [--description D]` |
| Columns of tables (kbagent) | `--project ALIAS schemas TABLE_ID… --out SCHEMAS.json` |
| Edit an item | `update <type> <id-or-name> --model UUID --data JSON --dry-run`, then without `--dry-run` |
| Remove an item | `delete <type> <id-or-name> --model UUID --dry-run`, then without `--dry-run` |
| Back up everything | `snapshot --out DIR` |
| Push a /sl-build model file | `push --file MODEL.json [--model UUID]` |

`<type>` is `dataset`, `metric`, `relationship`, `glossary` or `constraint`.

The script wraps each item in the metastore's POST envelope (`name`, `data` with `modelUUID`,
`branch: main`, `schemaVersion: 1.0.0`, `scope: project`) and filters list results by
`modelUUID` itself, because the `?modelId` query parameter is unreliable. `--data` takes the
item fields below, not the envelope. A model's data is
`{"name": …, "description": …, "sql_dialect": "Snowflake"}`.

---

## Payload Shapes

### semantic-dataset
```json
{
  "name": "fact_revenue",
  "tableId": "out.c-gold.FACT_REVENUE",
  "fqn": "\"KEBOOLA_293\".\"out.c-gold\".\"FACT_REVENUE\"",
  "description": "...",
  "grain": "one row per transaction",
  "primaryKey": ["PK_REVENUE"],
  "fields": [
    { "name": "PK_REVENUE", "type": "string",  "role": "key",       "description": "..." },
    { "name": "AMOUNT",     "type": "decimal",  "role": "measure",   "description": "..." },
    { "name": "PERIOD",     "type": "string",   "role": "dimension", "description": "..." },
    { "name": "INS_DT",     "type": "datetime", "role": "timestamp", "description": "..." }
  ]
}
```

**FQN** — `"<DB>"."<schema>"."<table>"`, splitting the tableId on its **last** dot. The DB is
project-specific: `KEBOOLA_<projectId>` (e.g. `KEBOOLA_293`), shown by `whoami`. `push` fills
`fqn` in for you. **Never hardcode `KEBOOLA`** — a bare `KEBOOLA` reference fails at Snowflake
query time.

**Field roles:**
- `PK_*/FK_*` → `key`
- `*_DATE / DATE_* / INS_DT / UPD_DT` → `timestamp`
- Numeric amounts / values / rates → `measure`
- Everything else → `dimension`

**Field types:** use actual Snowflake type from `column_details[].type`.
`STRING`→`string` · `NUMERIC`→`decimal` or `integer` · never override STRING to boolean/date.

### semantic-metric
```json
{
  "name": "Total Revenue",
  "sql": "SUM(\"FACT_REVENUE\".\"AMOUNT\")",
  "dataset": "out.c-gold.FACT_REVENUE",
  "description": "..."
}
```
- `dataset` field is the **tableId**, not the dataset name
- `SUM`/`AVG`/`COUNT(DISTINCT)` on real columns only
- Never `SUM` a `_PCT`/ratio column — use `AVG`
- VERSION tables: only generate `SUM(CASE WHEN "T"."<col>" = '<value>' THEN ...)` metrics
  **after probing the column's actual distinct values**. Use the kbagent `query_data` MCP
  tool from `/sl-build` Step 2.5 (writes `/tmp/sl_version_samples.json`) — or for ad-hoc use:
  ```python
  import subprocess, json, csv, io
  payload = json.dumps({'query_name': f'probe {COL}',
      'sql_query': f'SELECT DISTINCT "{COL}" AS V FROM "{SCHEMA}"."{TABLE}" LIMIT 20'})
  r = subprocess.run(['kbagent','--json','tool','call','query_data',
                      '--project', PROJECT, '--input', payload],
                     capture_output=True, text=True)
  d = json.loads(r.stdout)['data']
  samples = set()
  for res in d.get('results', []):
      if res.get('isError'): continue
      for piece in res.get('content', []):
          p = json.loads(piece) if isinstance(piece, str) else piece
          csv_text = p.get('csv_data', '') if isinstance(p, dict) else ''
          for row in csv.DictReader(io.StringIO(csv_text)):
              if row.get('V'): samples.add(row['V'])
  ```
  Apply the VERSION rule **only if** `samples` contains a recognized literal — case-insensitive
  match against `{actual, budget, plan, forecast, baseline, target}`. Substitute the actual
  literal value from `samples` (preserve case) into the SQL. **If none match**, skip the
  VERSION-conditional metric and note in the model description: *"VERSION-style breakdown
  not generated for `<col>` — distinct values were `<samples>`."*

### semantic-relationship
```json
{
  "name": "fact_revenue_to_time",
  "from": "out.c-gold.FACT_REVENUE",
  "to":   "out.c-gold.DIM_DATE",
  "on":   "\"FACT_REVENUE\".\"PERIOD\" = \"DIM_DATE\".\"PK_DATE\"",
  "type": "left"
}
```
- `from`/`to` are tableIds · `on` uses bare table names (last segment of tableId)
- `type`: `left` or `inner`

### semantic-glossary
```json
{ "term": "EBITDA", "definition": "Earnings before interest, taxes, depreciation and amortization." }
```

### semantic-constraint
```json
{
  "name": "net_margin_critical",
  "constraintType": "range",
  "metrics": ["Net Profit Margin"],
  "ruleExpression": { "bounds": { "min": -2.0, "max": 0.05 } },
  "severity": "error"
}
```
- `severity` API accepts only: `error` / `warning` / `info`
- Encode 4-level health bands in the **name suffix**: `_critical` / `_warning` / `_healthy` / `_review`
- Downstream pipelines parse the suffix; `severity` is secondary
- `metrics[]` must contain **exact metric names** — any mismatch creates orphan FKs in DIM_METRIC_THRESHOLD
- `bounds`: omit `max` for open-ended upper bound (store as NULL downstream, never as 0)

---

## Validation Rules

When checking a model, flag these as errors:

- **PHANTOM FIELD** — field name not present in actual Snowflake table columns
- **DANGLING REL** — relationship `from`/`to` tableId not in any dataset
- **REL PHANTOM** — column in relationship `on` clause not in its table
- **DANGLING METRIC** — metric `dataset` tableId not in any dataset
- **METRIC PHANTOM** — column referenced in metric `sql` not in its table
- **AGG ON STRING** — `SUM`/`AVG` directly on a STRING column
- **SUM ON PCT** — `SUM(...)` where column name contains `PCT`
- **DUPLICATES** — duplicate `name` within datasets/metrics/relationships, or `term` in glossary
- **CONSTRAINT ORPHAN** — constraint `metrics[]` entry has no matching semantic-metric name

Warn (non-blocking):
- Constraint name lacks `_critical/_warning/_healthy/_review` suffix

---

## CRUD Operations

Resolve the project and `MODEL_UUID` first (`models`). Before any write, take a `snapshot`.

### Add an entity

Build the payload from the shapes above and show it to the user before running `create`. For a
constraint, every name in `metrics[]` must be an existing semantic-metric; `create` refuses it
otherwise, because a missing name becomes an orphan FK in downstream `DIM_METRIC_THRESHOLD`.

### Edit an entity

Run `update … --dry-run` and show the user the plan: the current values, the changes and, for a
metric rename, the constraints it will update and the `CODE_METRIC` change. Run it without
`--dry-run` only after they confirm.

`update` sends a partial `PATCH` with only the changed fields. The object keeps its UUID and
gains a revision, so history survives and references by UUID stay valid. A metric rename also
patches every constraint whose `metrics[]` names it. **Do not edit by DELETE + POST**: it mints
a new UUID, resets revision history, breaks references to the old UUID and leaves the layer
missing the object if the POST fails.

> **⚠ Dataset/relationship renames** are not cascaded. Renaming a dataset's *semantic name* is
> safe. Changing its `tableId` breaks all metrics and relationships pointing to it — coordinate
> those changes manually.

### Remove an entity

Run `delete … --dry-run`; for a metric it lists the constraints that reference it. Tell the user,
and delete only after they confirm.

---

## Operational Gotchas

**Renaming a metric changes its CODE_METRIC** — downstream pipelines derive
`CODE_METRIC = re.sub(r"[^A-Z0-9]+","_", name.upper()).strip("_")`. Any SQL
joining on `CODE_METRIC` breaks silently if a metric is renamed. Prefer additive changes.

**Constraint severity has only 3 API levels** — `error`/`warning`/`info` isn't enough
for 4-band health UIs. Encode real severity in the constraint name suffix instead.

**`sql_dialect` is snake_case and a closed set** — exactly `'Snowflake'` or `'BigQuery'`,
capitalized. camelCase `sqlDialect` is rejected with `422 missing property 'sql_dialect'`,
and a lowercase value with `422 value must be one of 'Snowflake', 'BigQuery'`. Both errors
surface only as a generic "Validation failed", so they are easy to misdiagnose. Take the
project's real backend from the stack rather than assuming Snowflake.

**modelUUID differs per project** — dev and prod have different UUIDs for the same
logical model. When promoting, fetch the target project's model list to find its UUID,
then replace `modelUUID` on each item before POSTing.

**Snapshot before destructive changes** — `snapshot --out DIR` saves every item of every type;
the metastore has no undo.
