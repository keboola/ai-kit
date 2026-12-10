# Keboola CLI Plugin

Claude Code plugin for managing and reviewing Keboola projects.

## Prerequisites

- [Keboola CLI](https://developers.keboola.com/cli/) installed and in PATH (for the sync commands)
- Keboola Storage API token (Master token) for project access
- Keboola MCP server (optional for `/kbc-review`): adds live evidence such as row counts, job history and data samples. Without it, the review runs on the local files and says which checks it skipped. See [Connecting the Keboola MCP server](#connecting-the-keboola-mcp-server).

## Connecting the Keboola MCP server

The plugin ships no MCP server, because each Keboola stack has its own and the plugin can't know which one your project is on. Connect the server for your project's stack yourself:

1. Find the stack in `.keboola/manifest.json`: `project.apiHost`, for example `connection.us-east4.gcp.keboola.com`.
2. Its MCP server is the same host with `mcp` in place of `connection`, plus `/mcp`: `https://mcp.us-east4.gcp.keboola.com/mcp`. The exact URL is also in the project under **Users & Settings → MCP Server**.
3. Add it to Claude Code under the name `keboola`, then run `/mcp` to sign in and pick the project:

   ```bash
   claude mcp add --transport http keboola https://mcp.us-east4.gcp.keboola.com/mcp
   ```

   A Keboola connector you already added in claude.ai works too.

`/kbc-review` checks that the project id and stack from the live tools match `.keboola/manifest.json` and ignores live data when they don't.

It pre-approves its read-only tools (`get_project_info`, `get_configs`, `get_components`, `get_buckets`, `get_tables`, `get_flows`, `get_jobs`, `search`, `query_data`, `docs_query`) for a server named `keboola`, and for Keboola's internal claude.ai connectors (`Keboola GCP US`, `Keboola GCP EU`, `Keboola (AWS EU)`, `Keboola MCP AWS US`, `Keboola Azure (Europe)`). Tool permissions match names exactly, so under any other server name, including a claude.ai connector you named yourself, Claude Code asks before each call; to stop that, add the server as `keboola` or allow the tools in your settings, for example `"mcp__<server>__get_tables"`.

**Upgrading from 1.2.x:** earlier versions bundled a server pinned to the GCP us-east4 stack. 1.3.0 no longer does, so connect your stack as above or `/kbc-review` runs without live data.

## Installation

```bash
/plugin marketplace add keboola/ai-kit
/plugin install keboola-cli@keboola-claude-kit
```

## Commands (slash commands)

| Command | Description |
|---------|-------------|
| `/kbc-init` | Initialize a new Keboola project locally |
| `/kbc-pull` | Pull configurations from remote project |
| `/kbc-push` | Push local changes to remote project |
| `/kbc-diff` | Show differences between local and remote |
| `/kbc-review` | Review a pulled project and write a severity-ranked report |

### /kbc-review

```
/kbc-review [project-directory] [dimension ...]
```

Reviews a pulled project and writes one report, `docs/PROJECT_REVIEW_REPORT.md`, with every finding ranked by severity (Critical, High, Medium, Low), its location and a fix. Pass dimension names to review only those, for example `/kbc-review security sql-quality`.

Dimensions, each with a checklist in [`references/review/`](references/review/):

| Dimension | Covers |
|-----------|--------|
| `sql-quality` | Anti-patterns, NULL handling, unsafe casts, hardcoded values |
| `configurations` | Extractors, writers, mappings, flows, descriptions |
| `data-model` | Bucket and table structure, naming, layering, dimensional model |
| `data-quality` | NULLs, duplicates, freshness, referential integrity (live data) |
| `financial-logic` | P&L, Balance Sheet, KPIs, COA mapping, multi-ERP sources, SaaS metrics |
| `semantic-layer` | Metric definitions vs. the SQL that computes them |
| `security` | Credentials, PII, access, data exposure, compliance |
| `performance` | Job durations, SQL efficiency, incremental loading, flow parallelism |
| `template-readiness` | What is client-specific, what to parameterize, generation blockers |
| `data-flow` | End-to-end lineage and dependency breaks |

Before reviewing, it runs `scripts/lineage.py` (Python 3, standard library only) over the pulled configs. The script maps which config produces and reads each table, so cross-config problems are found without reading every config: two configs writing the same table or bucket, tables read but never produced, and writer rows without a primary key or with column types to check.

The command sizes the work to the project: it reviews a small project in one conversation and may hand dimensions to parallel subagents on a large one. Credential values and PII samples are never copied into the report, because it is committed to `docs/`.

Financial checks understand NetSuite, SAP S/4HANA / BW, Oracle Fusion / EBS, Microsoft Dynamics 365, and QuickBooks / Xero source structures, and cover core P&L and Balance Sheet, SaaS, cash-flow and budget-variance metrics.

## Agents

| Agent | Purpose |
|-------|---------|
| `keboola-config-analyzer` | Read-only explanation of a project's configurations and data flow |

## Skills

- **keboola-config**: Knowledge about Keboola project structure and configuration formats
- **duckdb-transformation**: Writing, optimizing, and migrating DuckDB transformations: SQL dialect, block orchestration, dynamic backends, Parquet, case sensitivity, Snowflake migration, and type casting patterns

## Usage

1. Navigate to a directory with a Keboola project (or use `/kbc-init`)
2. Use `/kbc-pull` to sync from remote
3. Use `/kbc-review` to review the project
4. Read `docs/PROJECT_REVIEW_REPORT.md`
5. Use `/kbc-push` to push any fixes back

## Settings

Create `~/.claude/keboola-cli.local.md` for default settings:

```yaml
---
default_host: connection.keboola.com
---
```
