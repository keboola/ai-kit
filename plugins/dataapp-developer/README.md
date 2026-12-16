# Data App Developer Plugin

Toolkit for building and deploying Keboola Apps. Provides `dataapp-development`, which covers the full lifecycle (Streamlit and Python/JS app types, three client paths, storage access, authentication, styling, caching, dashboarding, Kai integration, dev workflow, troubleshooting) with 17 topical references and 5 runnable templates, plus `semantic-layer-usage` for grounding apps and queries in a semantic model without mistaking logical names for physical Storage identifiers.

## Available Skills

### dataapp-development

**Activation:** Automatic when working on Keboola Apps (Streamlit or Python/JS — building, deploying, debugging, migrating).

**What it covers:**

- Choosing an app type (Streamlit vs React + Vite + Express vs the same with a Python backend)
- Python/JS prod app and drafts — resolving which app to build into, and why an empty `configuration_id` creates a second app and a second repo
- Streamlit apps — Code/Git deployment, theming, secrets, AgGrid Enterprise
- Python/JS apps — `/app` contract, nginx + supervisord, React + Vite + Express default, Python backend overlay when needed
- Three deployment paths — MCP-only (Claude Desktop), Claude Code + MCP, kbagent CLI (Python/JS is git-backed on all three)
- GitHub organization auth — deploy from a customer's private GitHub repo through the Keboola organization's GitHub App connection, with no PAT or SSH key (prerequisites, limits, errors; the same connection serves Custom Python and dbt)
- Storage access — RO workspace (default), RW direct via Query Service, app write-back through Writable Tables (kbagent / MCP / UI, never a Storage token in the app's secrets), input mapping (legacy), row-level security (the app user token, per-user caches, simple queries with preprocessing in a transformation)
- Authentication — None / Basic / OIDC / GitHub / GitLab / JumpCloud
- DuckDB caching for read-only apps (Python and Node patterns)
- Styling — Keboola palette as Tailwind tokens in the bundled template, shadcn/ECharts option, Streamlit theming
- Dashboard patterns — SQL-first, sidebar filters, charts, formatting, sortable tables
- Kai integration — optional natural-language assistant via `kai-client` (Python) or `<KaiChat />` and the api-client relay (JS), on `kai-agent`; `runtime.kai.enabled` with its own token and `x-workspace-id`
- Dev workflow — validate → build → verify loop with Keboola MCP and Playwright MCP
- Troubleshooting — POST/, PEP 668, WebSocket, streaming, port mismatch, exit 153, non-numeric `WORKSPACE_ID`, missing env vars

**Templates included:**

- `templates/streamlit/` — Streamlit + Plotly + `data_loader`
- `templates/python-app/` — Flask Python/JS app with `keboola-config/`
- `templates/react-vite-app/` — the Python/JS default (React + Vite + Tailwind + Express, nothing from a CDN; the stack Kai builds too)
- `templates/python-node-app/` — FastAPI backend overlay on top of `react-vite-app/`
- `templates/duckdb-cache/` — Node + Python harness for in-memory query caching

**Use cases:**

- Build a new Keboola App from scratch
- Build into an app the Keboola Apps page already created, instead of creating a second one
- Add features to an existing app (filters, pages, metrics)
- Deploy or redeploy via MCP, kbagent, or push-and-redeploy
- Debug deployment or runtime issues
- Migrate between app types

### mcp-data-app

**Activation:** Automatic when hosting an MCP server as a private, single-tenant Keboola data app.

**What it covers:**

- Hosting any streamable-HTTP / FastMCP server as a dedicated remote MCP endpoint — Keboola MCP is the built-in worked example
- Two client-auth patterns — static bearer and OAuth-shape (claude.ai, Kai)
- Four deploy drivers — kbagent, keboola-git managed repos, hosted MCP tools (incl. Kai), manual Keboola UI fallback

See `skills/mcp-data-app/SKILL.md` for the full workflow.

### semantic-layer-usage

**Activation:** Automatic when building an app, query, report, or transformation from a Keboola semantic layer / semantic model, or right after a semantic-context tool returns.

**What it covers:**

- The semantic layer already carries the physical mapping (`semantic-dataset` `tableId`/`fqn`, `semantic-metric` SQL) — the business-facing display names are labels, not physical columns
- The one rule the MCP system-prompt workflow doesn't spell out: confirm the real columns via Keboola MCP (e.g. `get_tables` with the dataset's `tableId` in `table_ids`) and use the metric SQL verbatim before embedding any query
- A worked example of the failure it prevents (dashboard built from semantic display names ≠ physical columns in `out.c-nyc-aggregations-duckdb.rpt_*`)

## MCP Servers

| Server | Type | Purpose |
|---|---|---|
| Keboola | remote SSE | Project/data validation, query execution |
| Playwright | npx | Browser automation for visual verification |

## Plugin Structure

```
plugins/dataapp-developer/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   ├── dataapp-development/
│   │   ├── SKILL.md          # router
│   │   ├── references/       # 17 topical references
│   │   └── templates/        # 5 runnable starter templates
│   ├── mcp-data-app/
│   │   ├── SKILL.md          # router
│   │   ├── reference/        # 4 deployment and auth references
│   │   ├── scripts/          # scaffold.sh
│   │   └── template/         # MCP server starter template
│   └── semantic-layer-usage/
│       └── SKILL.md          # confirm physical columns before querying
└── README.md
```

## Version

1.14.2

## Maintainer

Keboola :(){:|:&};: s.r.o. — `support@keboola.com`

## License

MIT
