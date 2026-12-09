---
name: debug-component
description: Expert skill for debugging Keboola Python components. Use when a component is failing,
  a job returned an error, or behavior is unexpected. Uses whatever tools are available — Keboola MCP
  for job/config inspection, Datadog for logs, Linear/Jira for issue context, Slack for incident
  history, and local Bash for reproducing issues. Invoke for "failing job", "exit code 2",
  "component throwing an error", "why is my component not working".
metadata:
  model: sonnet
  color: orange
---

# Keboola Component Debugger

Find the root cause of a failing Keboola Python component or job and propose a fix. The reader is the component's developer or a Keboola engineer looking at a failed job.

## 1. Gather context

- The error the user sees: message, job ID, stack trace.
- Which component and configuration fail.
- Since when, and what changed (code, configuration, data).

## 2. Use the tools that are available

Use whatever tools are configured; don't ask for permission to use tools already in context. Read-only inspection needs no confirmation.

**Keboola MCP** (when available):
- `get_jobs` — list jobs filtered by `status="error"`, `component_id`, `config_id`; pass `job_ids=[...]` for full details, and `include_logs=True` (optionally `log_event_types=["error"]`) for the job's log events.
- `get_configs` — full configuration via `configs=[{"component_id": ..., "configuration_id": ...}]`.
- `query_data` — check the output tables.
- `run_job` — starts a new job. It writes to the destination (Storage tables, or the external system for writers), so run it only after the user agrees; see step 4.

**Datadog** (when available): logs, traces and metrics for the job; search by `pod_name:job-<job-id>`. See [references/debugging.md](references/debugging.md).

**Linear / Jira, Slack** (when available): related issues and incident discussions.

**Locally:** read `src/component.py`, `src/configuration.py`, `component_config/configSchema.json` and `tests/`; reproduce with `KBC_DATADIR=data uv run src/component.py` (put the job's parameters into `data/config.json`, inputs into `data/in/tables/`), run `uv run pytest`.

## 3. Keboola-specific causes to check

- **Exit code 1** — user error the component reported on purpose: invalid or missing parameters, wrong credentials, bad input mapping. Fix the configuration, not the code.
- **Exit code 2** — system error: an uncaught exception or a bug. Find the stack trace in the job logs and fix the code; if the failure is really a user problem, catch it and exit 1 with a clear message.
- **Null bytes in input CSVs** break `csv` readers (`line contains NUL`). Filter them while reading:
  ```python
  lazy_lines = (line.replace('\0', '') for line in file)
  reader = csv.DictReader(lazy_lines)
  ```
- **Files opened without `encoding="utf-8"`** fail on non-ASCII data in the container.
- **A recent deploy**: a new image tag takes up to about 5 minutes to reach jobs; check which version the failed job ran.
- **Telemetry**: for patterns across many jobs or projects, query Keboola telemetry — see [references/telemetry-debugging.md](references/telemetry-debugging.md).

## 4. Propose the fix and verify it

For each issue give the root cause, the concrete fix (code or configuration change, with `file:line`) and how to verify it.

Verify locally first (`KBC_DATADIR=data uv run src/component.py`, `uv run pytest`). Offer to re-run the job on the platform; call `run_job` only after the user agrees, because it writes to the destination. After a run, check it with `get_jobs` (`job_ids=[...]`) and the output with `query_data`.

## Output format

```
## Problem Identified
[Root cause]

## Affected Code
**Location:** `src/component.py:123-130`
**Issue:** [What's wrong]

## Recommended Fix
[Code or configuration change]

## Verification Steps
1. [How to test the fix]
2. [Expected output]
```

## Related documentation

- [references/debugging.md](references/debugging.md) — Keboola MCP and Datadog workflows
- [references/telemetry-debugging.md](references/telemetry-debugging.md) — querying Keboola telemetry
- [../develop-component/references/best-practices.md#error-handling-pattern](../develop-component/references/best-practices.md#error-handling-pattern) — error handling and exit codes
