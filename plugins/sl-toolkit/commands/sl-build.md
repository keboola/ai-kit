---
name: sl-build
description: Greenfield wizard — builds a complete semantic layer model from scratch via schema discovery, SQL analysis, and AI generation. Only triggered by explicit /sl-build invocation. Not triggered by conversational mentions of the semantic layer.
allowed-tools:
  - Bash
  - AskUserQuestion
argument-hint: "[project-alias]"
---

# Build Semantic Layer — Greenfield Wizard

Schema discovery → SQL context → business questions → generate → validate → push.

---

## Step 0 — Setup

Load the `semantic-layer` skill and follow its **Two clients, one rule** and **Auth & Setup**.
`MS` below stands for
`python3 "${CLAUDE_PLUGIN_ROOT}/skills/semantic-layer/scripts/metastore.py"` (scripts/metastore.py of that skill).

```bash
export KBAGENT_CONVERSATION_ID="$(uuidgen)"
```

Resolve the project and store the chosen kbagent alias as `PROJECT`. **Never auto-select a
project.** Then:

```bash
kbagent --json semantic-layer model list --project "$PROJECT"   # existing models
kbagent --json storage tables --project "$PROJECT" > /tmp/sl_tables.json
```

If kbagent is **not** available: skip Step 2 schema fetch — ask the user instead:
*"No kbagent detected. Please describe your tables (names + what they contain) and top KPIs, and I'll generate the model from that."*
Then proceed directly to Step 3 using the user's description.

If models already exist ask: **"Update an existing model or create new?"**
Remember the chosen model id as `UPDATE_ID` (none for a new model).

---

## Step 1 — Business questions

> 1. **What does this data model?**
> 2. **Top KPIs the business tracks** — numbers on an exec dashboard
> 3. **Which buckets/layers are gold/authoritative?** (or 'I don't know')

Infer from schemas and SQL if the user doesn't know.

---

## Step 2 — Schema + SQL discovery

**Only run this step if kbagent is available** (detected in Step 0). If not, skip to Step 3.

**Filter** — prefer `out.*`, `fact_*`, `dim_*`, mart/L2 buckets. Skip `sys_*`, `tmp_*`, 0-row tables. Show shortlist, ask *"ok or remove any?"*

Fetch the shortlisted tables' columns (10 in parallel):

```bash
MS schemas TABLE_ID [TABLE_ID …] --project "$PROJECT" --out /tmp/sl_schemas.json
```

Each entry is kbagent's `storage table-detail` data: columns, types and `sql_path`, the table's
warehouse location that becomes the dataset `fqn` in Step 5.

Also fetch SQL transformation context (run in parallel with schemas):

```bash
kbagent --json config list --project "$PROJECT" > /tmp/sl_transforms.json 2>/dev/null || echo '{}' > /tmp/sl_transforms.json
```

Extract SQL from `keboola.snowflake-transformation` configs and use it to inform metric formulas in Step 3.

---

## Step 2.5 — Probe VERSION-candidate columns

Skip this step if kbagent is not available. Scan each table's schema for candidate
columns and probe their distinct Snowflake values. The probe drives Step 3's
VERSION-rule decision — without it, the LLM cannot know whether `'Actual'`/`'Budget'`
literals are valid. Probing uses kbagent's `query_data` MCP tool, which runs SQL
against the project's Snowflake warehouse via the keboola-mcp-server query service.

Candidate naming covers both flat (`VERSION`, `SCENARIO`) and prefixed
(`DIM_*_VERSION`, `TYPE_*`) conventions used across customer projects:

```python
import subprocess, json, os, re, csv, io
from concurrent.futures import ThreadPoolExecutor, as_completed

schemas = json.load(open('/tmp/sl_schemas.json'))
ENV = {**os.environ}

CANDIDATE_RE = re.compile(
    r'^((?:DIM_|TYPE_|CODE_)?(?:VERSION|SCENARIO|VARIANT|PERIOD_TYPE)'
    r'|TYPE_[A-Z_]+|[A-Z_]+_(?:VERSION|SCENARIO|VARIANT))$', re.I)

def probe(tid_col):
    tid, col = tid_col
    # tableId shape: out.c-bucket.TABLE → schema "out.c-bucket", table "TABLE"
    schema, table = tid.rsplit('.', 1)
    q = f'SELECT DISTINCT "{col}" AS V FROM "{schema}"."{table}" LIMIT 20'
    payload = json.dumps({'query_name': f'sl-build probe {col}', 'sql_query': q})
    r = subprocess.run(
        ['kbagent','--json','tool','call','query_data',
         '--project', PROJECT, '--input', payload],
        capture_output=True, text=True, env=ENV, timeout=60)
    try:
        d = json.loads(r.stdout).get('data', {})
        # Response: {"results":[{"content":[{"csv_data":"V\r\nA\r\nB\r\n"}],"isError":false}]}
        for res in d.get('results', []):
            if res.get('isError'): continue
            for piece in res.get('content', []):
                if isinstance(piece, str):
                    try: piece = json.loads(piece)
                    except Exception: continue
                csv_text = piece.get('csv_data') if isinstance(piece, dict) else None
                if csv_text:
                    rows = list(csv.DictReader(io.StringIO(csv_text)))
                    return tid, col, [row['V'] for row in rows if row.get('V')]
    except Exception:
        pass
    return tid, col, []

candidates = [(tid, c['name'])
              for tid, d in schemas.items()
              for c in d.get('column_details', [])
              if CANDIDATE_RE.match(c.get('name',''))]

samples = {}
if candidates:
    with ThreadPoolExecutor(max_workers=10) as ex:
        for tid, col, values in (f.result() for f in
                                  as_completed({ex.submit(probe, tc): tc for tc in candidates})):
            samples.setdefault(tid, {})[col] = values
json.dump(samples, open('/tmp/sl_version_samples.json','w'), indent=2)
print(f"Probed {len(candidates)} VERSION-like columns; results in /tmp/sl_version_samples.json")
```

If kbagent SQL probing fails or returns empty for every candidate, write `{}` to the
samples file — Step 3 will then skip all VERSION-conditional metrics.

---

## Step 3 — Generate

Build `/tmp/sl_model.json` with keys:
```json
{"name": "...", "description": "...", "datasets": [...],
 "metrics": [...], "relationships": [...], "glossary": [...], "constraints": [...]}
```

Leave `fqn` out of datasets: Step 5 fills it in from each table's `sql_path`. `sql_dialect` may
be left out too: Step 5 takes it from the tables' backend (a declared one must match it).

Use **payload shapes, field roles, VERSION rule, and constraint encoding** from the `semantic-layer` skill.
Prefer SQL formulas found in transformation context over guesses.

**For the VERSION rule**: read `/tmp/sl_version_samples.json` first. For each `(tableId, column)`,
only emit a `SUM(CASE WHEN "<col>" = '<literal>' THEN ...)` metric if the column's distinct
values (from the probe) include any of `{actual, budget, plan, forecast, baseline, target}`
case-insensitively. Substitute the *actual literal* from the probe (preserve case) into the SQL.
Otherwise skip the VERSION-conditional metric and note in the model description which columns
were skipped and what their distinct values were.

---

## Step 4 — Validate

Validate the local file — do **not** fetch from the metastore here; nothing has been pushed yet:

```bash
MS validate --file /tmp/sl_model.json --schemas /tmp/sl_schemas.json
```

Fix all errors and re-run until `errors` is empty.

---

## Step 5 — Confirm & Push

Show summary and ask *"Confirm model name and say 'go'."* Never push without explicit 'go'.

```bash
MS bundle --file /tmp/sl_model.json --schemas /tmp/sl_schemas.json --out /tmp/sl_import.json
# new model (skip when updating; then MODEL is "$UPDATE_ID", and the sql_dialect bundle printed
# must equal that model's sql_dialect from `model list`, or stop and tell the user):
kbagent --json semantic-layer model create --project "$PROJECT" --name "<name>" \
  --sql-dialect "<model.sql_dialect bundle printed>" --description "<description>"   # MODEL = data.model.id
kbagent --json semantic-layer import --project "$PROJECT" --model "$MODEL" --file /tmp/sl_import.json
```

`bundle` sets each dataset's `fqn` from its table's `sql_path`, refuses a table without one, and
prints the model's `sql_dialect` (Snowflake or BigQuery) from the tables' backend.
`import` posts datasets, metrics, relationships, glossary and constraints in that order. An item
whose name already exists in the model is skipped; re-run with `--overwrite` only after the user
agrees to replace those items. Report the per-type `created` / `skipped` / `failed` counts.

Without kbagent (the user described the tables in Step 0), push with
`MS push --file /tmp/sl_model.json [--model "$UPDATE_ID"]`: it reads each table's location from
Storage, then creates the model and posts every item.
