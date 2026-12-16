# sl-toolkit Plugin

Semantic layer tools for Keboola — inspect, validate, and build models via the metastore API. Works with or without the Semantic Layer data app.

## Installation

```bash
/plugin install sl-toolkit
```

## Commands

| Command | Description |
|---|---|
| `/sl-show` | List all datasets, metrics, relationships, constraints, and glossary terms in a model |
| `/sl-validate` | Validate a model for phantom fields, dangling refs, constraint orphans, AGG-on-STRING, SUM-on-PCT. Add `--deep` to check against actual Snowflake schemas (requires kbagent) |
| `/sl-build` | Greenfield wizard — schema discovery → SQL analysis → generate → validate → push |

## Add / Edit / Remove

CRUD operations don't need a slash command — just work conversationally:

> *"Add a metric for Net Profit Margin on the KPI dashboard table"*
> *"Rename the Revenue metric to Total Revenue"*
> *"Remove the test_metric constraint"*

The `semantic-layer` skill auto-loads; it runs `kbagent --json semantic-layer …` for metastore calls (or `skills/semantic-layer/scripts/metastore.py` when kbagent is not installed) and documents the payload shapes, validation rules and cascade-rename handling.

## Requirements

- **With [kbagent](https://github.com/keboola/cli)** (recommended): every command and CRUD operation goes through `kbagent --json semantic-layer …`, for any project kbagent holds, browser-login projects included. A bare Storage token works too: `KBAGENT_PROJECT_FROM_ENV=1 KBC_TOKEN=… KBC_STORAGE_API_URL=…` and `--project __env__`.
- **Without kbagent**: `/sl-show`, `/sl-validate` (basic), CRUD and pushing a model file run on `scripts/metastore.py` with `KBC_TOKEN` + `KBC_STACK_URL` (or `KBC_URL`). `/sl-build` discovery and `/sl-validate --deep` need kbagent.

`scripts/metastore.py` never reads kbagent's config file. With kbagent it only does local work: `validate --file`, `schemas` (column details and `sql_path` through the kbagent CLI) and `bundle` (a model file or powerbi-to-sl directory → a `kbagent semantic-layer import` file).

The metastore URL is the connection URL with `connection.` swapped for `metastore.`, on GCP, AWS and Azure alike (`connection.keboola.com` → `metastore.keboola.com`). A host that does not start with `connection.` is an error.

**Dataset FQN** — a dataset's `fqn` is its table's warehouse location from the bucket's Storage `backendPath` (kbagent's `sql_path`), so linked buckets and BigQuery projects get the right database, not `KEBOOLA_<projectId>`.

## Key design decisions

**Edits update in place** — kbagent `edit` and `metastore.py update` (`PATCH /api/v1/repository/{type}/{id}`) update in place, preserving the object's UUID and bumping its revision. Never DELETE + POST: that mints a new UUID, resets revision history, and breaks anything referencing the old one.

**Constraint cascade on rename** — renaming a metric auto-updates constraint `metrics[]` references to prevent orphan FKs in `DIM_METRIC_THRESHOLD` tables.

**Severity encoding** — the API accepts only `error`/`warning`/`info`. Encode real 4-band severity in the constraint name suffix (`_critical`, `_warning`, `_healthy`, `_review`).

**modelUUID per project** — dev and prod have different UUIDs. `kbagent semantic-layer promote` and `import --model` rewrite `modelUUID` for the target model.

## Versioning

Current version: **3.2.0**

- v1.0.0 — single monolithic `semantic-layer` build-wizard skill (as `sl-builder`)
- v2.0.0 — 3 focused commands + CRUD in reference skill; multi-cloud auth; constraint push fix; cascade rename with rollback (as `sl-builder`)
- v3.0.0 — renamed `sl-builder` → `sl-toolkit` to reflect the expanded scope (build + show + validate + conversational CRUD). No functional changes from v2.0.0; reinstall under the new slug.
- v3.1.0 — AWS stacks reach their own metastore (they used to go to `us-east4.gcp`). Metastore code moved from the markdown into the tested `scripts/metastore.py`; no macOS-only kbagent config path.
- v3.2.0 — The skill and commands use `kbagent --json semantic-layer …` when kbagent is installed; `scripts/metastore.py` no longer reads kbagent's config and keeps only the `KBC_TOKEN` path plus local helpers (`validate --file`, `schemas`, `bundle`). Dataset `fqn` comes from the table's Storage `backendPath`, so linked buckets and BigQuery work; `push` accepts BigQuery models and powerbi-to-sl directories.
