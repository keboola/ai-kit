---
name: semantic-layer
description: "Use when creating, inspecting, validating or changing a Keboola semantic layer model in the metastore: semantic datasets, metrics (metric SQL), relationships, glossary terms and threshold constraints. Covers the metastore API, payload shapes, CRUD and validation rules. Not for row/column-level security (rls-policies), for migrating a Power BI model (powerbi-to-sl), or for querying an existing semantic layer from a data app (semantic-layer-usage)."
---

# Semantic Layer — Reference

Use the commands in this plugin for structured operations:
`/sl-show` · `/sl-validate` · `/sl-build`

For **add / edit / remove** operations, work conversationally (below). No slash command needed.

## Working Directory Context

Run every command from the **user's project root**. `scripts/metastore.py` is called as
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/semantic-layer/scripts/metastore.py" …` (written `MS`
below). It writes only where you point it (`--out`), never into the skill directory.

---

## Two clients, one rule

| kbagent installed (`command -v kbagent`) | No kbagent |
|---|---|
| `kbagent --json semantic-layer …` (alias `sl`) does every metastore call. `MS` only does local work: `validate --file`, `schemas`, `bundle`. | `MS` calls the metastore itself with `KBC_TOKEN` + `KBC_STACK_URL`. |

Never mix them for one task, and never read kbagent's config file for a token: kbagent never
prints one, and it holds browser-login projects that have no Storage token at all.

## Auth & Setup

**With kbagent.** List projects with `kbagent --json project list` and pass `--project ALIAS`
to every command. Use the alias the user names, the only one if there is one, otherwise ask.
**Never auto-select among several.** A user with only a Storage API token can still use
kbagent without registering it: prefix each command with
`KBAGENT_PROJECT_FROM_ENV=1 KBC_TOKEN=… KBC_STORAGE_API_URL=https://connection…` and pass
`--project __env__`.

**Without kbagent.** Set `KBC_TOKEN` + `KBC_STACK_URL` (or `KBC_URL`); if they are missing, ask
the user for a **Storage API token** (Keboola UI → Settings → API Tokens) and the
**connection URL** (e.g. `connection.eu-central-1.keboola.com`). `MS whoami` prints the stack,
the metastore URL and the project id. The metastore host is the connection host with
`connection.` swapped for `metastore.` on every cloud (`connection.keboola.com` →
`metastore.keboola.com`); any other host is an error, not a guess.

`/sl-build` discovery (tables, columns, SQL, value probes) needs kbagent.

---

## Commands

`kbagent` rows read `kbagent --json semantic-layer <cmd> --project ALIAS`; `--model` takes a
model name or UUID and may be left out when the project has one model. Each prints kbagent's
JSON envelope (`status`, `data`, or `error`).

| Task | With kbagent | Without kbagent (`MS`) |
|---|---|---|
| List models | `model list` | `models` |
| All items of a model | `show --model M [--type metric\|dataset\|relationship\|glossary\|constraint]` | `show --model UUID [--type …]` |
| Validate a model | `validate --model M [--deep]` | `validate --model UUID` |
| Validate a local model file | `MS validate --file MODEL [--schemas SCHEMAS.json]` | same |
| Columns + `sql_path` of tables | `MS schemas [TABLE_ID…] [--file MODEL] --project ALIAS --out SCHEMAS.json` | — |
| Create a model | `model create --name N --sql-dialect Snowflake\|BigQuery [--description D]` | `create-model --name N --dialect …` |
| Push a model file or directory | `MS bundle --file MODEL --schemas SCHEMAS.json --out IMPORT.json`, then `import --model M --file IMPORT.json [--dry-run] [--overwrite]` | `push --file MODEL [--model UUID]` |
| Add one item | see **Add an entity** | `create <type> --model UUID --data JSON\|@file` |
| Edit an item | `edit <type> --name NAME --new-… [--yes]` (glossary: `--term T --new-term`/`--new-definition`) | `update <type> <id-or-name> --model UUID --data JSON --dry-run`, then without `--dry-run` |
| Remove an item | `remove <type> --name NAME --yes` (glossary: `--term T`), after the user confirms | `delete <type> <id-or-name> --model UUID --dry-run`, then without |
| Back up everything | `export --model M -o FILE` | `snapshot --out DIR` |

`MODEL` is a `/sl-build` model file (`{"name", "description", "sql_dialect", "datasets": [...],
"metrics": [...], "relationships": [...], "glossary": [...], "constraints": [...]}`) or a
powerbi-to-sl output directory (`semantic-model.json` plus one folder per type). `<type>` is
`dataset`, `metric`, `relationship`, `glossary` or `constraint`.

`MS` exits 1 on bad input, 2 on an API or environment error (also when some pushed items
failed; the JSON lists them) and 3 when `validate` found errors. kbagent's `import` reports
`created`, `skipped`, `overwritten` and `failed` per type; any `failed` entry is a failure.

`MS push` and `MS create` wrap each item in the metastore's POST envelope (`name`, `data` with
`modelUUID`, `branch: main`, `schemaVersion: 1.0.0`, `scope: project`) and filter list results
by `modelUUID` themselves, because the `?modelId` query parameter is unreliable. `--data` takes
the item fields below, not the envelope.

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

**FQN** — the table's warehouse location, built from its bucket's Storage `backendPath`:
`"<DB>"."<schema>"."<table>"` on Snowflake, `` `<dataset>`.`<table>` `` on BigQuery (with the GCP
project in front when Storage reports one). A **linked bucket** points at the source project's
database, so never build the FQN from the project id. kbagent's `storage table-detail` (and so
`MS schemas`) returns it as `sql_path`; `MS bundle` and `MS push` fill `fqn` in from it and
refuse a table that has none. `kbagent semantic-layer validate --deep` reports a stored `fqn`
that no longer matches (`FQN_MISMATCH`).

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
  "rule": "Net Profit Margin >= -2.0 AND Net Profit Margin <= 0.05",
  "severity": "error"
}
```
- `severity` API accepts only: `error` / `warning` / `info`
- Encode 4-level health bands in the **name suffix**: `_critical` / `_warning` / `_healthy` / `_review`
- Downstream pipelines parse the suffix; `severity` is secondary
- `metrics[]` must contain **exact metric names** — any mismatch creates orphan FKs in DIM_METRIC_THRESHOLD
- `rule` is a **string** expression over the metric names (`profit <= revenue`). The metastore
  rejects any key it does not know, so an object such as `ruleExpression: {bounds: …}` fails
  with a bare `422 Validation failed`. For an open-ended range write only the lower bound
  (`Net Profit Margin >= 0.15`), never an upper bound of 0
- `constraintType`: `inequality`, `equality`, `range`, `composition`, `exclusion`, `temporal` or
  `conditional`; `name` matches `^[a-z][a-z0-9_]*$`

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
- **CONSTRAINT RULE** — constraint has no `rule` string (checked by `MS validate --file`)

Warn (non-blocking):
- Constraint name lacks `_critical/_warning/_healthy/_review` suffix

---

## CRUD Operations

Resolve the project and model first. Before any write, back the model up (`export` /
`MS snapshot`).

### Add an entity

Build the payload from the shapes above and show it to the user. With kbagent, put it in a
small model file (for example `{"datasets": [ … ]}`) and push it like a full model: `MS bundle`,
then `import` into the existing model. kbagent's single-item `add` commands take only flags
(no dataset `fields`), so they do not fit hand-built payloads. Without kbagent, use `MS create`.
For a constraint, every name in `metrics[]` must be an existing semantic-metric (`MS validate
--file` and `MS create` check it): a missing name becomes an orphan FK in downstream
`DIM_METRIC_THRESHOLD`.

### Edit an entity

Show the user the plan first: the current values, the changes and, for a metric rename, the
constraints it will update and the `CODE_METRIC` change. Run the write only after they confirm.

- With kbagent: `edit <type> --name NAME --new-…` (a glossary term: `--term T` with
  `--new-term` / `--new-definition`) updates in place; a metric rename also
  updates every constraint that names it (`--yes` skips its prompt, so pass it only after the
  user confirmed). To change fields `edit` has no flag for (a dataset's `fields`, for example),
  `export` the model, change the item in a model file, and `import --overwrite` it.
- Without kbagent: `MS update … --dry-run` prints that plan; run it again without `--dry-run`.

A metric rename updates the constraints' `metrics[]`, **not their `rule` text**, which still
names the old metric. Show those rules in the plan and, after the rename, update each one
(`edit constraint --name C --new-rule "…"` / `MS update constraint C --data '{"rule": "…"}'`).

Both send an in-place update: the object keeps its UUID and gains a revision, so history
survives and references by UUID stay valid. **Do not edit by DELETE + POST**: it mints a new
UUID, resets revision history, breaks references to the old UUID and leaves the layer missing
the object if the POST fails.

> **⚠ Dataset/relationship renames** are not cascaded. Renaming a dataset's *semantic name* is
> safe. Changing its `tableId` breaks all metrics and relationships pointing to it — coordinate
> those changes manually.

### Remove an entity

For a metric, list the constraints that name it first (`show --type constraint`, or `MS
delete … --dry-run`). Tell the user, and delete only after they confirm (`remove … --yes` /
`MS delete` without `--dry-run`).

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
logical model. `kbagent semantic-layer promote --from-project A --to-project B` copies a model
and rewrites `modelUUID`; `import --model` does the same for a file.

**Back up before destructive changes** — `kbagent … export` or `MS snapshot --out DIR` saves
every item; the metastore has no undo.
