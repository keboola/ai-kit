---
name: kbc-review
description: Review a pulled Keboola project and write a severity-ranked report to docs/PROJECT_REVIEW_REPORT.md
allowed-tools:
  - Read
  - Glob
  - Grep
  - Write
  - Agent
  - Bash(python3 *scripts/lineage.py*)
  # Read-only Keboola MCP tools. Names match only exactly, so each server name is listed:
  # `keboola` from `claude mcp add`, then the claude.ai Keboola connectors per stack.
  - mcp__keboola__get_project_info
  - mcp__keboola__get_configs
  - mcp__keboola__get_components
  - mcp__keboola__get_buckets
  - mcp__keboola__get_tables
  - mcp__keboola__get_flows
  - mcp__keboola__get_jobs
  - mcp__keboola__search
  - mcp__keboola__query_data
  - mcp__keboola__docs_query
  - mcp__keboola__search_semantic_context
  - mcp__keboola__get_semantic_context
  - mcp__keboola__validate_semantic_query
  - mcp__keboola__get_data_apps
  - mcp__claude_ai_Keboola_GCP_US__get_project_info
  - mcp__claude_ai_Keboola_GCP_US__get_configs
  - mcp__claude_ai_Keboola_GCP_US__get_components
  - mcp__claude_ai_Keboola_GCP_US__get_buckets
  - mcp__claude_ai_Keboola_GCP_US__get_tables
  - mcp__claude_ai_Keboola_GCP_US__get_flows
  - mcp__claude_ai_Keboola_GCP_US__get_jobs
  - mcp__claude_ai_Keboola_GCP_US__search
  - mcp__claude_ai_Keboola_GCP_US__query_data
  - mcp__claude_ai_Keboola_GCP_US__docs_query
  - mcp__claude_ai_Keboola_GCP_US__search_semantic_context
  - mcp__claude_ai_Keboola_GCP_US__get_semantic_context
  - mcp__claude_ai_Keboola_GCP_US__validate_semantic_query
  - mcp__claude_ai_Keboola_GCP_US__get_data_apps
  - mcp__claude_ai_Keboola_GCP_EU__get_project_info
  - mcp__claude_ai_Keboola_GCP_EU__get_configs
  - mcp__claude_ai_Keboola_GCP_EU__get_components
  - mcp__claude_ai_Keboola_GCP_EU__get_buckets
  - mcp__claude_ai_Keboola_GCP_EU__get_tables
  - mcp__claude_ai_Keboola_GCP_EU__get_flows
  - mcp__claude_ai_Keboola_GCP_EU__get_jobs
  - mcp__claude_ai_Keboola_GCP_EU__search
  - mcp__claude_ai_Keboola_GCP_EU__query_data
  - mcp__claude_ai_Keboola_GCP_EU__docs_query
  - mcp__claude_ai_Keboola_GCP_EU__search_semantic_context
  - mcp__claude_ai_Keboola_GCP_EU__get_semantic_context
  - mcp__claude_ai_Keboola_GCP_EU__validate_semantic_query
  - mcp__claude_ai_Keboola_GCP_EU__get_data_apps
  - mcp__claude_ai_Keboola_AWS_EU__get_project_info
  - mcp__claude_ai_Keboola_AWS_EU__get_configs
  - mcp__claude_ai_Keboola_AWS_EU__get_components
  - mcp__claude_ai_Keboola_AWS_EU__get_buckets
  - mcp__claude_ai_Keboola_AWS_EU__get_tables
  - mcp__claude_ai_Keboola_AWS_EU__get_flows
  - mcp__claude_ai_Keboola_AWS_EU__get_jobs
  - mcp__claude_ai_Keboola_AWS_EU__search
  - mcp__claude_ai_Keboola_AWS_EU__query_data
  - mcp__claude_ai_Keboola_AWS_EU__docs_query
  - mcp__claude_ai_Keboola_AWS_EU__search_semantic_context
  - mcp__claude_ai_Keboola_AWS_EU__get_semantic_context
  - mcp__claude_ai_Keboola_AWS_EU__validate_semantic_query
  - mcp__claude_ai_Keboola_AWS_EU__get_data_apps
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_project_info
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_configs
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_components
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_buckets
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_tables
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_flows
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_jobs
  - mcp__claude_ai_Keboola_MCP_AWS_US__search
  - mcp__claude_ai_Keboola_MCP_AWS_US__query_data
  - mcp__claude_ai_Keboola_MCP_AWS_US__docs_query
  - mcp__claude_ai_Keboola_MCP_AWS_US__search_semantic_context
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_semantic_context
  - mcp__claude_ai_Keboola_MCP_AWS_US__validate_semantic_query
  - mcp__claude_ai_Keboola_MCP_AWS_US__get_data_apps
  - mcp__claude_ai_Keboola_Azure_Europe__get_project_info
  - mcp__claude_ai_Keboola_Azure_Europe__get_configs
  - mcp__claude_ai_Keboola_Azure_Europe__get_components
  - mcp__claude_ai_Keboola_Azure_Europe__get_buckets
  - mcp__claude_ai_Keboola_Azure_Europe__get_tables
  - mcp__claude_ai_Keboola_Azure_Europe__get_flows
  - mcp__claude_ai_Keboola_Azure_Europe__get_jobs
  - mcp__claude_ai_Keboola_Azure_Europe__search
  - mcp__claude_ai_Keboola_Azure_Europe__query_data
  - mcp__claude_ai_Keboola_Azure_Europe__docs_query
  - mcp__claude_ai_Keboola_Azure_Europe__search_semantic_context
  - mcp__claude_ai_Keboola_Azure_Europe__get_semantic_context
  - mcp__claude_ai_Keboola_Azure_Europe__validate_semantic_query
  - mcp__claude_ai_Keboola_Azure_Europe__get_data_apps
argument-hint: "[project-directory] [dimension ...]"
---

# Keboola project review

Review a Keboola project and write one report, `docs/PROJECT_REVIEW_REPORT.md`, that a project owner can act on: the problems found, ranked by severity, each with where it is and how to fix it.

## Input

- **Project directory**: the first argument if it is a directory, otherwise the current directory. It must contain `.keboola/manifest.json`; if not, suggest `/kbc-pull` (or `/kbc-init` for a new project) and stop.
- **Dimensions**: any other arguments name the dimensions to review (for example `/kbc-review security sql-quality`). With none, review every dimension that applies to the project.
- **Live data**: Keboola MCP tools for this project's stack (storage, jobs, `query_data`) add evidence the local files don't have: row counts, job history, data samples. The plugin ships no MCP server; use the Keboola server connected in this session. If several are connected, call `get_project_info` on each and use the one whose project id and stack match `.keboola/manifest.json` (`project.id`, `project.apiHost`). If none matches, review from the local files and say in the report which checks were skipped.

## Dimensions

Each dimension has a checklist in `${CLAUDE_PLUGIN_ROOT}/references/review/`. Its first lines say when it applies, what it covers and which evidence it needs.

| Dimension | Checklist | Live data |
|-----------|-----------|-----------|
| `sql-quality` | [sql-quality.md](../references/review/sql-quality.md) | No |
| `configurations` | [configurations.md](../references/review/configurations.md) | Optional |
| `data-model` | [data-model.md](../references/review/data-model.md) | Optional |
| `data-quality` | [data-quality.md](../references/review/data-quality.md) | Required |
| `financial-logic` | [financial-logic.md](../references/review/financial-logic.md) | Optional |
| `semantic-layer` | [semantic-layer.md](../references/review/semantic-layer.md) | Optional (Keboola semantic layer and metric tables need it) |
| `security` | [security.md](../references/review/security.md) | Optional |
| `performance` | [performance.md](../references/review/performance.md) | Optional (job history needs it) |
| `template-readiness` | [template-readiness.md](../references/review/template-readiness.md) | Optional |
| `data-flow` | [data-flow.md](../references/review/data-flow.md) | Optional |

Severity labels inside a checklist are hints; the scale under Findings decides. Each check belongs to one dimension, so it is reported once:

- `sql-quality`: SQL patterns, including hardcoded values and ids, NULL handling and casts (hardcoded ids in `config.json` belong to `configurations`)
- `configurations`: mappings, primary keys, config hygiene (orphaned, duplicate or disabled configs)
- `performance`: incremental loading, flow parallelism and continue-on-failure, job history
- `data-flow`: flow order, orphaned tables
- `data-model`: naming, type design
- `data-quality`: the stored data, including freshness
- `security`: credentials, PII
- `semantic-layer`: metric definitions and whether the code matches them
- `financial-logic`: accounting correctness (statements, signs, periods, consolidation)
- `template-readiness`: the readiness score and the variable inventory

Backend-specific syntax and tuning (Snowflake, BigQuery, DuckDB) is in [backends.md](../references/review/backends.md); checklists point to it rather than assume a backend.

## How to run it

1. **Inventory once.** Read `.keboola/manifest.json`, the component configs and the list of transformation SQL files, and note each transformation's backend from its component id. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lineage.py" <project-directory>` as a command of its own (not piped or chained, so it matches the allowed command): it reads every config and prints which configs produce and read each table, tables or buckets written by more than one config, tables read but never produced, and writer rows without a primary key or with column types to check. Cross-config checks start from this map instead of reading configs one at a time. If live tools are available, fetch project info, configs, flows, recent jobs, and buckets and tables (row counts, last import) once. Compare the project id and stack from project info with `.keboola/manifest.json`; if they differ, the live tools point at another project, so treat live data as not available. Every dimension works from this inventory and fetches only what is specific to it.
2. **Pick the dimensions.** Read only the first lines of each checklist and keep the dimensions whose "Applies when" holds. Without live data, drop the ones that require it. List the dropped ones with a one-line reason.
3. **Review.** Read the full checklist of each kept dimension and collect findings. A small project can be reviewed in this conversation. For a large one you may use subagents; split them by input (one over the SQL and configs, one over live data) rather than one per dimension, so the same files aren't read many times. Give each the inventory, the checklist paths, the ownership list above, the `backends.md` columns of the backends the project uses and the findings format below, and have it return findings rather than write files.
4. **Write the report** yourself.

## Findings

Every finding has:

- **Severity**, one scale for all dimensions:
  - **Critical**: wrong numbers in outputs, leaked secrets or exposed PII, runs that fail or produce duplicates
  - **High**: likely to break or mislead soon (missing keys on incremental loads, unsafe casts on source data, wrong flow order)
  - **Medium**: maintenance and portability problems (hardcoded values, missing descriptions)
  - **Low**: style and naming
- **Dimension**
- **Location**: component / config / file:line / table
- **Problem** and **impact**
- **Fix**: a specific action, with corrected SQL or config where that helps

When several dimensions find the same problem, report it once, list every dimension, and keep the most specific fix.

## Redaction

The report is committed to the project's `docs/`, so anything quoted in it is effectively published.

- Do not copy credential values, tokens or connection strings into the report. Name the component, config and parameter instead.
- Do not copy PII samples. Describe the column and the pattern (for example "plain-text email addresses in `customers.email`").
- Put a confirmed credential leak at the top of the report: it needs rotating, not only removing.

## Report

Write `docs/PROJECT_REVIEW_REPORT.md`:

```markdown
# Project Review Report

**Generated**: YYYY-MM-DD
**Project**: [name / id]
**Dimensions reviewed**: [list]; **skipped**: [list with one-line reason]
**Live data**: used / not available

## Summary
- Issues: N (X critical, Y high, Z medium, W low)
- The three findings to fix first
- Overall health in two or three sentences

## Findings
### Critical
#### [Title]
- **Dimension**: ...
- **Location**: ...
- **Problem**: ...
- **Impact**: ...
- **Fix**: ...
### High
### Medium
### Low

## Data flow
[The lineage map from the data-flow checklist; omit this section when data-flow wasn't reviewed]

## Dimension notes
[Only what doesn't fit a finding: the data-model redesign proposal, the template-readiness score, metric inventory]

## Action plan
- Now (breaks runs, numbers or security)
- Next (data quality, portability)
- Later (maintenance, architecture)
```

Then give the user the issue counts by severity, the top findings, and the path to the report.
