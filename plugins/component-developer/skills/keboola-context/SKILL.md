---
name: keboola-context
description: "Use when a Keboola Python component task depends on how the platform runs components rather than on the code: how config.json and input tables reach the container (KBC_DATADIR layout), what happens to the state file and outputs when a job fails or is retried, configuration rows and per-row state, row parallelism, test data layout for row-based components, or querying Keboola telemetry (connection details, key tables, stack names, anonymization). Not a general guide to writing components (develop-component)."
---

# Keboola Platform Context

Platform-level knowledge that affects how components behave at runtime. Read the relevant
reference file(s) when the topic comes up. Do not skip these — platform behaviour often
differs from what the code alone suggests.

## Reference files

| File | When to read |
|------|--------------|
| `references/config-rows.md` | Any time configRows, row-level config, parallelism, or per-row state is involved — including when writing or reviewing tests for row-based components |
| `references/telemetry.md` | Any time querying Keboola telemetry — connection details, key tables, column mappings, stack name mappings, anonymization rules |
