# sl-toolkit tests

Regression tests for the semantic-layer plugin. Catches regressions such as camelCase drift, hardcoded KEBOOLA, a missing constraint push and the AWS metastore URL.

## Run

```bash
uv run --with-requirements plugins/sl-toolkit/tests/requirements.txt pytest -q plugins/sl-toolkit/tests
```

## What's tested

| File | Covers |
|---|---|
| `test_smoke.py` | jsonschema round-trip for all 6 entity types (envelope + data shape), `sqlDialect` camelCase invariant, constraint severity suffix, FQN is a quoted three-part path, never bare `KEBOOLA` |
| `test_metastore.py` | `scripts/metastore.py`: connection URL → metastore URL on AWS, Azure and GCP hosts (and loud failure on anything else), env-only credentials (kbagent's config is never read), FQN from `backendPath` (Snowflake, linked bucket, BigQuery, unsafe input), validation rules, PATCH with rename cascade, delete dry-run, push of every entity type, `bundle` into a kbagent import file, powerbi-to-sl directories |
| `test_skill_consistency.py` | Greps `SKILL.md` and command markdowns to assert: no hardcoded `KEBOOLA` fqn, `sql_dialect` not `sqlDialect`, no `allowed-tools` in reference-skill frontmatter, no inline metastore HTTP code or macOS-only paths, commands call `kbagent --json semantic-layer` and `scripts/metastore.py`, no `KEBOOLA_<projectId>` FQN, no literal placeholder strings, VERSION rule instructs probing |

## Fixtures and schemas

- `fixtures/<entity>.json` — minimal valid POST envelope as Step 5 of `/sl-build` would send
- `schemas/envelope.json` — shared outer envelope (name/data/branch/schemaVersion/scope)
- `schemas/<entity>.json` — `data` field schema per entity type

Schemas are derived from the payload shapes documented in `SKILL.md`. They're a defensive checked-in copy; the source of truth is the live metastore API. If the metastore tightens or relaxes a constraint, update the schema here too.

## Adding a new entity type

1. Add `fixtures/<new-type>.json` with a minimal valid envelope.
2. Add `schemas/<new-type>.json` with its `data` field schema.
3. Add the type to `ENTITY_TYPES` in `test_smoke.py`.
4. Add a regex assertion in `test_skill_consistency.py` if the entity has invariants that should not drift.
