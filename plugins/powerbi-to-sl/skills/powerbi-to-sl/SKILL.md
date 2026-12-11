---
name: powerbi-to-sl
description: "Use when migrating an existing Microsoft Power BI semantic model into a Keboola semantic layer: the user has Power BI artifacts (a TMDL folder exported with the Power BI Modeling MCP server, *_semantic_layer.json, .bim or .pbip) and wants Keboola semantic datasets, metrics and relationships. Maps tables, DAX measures (kept verbatim and flagged for SQL translation) and relationships to JSON ready to push with sl-toolkit. Not for editing a Keboola semantic layer that already exists (semantic-layer)."
---

# powerbi-to-sl — Power BI → Keboola Semantic Layer Migration

Read existing PowerBI artifacts → map to Keboola SL payloads → write JSON
files → user confirms → push with `sl-toolkit`. Companion to
`sl-toolkit` (greenfield); this is the brownfield path.

## Working Directory Context

Run everything from the **user's project root**. `scripts/migrate.py` lives in the plugin
directory (`${CLAUDE_PLUGIN_ROOT}`) and writes only to the
`--output` directory you pass, by default `./out/` in the user's project.

---

## Step 0 — Identify input

Ask the user for the path to the PowerBI artifacts (AskUserQuestion, or a plain question in
chat; the shell is non-interactive, so `read -p` cannot prompt). Then detect the format,
with the path they gave in place of `<INPUT_DIR>`:

```bash
python3 -c "
import os, sys
p = sys.argv[1]
tmdl = [f for f in os.listdir(p) if f.endswith('.tmdl')] if os.path.isdir(p) else []
jsons = [f for f in os.listdir(p) if f.endswith('_semantic_layer.json')] if os.path.isdir(p) else []
if tmdl: print('tmdl')
elif jsons: print('per-table-json')
else: print('unknown')
" "<INPUT_DIR>"
```

If `unknown`, ask the user to clarify, or have them run Microsoft's Power BI
Modeling MCP with `--readonly` against their dataset to produce TMDL first.

---

## Step 1 — Business questions (before mapping)

> "Three quick questions:
> 1. **What is the Keboola bucket prefix for these tables?** (e.g.,
>    `in.c-pbi-migration` — used to build `tableId` for each
>    semantic-dataset)
> 2. **Semantic model name + display name?** (e.g.,
>    `acme-pbi-migration` / "Acme Power BI Migration")
> 3. **Snowflake or BigQuery dialect?** (default: Snowflake)"

Persist answers as `BUCKET_PREFIX`, `MODEL_NAME`, `MODEL_DISPLAY`, `DIALECT`.

---

## Step 2 — Run the migrator

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/migrate.py" \
  --input "<INPUT_DIR>" \
  --input-format "$FORMAT" \
  --bucket-prefix "$BUCKET_PREFIX" \
  --model-name "$MODEL_NAME" \
  --model-display "$MODEL_DISPLAY" \
  --dialect "$DIALECT" \
  --output ./out/
```

Output layout:

```
out/
  semantic-model.json
  semantic-dataset/
    <bucket-prefix>.<table>.json   # one per PowerBI table
  semantic-metric/
    <measure-slug>.json            # one per PowerBI measure
  semantic-relationship/
    <from>__<to>.json              # one per PowerBI relationship
  WARNINGS.md                      # DAX-not-translated, unmapped types, etc.
```

---

## Step 3 — Review WARNINGS.md with the user

The migrator preserves DAX measure expressions verbatim in
`semantic-metric.sql`. Show the user `WARNINGS.md` and ask whether to:

- **Punt** — leave DAX in place; downstream Kai (or a human) rewrites as SQL
  on-demand.
- **Auto-translate trivial cases** — `SUM('Table'[Col])` → `SUM("Table"."Col")`,
  `COUNT`, `DISTINCTCOUNT`, `AVERAGE`. Anything with `CALCULATE`, filter
  context, `RELATED`, time-intelligence, or variables stays flagged.
- **Human pass** — open the WARNINGS list and rewrite line by line.

Default: punt + show the list. Trivial-case translation is opt-in.

---

## Step 4 — Validate against Keboola SL schemas (jsonschema)

```bash
python3 -c "
import json, jsonschema, glob, sys, os
schemas_dir = os.environ['SCHEMAS_DIR']
schemas = {
    name: json.load(open(f'{schemas_dir}/semantic-{name}_schema_1.0.0.json'))
    for name in ['model','dataset','metric','relationship']
}
errs = 0
for kind, schema in schemas.items():
    pattern = './out/semantic-model.json' if kind == 'model' else f'./out/semantic-{kind}/*.json'
    for f in glob.glob(pattern):
        try:
            jsonschema.validate(json.load(open(f)), schema)
        except jsonschema.ValidationError as e:
            errs += 1
            print(f'❌ {f}: {e.message}')
print(f'{errs} validation errors' if errs else '✅ all valid')
"
```

The same validation runs as a pytest assertion in `tests/test_smoke.py`. Set
`SCHEMAS_DIR` to the directory containing the Keboola metastore semantic-*
JSON schemas.

---

## Step 5 — Push (optional, gated on user confirmation)

Confirm with the user before any write. The push needs the `sl-toolkit` plugin: load its
`semantic-layer` skill, which defines `MS` (its `scripts/metastore.py`) and the project
choice (**Auth & Setup**). Push `./out/` as a whole with the skill's **Push a model file or
directory** row; it reads the directory as it is, so add `semantic-glossary/` or
`semantic-constraint/` folders (one JSON object per file) first if the user wants glossary
terms or constraints in the model.

With kbagent:

```bash
# Column details and sql_path of every table the datasets point at
MS schemas --file ./out/ --project "$PROJECT" --out ./out/schemas.json
MS bundle --file ./out/ --schemas ./out/schemas.json --out ./out/import.json
kbagent --json semantic-layer model create --project "$PROJECT" --name "$MODEL_NAME" \
  --sql-dialect "<model.sql_dialect bundle printed>"   # MODEL = data.model.id
kbagent --json semantic-layer import --project "$PROJECT" --model "$MODEL" --file ./out/import.json
```

Without kbagent (`KBC_TOKEN` + `KBC_STACK_URL` set): `MS push --file ./out/`.

Each dataset's `fqn` becomes its table's real warehouse location (the bucket's Storage
`backendPath`), replacing the placeholder the migrator writes. A table that does not exist in
Storage under `<BUCKET_PREFIX>.<table>` stops the push before anything is written. The migrator
slugifies table names (`Sales Orders` → `sales-orders`), so compare the ids with
`kbagent --json storage tables` first. To fix one, change it everywhere in `./out/`: the
dataset's `tableId`, the metrics' `dataset` and the relationships' `from` / `to`. A dialect that
does not match the tables' backend stops it too. Report the per-type created / skipped / failed counts.

---

## Mapping reference

| Power BI                                | Keboola SL                          |
|-----------------------------------------|-------------------------------------|
| `tables[].name`                         | `semantic-dataset.name` + `tableId` |
| `tables[].description`                  | `semantic-dataset.description`      |
| `tables[].columns[].name`               | `semantic-dataset.fields[].name`    |
| `tables[].columns[].dataType`           | `semantic-dataset.fields[].type` *  |
| `tables[].columns[].description`        | `semantic-dataset.fields[].description` |
| PK column hints                         | `semantic-dataset.primaryKey`       |
| `tables[].measures[].expression` (DAX)  | `semantic-metric.sql` (verbatim)    |
| `tables[].measures[].description`       | `semantic-metric.description`       |
| `relationships[]`                       | `semantic-relationship`             |

*Type mapping*: `string`→`string`, `int64`/`integer`→`integer`,
`double`/`decimal`/`currency`→`decimal`, `dateTime`/`date`→`datetime`/`date`,
`boolean`→`boolean`. Unknown types fall back to `string` and get logged.

---

## Known gotchas

- **Per-table JSON loses Power Query M steps.** The older
  `get_semantic_model` output does not capture M expressions. If full
  fidelity is required, re-extract with Microsoft's Power BI Modeling MCP
  `--readonly` flag to produce TMDL, which captures DAX **and** M natively.
- **DAX ≠ SQL.** Verbatim preservation is the default; downstream Kai or a
  human translates. `CALCULATE`, `RELATED`, time-intelligence, and variables
  do not survive trivial translation.
- **PowerBI table names contain spaces and non-ASCII characters.** Slugify
  for filenames; keep originals in `name`/`displayName`. UTF-8 paths are
  fine on macOS/Linux but watch for filesystem-quirky environments.
- **PK detection is best-effort.** Power BI doesn't always mark PKs
  explicitly; the migrator uses (a) explicit `isKey` markers in TMDL,
  (b) relationship `to` columns as a heuristic, (c) falls back to empty
  primaryKey + a WARNINGS entry asking the user to pick.
- **Relationship cardinality.** `manyToOne` and `oneToOne` → `inner`;
  `oneToMany` → `left` from the "many" side. `manyToMany` produces a
  WARNINGS entry — the SL model expects star-schema friendliness.

---

## Why two skills exist (powerbi-to-sl vs. sl-toolkit)

| Aspect       | `sl-toolkit`                          | `powerbi-to-sl` (this)            |
|--------------|---------------------------------------|-----------------------------------|
| Direction    | Greenfield (Keboola tables → SL)      | Brownfield (Power BI → SL)        |
| Input        | Keboola storage + SQL transformations | TMDL folder or per-table JSON     |
| Generation   | LLM-driven from schema + KPIs         | Mechanical structural translation |
| Validation   | Auto-fix + LLM critique               | jsonschema validate + WARNINGS    |
| Push         | Owns push pipeline                    | Pushes `./out/` with `sl-toolkit` |

When both are installed, this skill *produces* SL payloads and *delegates*
push to `sl-toolkit`. Reuse, not overlap.
