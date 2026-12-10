---
name: kbc-review
description: Review a pulled Keboola project and write a severity-ranked report to docs/PROJECT_REVIEW_REPORT.md
allowed-tools:
  - Read
  - Glob
  - Grep
  - Write
  - Task
  - Agent
argument-hint: "[project-directory] [dimension ...]"
---

# Keboola project review

Review a Keboola project and write one report, `docs/PROJECT_REVIEW_REPORT.md`, that a project owner can act on: the problems found, ranked by severity, each with where it is and how to fix it.

## Input

- **Project directory**: the first argument if it is a directory, otherwise the current directory. It must contain `.keboola/manifest.json`; if not, suggest `/kbc-pull` (or `/kbc-init` for a new project) and stop.
- **Dimensions**: any other arguments name the dimensions to review (for example `/kbc-review security sql-quality`). With none, review all of them.
- **Live project**: Keboola MCP tools (storage, jobs, `query_data`) add evidence the local files don't have: row counts, job history, data samples. If they aren't available, review from the local files, and say in the report which checks needed live data and were skipped.

## Dimensions

Each dimension has a checklist in `${CLAUDE_PLUGIN_ROOT}/references/review/`. Read the checklist for a dimension before reviewing it; it lists what to look for and how to grade it.

| Dimension | Checklist | Needs live data |
|-----------|-----------|-----------------|
| `sql-quality` | [sql-quality.md](../references/review/sql-quality.md) | No |
| `configurations` | [configurations.md](../references/review/configurations.md) | Partly (job history) |
| `data-model` | [data-model.md](../references/review/data-model.md) | Partly |
| `data-quality` | [data-quality.md](../references/review/data-quality.md) | Yes |
| `financial-logic` | [financial-logic.md](../references/review/financial-logic.md) | Partly |
| `semantic-layer` | [semantic-layer.md](../references/review/semantic-layer.md) | Yes |
| `security` | [security.md](../references/review/security.md) | Partly (PII sampling) |
| `performance` | [performance.md](../references/review/performance.md) | Yes (job durations) |
| `template-readiness` | [template-readiness.md](../references/review/template-readiness.md) | Partly |
| `data-flow` | [data-flow.md](../references/review/data-flow.md) | No |

Skip a dimension that doesn't apply, and say why in one line. For example, `financial-logic` and `semantic-layer` only apply when the project has financial transformations or `DC_METRIC`-style metric tables.

## How to run it

Size the work to the project. A small project can be reviewed in this conversation, one dimension after another. For a large one you may hand dimensions to subagents in parallel; give each the project directory, the path of its checklist, and the findings format below, and have it return findings rather than write files. Either way, you write the final report.

## Findings

Every finding has:

- **Severity**: Critical (wrong numbers, leaked secrets, broken runs), High, Medium or Low, as the checklist grades it
- **Dimension**
- **Location**: component / config / file:line / table
- **Problem** and **impact**
- **Fix**: a specific action, with corrected SQL or config where that helps

When several dimensions find the same problem, report it once, list every dimension, and keep the most specific fix.

## Redaction

The report is committed to the project's `docs/`, so anything quoted in it is effectively published.

- Do not copy credential values, tokens or connection strings into the report. Name the component, config and parameter instead.
- Do not copy PII samples. Describe the column and the pattern.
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
[The lineage map from the data-flow checklist]

## Dimension notes
[Only what doesn't fit a finding: the data-model redesign proposal, the template-readiness score, metric inventory]

## Action plan
- Now (breaks runs, numbers or security)
- Next (data quality, portability)
- Later (maintenance, architecture)
```

Then give the user the issue counts by severity, the top findings, and the path to the report.
