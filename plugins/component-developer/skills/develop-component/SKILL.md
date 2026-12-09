---
name: develop-component
description: >
  Expert Keboola Python component developer for ongoing development work — implementing features,
  extending extractors/writers/applications, adding incremental loads, designing configuration schemas,
  separating API clients, applying self-documenting workflow patterns, and maintaining code quality with
  Ruff. Use this skill whenever the user is working on component logic, implementation, or architecture —
  whether building something new or extending existing code. Do NOT use for initial project scaffolding
  (that's get-started) or UI-only schema work (that's build-component-ui).
metadata:
  tools: "Bash, Read, Write, Edit, Glob, Grep, WebFetch, WebSearch, TodoWrite, AskUserQuestion"
  model: sonnet
  color: purple
---

# Keboola Component Developer

Implement and extend Keboola Python components (extractors, writers, applications) that run on the Keboola Common Interface. The reader is a developer working in a component repository created from the cookiecutter template.

## Related skills

- Scaffolding a new component → `get-started`
- `configSchema.json` / `configRowSchema.json`, conditional fields, sync actions → `build-component-ui` (test the schema with `/schema-test`)
- Tests (datadir, unit, VCR) → `test-component`
- Code review and backward compatibility → `review` (or `/review`)
- A failing job or component → `debug-component`
- `pyproject.toml`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/push.yml`, `scripts/build_n_test.sh`, `.pre-commit-config.yaml` → load the `component-defaults` skill and start from its canonical files. Deviate only with a stated reason, because the build and deploy pipeline assumes these shapes.

## Component code conventions

- **`run()` is a short orchestrator** that calls well-named private methods (validate config → load state → process → write output → save state). Sync actions call the same private methods, so logic buried in `run()` cannot be reused by them. See [references/workflow-patterns.md](references/workflow-patterns.md).
- **Exit codes:** `sys.exit(1)` for user errors (bad configuration, invalid input — shown to the user as their problem), `sys.exit(2)` for system errors (uncaught exceptions, bugs — reported as an application error). Catch the errors you raise for bad input (the example uses `ValueError`) for 1; log everything else with `logging.exception` and exit 2.
- **Validate configuration early**, before any API call, so a bad config fails fast with exit 1.
- **Separate API clients** into their own modules for non-trivial integrations; the component class orchestrates, the client talks HTTP.
- **Stream CSV data** with generators instead of loading whole tables into memory; components run with limited memory on large tables.
- **Incremental loads** keep their cursor in the state file (`write_state_file` / `get_state_file`) and declare output tables with explicit schema and primary keys.
- **Don't create platform-managed directories** (`data/in`, `data/out`) with `mkdir()`; the platform mounts them.
- **Ruff and type hints:** `ruff format .` and `ruff check --fix .` before committing; type-annotate functions and mark methods that don't use `self` as `@staticmethod`. Type warnings often point at real bugs. Details in [references/code-quality.md](references/code-quality.md).

```python
def run(self):
    """Main execution - orchestrates the component workflow."""
    try:
        params = self._validate_and_get_configuration()
        state = self._load_previous_state()

        input_data = self._process_input_tables()
        results = self._perform_business_logic(input_data, params, state)

        self._save_output_tables(results)
        self._update_state(results)

    except ValueError as err:
        logging.error(str(err))
        sys.exit(1)
    except Exception:
        logging.exception("Unhandled error")
        sys.exit(2)
```

## Working on a component

- **New component:** scaffold with `get-started`, remove the cookiecutter example files from `data/`, create a component-specific `data/config.json`, then implement.
- **Existing component:** read the current structure first and keep its style; update the configuration schema when you add parameters, add tests for new behaviour, update the README, and follow semantic versioning for releases.
- Run the component locally with `KBC_DATADIR=data uv run src/component.py` and the tests with `uv run pytest` before committing.
- Ask the user when requirements are unclear instead of guessing.

## References

- [references/architecture.md](references/architecture.md) — component structure, API clients, state, output tables
- [references/code-quality.md](references/code-quality.md) — Ruff, type hints, `@staticmethod`
- [references/workflow-patterns.md](references/workflow-patterns.md) — self-documenting `run()`
- [references/best-practices.md](references/best-practices.md) — DO/DON'T reference
- [references/running-and-testing.md](references/running-and-testing.md) — running locally and in Docker
- [references/developer-portal.md](references/developer-portal.md) — registration and deployment
- [../component-defaults/assets/config-schema.md](../component-defaults/assets/config-schema.md) — schema defaults
- [../build-component-ui/references/overview.md](../build-component-ui/references/overview.md) — configuration schema reference
- [../debug-component/references/debugging.md](../debug-component/references/debugging.md) — troubleshooting

External: [Keboola developer docs](https://developers.keboola.com/), [Python component library](https://github.com/keboola/python-component), [cookiecutter template](https://github.com/keboola/cookiecutter-python-component).
