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

The `semantic-layer` skill auto-loads; it runs `skills/semantic-layer/scripts/metastore.py` for every metastore call and documents the payload shapes, validation rules and cascade-rename handling.

## Requirements

- **`/sl-show`, `/sl-validate` (basic), CRUD**: only a Keboola Storage API token needed
- **`/sl-build`** and **`/sl-validate --deep`**: also require [kbagent](https://github.com/keboola/kbagent)

## Auth

`scripts/metastore.py` resolves credentials, first match wins:
1. `--project ALIAS` — a project registered in kbagent (`metastore.py projects` lists them via `kbagent --json project list`; the token comes from kbagent's config, found the way kbagent finds it on macOS, Linux and Windows)
2. `KBC_TOKEN` + `KBC_STACK_URL` / `KBC_URL` environment variables
3. Otherwise Claude asks for a token and connection URL

The metastore URL is the connection URL with `connection.` swapped for `metastore.`, on GCP, AWS and Azure alike (`connection.keboola.com` → `metastore.keboola.com`). A host that does not start with `connection.` is an error.

## Key design decisions

**Edits use PATCH** — `PATCH /api/v1/repository/{type}/{id}` updates in place, preserving the object's UUID and bumping its revision. Never DELETE + POST: that mints a new UUID, resets revision history, and breaks anything referencing the old one.

**Constraint cascade on rename** — renaming a metric auto-updates constraint `metrics[]` references to prevent orphan FKs in `DIM_METRIC_THRESHOLD` tables.

**Severity encoding** — the API accepts only `error`/`warning`/`info`. Encode real 4-band severity in the constraint name suffix (`_critical`, `_warning`, `_healthy`, `_review`).

**modelUUID per project** — dev and prod have different UUIDs. When promoting, fetch the target project's model list to find its UUID, then replace `modelUUID` on each item.

## Versioning

Current version: **3.1.0**

- v1.0.0 — single monolithic `semantic-layer` build-wizard skill (as `sl-builder`)
- v2.0.0 — 3 focused commands + CRUD in reference skill; multi-cloud auth; constraint push fix; cascade rename with rollback (as `sl-builder`)
- v3.0.0 — renamed `sl-builder` → `sl-toolkit` to reflect the expanded scope (build + show + validate + conversational CRUD). No functional changes from v2.0.0; reinstall under the new slug.
- v3.1.0 — AWS stacks reach their own metastore (they used to go to `us-east4.gcp`). Metastore code moved from the markdown into the tested `scripts/metastore.py`; no macOS-only kbagent config path.
