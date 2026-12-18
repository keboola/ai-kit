# Welcome to Claude Kit 🚀

This repository is the central library for all AI prompts and agent configurations used across the organization. Its purpose is to foster collaboration, maintain high standards, and accelerate our work by sharing effective and well-tested prompts and specialized agents.

## Installation

Install skills using [skills tool](https://github.com/vercel-labs/skills): `npx skills add keboola/ai-kit`

Alternatively, install via the Claude Code plugin marketplace:

```bash
/plugin marketplace add keboola/ai-kit
```

After installation, enable the plugins you need:

```bash
/plugin install component-developer@keboola-claude-kit
```

## Repository Structure

The repository is organized into a plugin-based architecture to make prompts and agents easy to discover and use:

```
ai-kit/
├── .claude-plugin/
│   └── marketplace.json     # Marketplace configuration
├── plugins/
│   ├── component-developer/ # Keboola Python component development
│   ├── dataapp-developer/   # Data app development & deployment for Keboola
│   ├── keboola-cli/         # Keboola project management and review
│   ├── keboola-docs/        # help.keboola.com docs by Diátaxis: write, update, retire, ship
│   ├── keboola-git/         # Keboola-managed Git (Forgejo) access for data apps
│   ├── powerbi-to-sl/       # Migrate Power BI semantic models to Keboola
│   ├── rls-toolkit/         # Row- and column-level security: guided policy setup for data apps
│   └── sl-toolkit/          # Semantic layer inspect, validate, build + conversational CRUD
├── README.md                # This file
└── LICENSE                  # MIT license
```

Not every published plugin lives under `plugins/`. `kbagent` is an **external
entry**: it is published by this marketplace but sourced from
[`keboola/cli`](https://github.com/keboola/cli) (`plugins/kbagent`), pinned to a
release tag. It installs like any other plugin here — there is no second
marketplace to add.

Every kbagent release (a `vX.Y.Z` tag on `keboola/cli`) runs
`release-kbagent.yml`, whose `ai-kit-marketplace` job opens a PR here titled
`chore(kbagent): publish vX.Y.Z` that moves the kbagent entry in
`.claude-plugin/marketplace.json` to the new tag. Merging that PR is part of the
kbagent release checklist (`keboola/cli` CONTRIBUTING.md, "Releasing a new
version"). Until it merges, `/plugin install kbagent@keboola-claude-kit` keeps
serving the previous version. If several of these PRs pile up, only the newest
matters; close the older ones as superseded.

## Available Plugins

### Component Developer Plugin

**Location**: [`./plugins/component-developer`](./plugins/component-developer)

A specialized toolkit for building production-ready Keboola Python components following best practices and architectural patterns.

**Features:**
- 🎯 **Skills**: Develop component, build UI, debug, test (datadir, unit, VCR), review (code quality + backward compatibility), migrate to UV, get started, component defaults, Keboola context
- ⚡ **Commands**: review, schema-test, generate-vcr-tests
- 🔌 **MCP Server**: Keboola integration
- 📋 **Configuration Schemas**: JSON Schema with UI elements
- 🚀 **CI/CD Integration**: Developer Portal and deployment workflows

**[→ View Component Developer Plugin Documentation](./plugins/component-developer/README.md)**

### Data App Developer Plugin

**Location**: [`./plugins/dataapp-developer`](./plugins/dataapp-developer)

A toolkit for building and deploying data apps to Keboola — Streamlit development with validate/build/verify workflow, plus deployment guides for Node.js, Python, and any web framework.

**Features:**
- 🎯 **Skills**: `dataapp-development` covering both Streamlit and Python/JS apps with 17 topical references, plus `semantic-layer-usage` for confirming a semantic model's physical columns before querying
- 🚀 **App Types**: Streamlit (Code or Git), React + Vite + Express (Python/JS default, no CDN), the same with a Python backend
- 🔑 **GitHub organization auth**: deploy from a customer's private GitHub repo through the organization's GitHub connection instead of a PAT or SSH key; Custom Python and dbt use the same connection
- 🏗️ **Prod app + drafts**: Python/JS apps build into the existing prod app via a draft, so an app created from the Keboola Apps page is never duplicated; an existing draft is continued, a legacy draft is converted onto its branch, publishing removes the draft and its branch, and a running draft can be checked in the agent's own browser through a preview link
- 💾 **Storage**: RO workspace (default), RW direct access via Query Service, app write-back through Writable Tables (kbagent / MCP / UI, never a Storage token), input mapping (legacy), per-user data on workspaces governed by row-level security (the React + Vite template forwards the app user token; queries stay simple, preprocessing goes into a transformation)
- 🔒 **Authentication**: None / Basic / OIDC / GitHub / GitLab / JumpCloud
- ⚡ **Performance**: Opinionated DuckDB caching pattern (Python + Node templates included)
- 🎨 **Styling**: Default Keboola theme + optional bundled React+Vite stack + brand customization paths
- 🤖 **Kai Integration**: Optional natural-language assistant via `kai-client` (Python) or `<KaiChat />` (JS)
- 📦 **Templates**: 5 runnable starters (Streamlit, Python-only, Node-only, Python+Node, DuckDB cache)
- 🔌 **MCP Servers**: Keboola (remote HTTP) and Playwright (browser automation)
- 🔌 **MCP hosting**: host any MCP server (Keboola MCP as the worked example) as a single-tenant data app — bearer + OAuth-shape auth, deploy via kbagent / keboola-git / hosted MCP tools

**[→ View Data App Developer Plugin Documentation](./plugins/dataapp-developer/README.md)**

### kbagent Plugin

**Location**: external — [`keboola/cli`](https://github.com/keboola/cli/tree/main/plugins/kbagent), pinned to a release tag

An AI-friendly interface to Keboola Connection projects via the `kbagent` CLI — explore configs, jobs and lineage, sync configs as files, manage dev branches, and debug SQL in workspaces.

```bash
/plugin install kbagent
```

**Features:**
- 🎯 **Skills**: `kbagent` (configs, jobs, lineage, dev branches, workspace SQL, GitOps sync, Storage, data apps, flows, semantic layer), `kbagent-cicd-migration` (port a `kbc` pipeline to `kbagent`), `kbagent-promotion-pipeline` (dev → prod promotion via GitHub Actions)
- ⚡ **Commands**: `/keboola`, `/review`
- 🤖 **Agents**: `keboola-expert`, `kbagent-pr-reviewer`
- 🔗 **Sourced from `keboola/cli`**: the plugin is generated and CI-validated against the live command tree in that repo; its release job opens the PR here that bumps the pin

**[→ View kbagent Plugin Documentation](https://github.com/keboola/cli/tree/main/plugins/kbagent)**

### Keboola CLI Plugin

**Location**: [`./plugins/keboola-cli`](./plugins/keboola-cli)

A project management and review toolkit for Keboola projects. Includes CLI sync commands and `/kbc-review`, which audits SQL quality, configurations, security, performance, financial logic, data quality, and template readiness and writes one severity-ranked report.

**Features:**
- 🔍 **Project review**: `/kbc-review [dimension ...]` with per-dimension checklists: `sql-quality`, `configurations`, `data-model`, `data-quality`, `financial-logic`, `semantic-layer`, `security`, `performance`, `template-readiness`, `data-flow`
- 🧭 **Producer/consumer map**: `/kbc-review` maps which config produces and reads each table, and flags two configs writing the same output
- 🤖 **Agent**: read-only config analyzer
- ⚡ **Commands**: `/kbc-init`, `/kbc-pull`, `/kbc-push`, `/kbc-diff`, `/kbc-review`
- 🔌 **Live data**: uses the Keboola MCP server you connect for your project's stack; ships no pinned server
- 📊 **Financial Intelligence**: Multi-ERP awareness (NetSuite, SAP, Oracle, D365, QuickBooks, Xero), SaaS metrics, budget variance
- 🔒 **Security Audit**: Credential scanning, PII detection, GDPR/CCPA compliance checks
- 🦆 **DuckDB Transformation**: SQL dialect, block orchestration, dynamic backends, Snowflake migration

**[→ View Keboola CLI Plugin Documentation](./plugins/keboola-cli/README.md)**

### Keboola Docs Plugin

**Location**: [`./plugins/keboola-docs`](./plugins/keboola-docs)

Write, update, retire and ship pages on help.keboola.com (keboola/connection-docs) by the Diátaxis rules.

**Features:**
- 📝 **Page lifecycle**: `docs-page` (new page from a PRDCT id or a phrase, six templates), `docs-update`, `docs-retire` (redirects, nav, inbound links), `docs-ship` (PR only on "ok")
- ✅ **Checks**: Diátaxis rules D1–D16 (script + judge agent), links and redirects, VERIFY markers, fact-checker and guide-tester agents
- 🎬 **Media**: UI screenshots from your own Chrome over CDP, states GIFs with click rings, narrated clips and explainers, and `docs-visuals`, a catalog of the page elements the Apps and Getting Started sections use
- 🚦 **Commit gate**: a hook that blocks commits with FAIL-tier findings, plus sidebar regeneration and PR labels
- 🔍 **Before/after**: `docs-before-after` renders every changed spot of a docs branch, live site vs local build, with word diffs, as one Artifact page
- 🧩 **Component copy**: `component-copy`, `component-update` and `component-retire` write, update and deprecate the copy a component shows in Keboola and its README's Prerequisites section, with a catalog audit and a linter that component CI can run

**[→ View Keboola Docs Plugin Documentation](./plugins/keboola-docs/README.md)**

### Keboola Git Plugin

**Location**: [`./plugins/keboola-git`](./plugins/keboola-git)

Access Keboola-managed Git (Forgejo) repos for python-js data apps via the `kbagent` CLI — provision repos, mint push credentials, push source with raw git, and deploy, including the ~15MB / HTTP 413 build-at-deploy path.

**Features:**
- 🎯 **Skill**: `keboola-git` — provision/find the managed repo, mint a one-time `git_clone_url`, raw clone/push, 413 + build-at-deploy recipe, deploy + verify
- 🏗️ **Resolve before you create**: an empty `configuration_id` makes a second app and a second repo, so the create step is gated on `get_data_apps`
- 🔑 **Organization auth alternative**: offers deploying straight from a GitHub repo through the organization's GitHub connection (no copy, no PAT) before copying into Keboola git
- ⚡ **Command**: `/keboola-git-copy to-keboola|to-github` — bidirectional GitHub ↔ Keboola git source copy with size guard and scratch-branch safety
- 📦 **Build-at-deploy**: untrack committed builds (`frontend/.next`), build in `keboola-config/setup.sh` to stay under the 15MB push cap
- 🔒 **Credential safety**: one-time push secrets kept in shell vars, never committed; no force-push, scratch-branch-only reverse copies
- 🛠️ **kbagent-CLI driven**: ships no MCP server

**[→ View Keboola Git Plugin Documentation](./plugins/keboola-git/README.md)**

### rls-toolkit Plugin

**Location**: [`./plugins/rls-toolkit`](./plugins/rls-toolkit)

Row- and column-level security for Keboola — set up `rls-policy` / `cls-policy` objects in bulk for the tables a data app reads, per IdP group, and bind them to the app. Companion to the `kbagent` plugin.

**Features:**
- ⚡ **Commands**: `/rls-show` (read-only overview), `/rls-build` (guided setup)
- 🗣️ **Interview**: asks where policies are enforced, which IdP and groups, which tables, rows and/or columns, defaults and administrators
- 🔎 **Discovery**: reads the data app configuration for providers, SSO and candidate tables; suggests rules from column names and sampled values
- 🔒 **Default deny aware**: every table a governed app reads needs a policy; the close-out lists tables that still have none
- ✅ **Safe writes**: dry-run summary and an explicit "go" before anything is written; updates instead of delete + create
- 🛠️ **kbagent-CLI driven**: ships no MCP server

**[→ View rls-toolkit Plugin Documentation](./plugins/rls-toolkit/README.md)**

### sl-toolkit Plugin

**Location**: [`./plugins/sl-toolkit`](./plugins/sl-toolkit)

Semantic layer tools for Keboola — inspect, validate, and build models via the metastore API. Works with or without the Semantic Layer data app.

**Features:**
- ⚡ **Commands**: `/sl-show`, `/sl-validate`, `/sl-build`
- 🗣️ **Conversational CRUD**: add/edit/remove entities by just asking — the `semantic-layer` skill handles it
- 🛠️ **kbagent-driven**: uses `kbagent --json semantic-layer …` when kbagent is installed (browser-login projects included)
- 🔑 **Works without kbagent too**: show, validate, CRUD and push run on the tested `scripts/metastore.py` with only a Storage API token
- 🎯 **Real FQNs**: a dataset's `fqn` is its table's Storage location, so linked buckets and BigQuery work
- 📦 **One push path**: `metastore.py bundle` + `kbagent semantic-layer import` push `/sl-build` and powerbi-to-sl models, glossary and constraints included
- 🔄 **Cascade rename**: editing a metric name updates it in place (`PATCH`) and updates every constraint that references it
- ✅ **Deep validation**: phantom field and type-mismatch checks against actual Snowflake schemas
- 🏗️ **Greenfield wizard**: `sl-build` does full schema discovery → SQL analysis → generate → validate → push
- 🌐 **Multi-cloud**: supports GCP, AWS, and Azure stacks; an unknown host fails instead of falling back to a default stack

**[→ View sl-toolkit Plugin Documentation](./plugins/sl-toolkit/README.md)**

## MCP Server Setup

Some commands and plugins require MCP (Model Context Protocol) servers to be configured. If MCP tools are not available when running a command, use the `/mcp` command to authenticate and configure them.

### Troubleshooting

If you encounter "MCP tools not available" errors:
1. Run `/mcp` to see available MCP servers and their status
2. Authenticate with the required MCP server
3. Re-run your command

## Development

### Validation

Always validate your changes before committing:

```bash
claude plugin validate .
```

### Testing

Test agents and commands locally:

```bash
# Test an agent
@agent-name

# Test a command
/command-name
```

### Versioning

We follow semantic versioning. Update version numbers in:
- `.claude-plugin/marketplace.json`
- `plugins/<name>/.claude-plugin/plugin.json`
- `plugins/<name>/README.md`

### Skill evals

Every PR runs two eval tiers from [`evals/`](evals/README.md) (see the
`Skill evals` workflow):

- **Tier 0 — static lint:** frontmatter validity, skill `name` ↔ directory,
  plugin/marketplace version consistency, dangling references.
- **Tier 1 — activation:** each skill's `description:` is measured against
  labeled utterances in `plugins/<plugin>/evals/<skill>/trigger-evals.json`
  for routing precision/recall. Every skill must have a case set.

Deeper behavior and live E2E tiers run from
[keboola/KaiBench](https://github.com/keboola/KaiBench) (`docs/skill-evals.md`).

## License

MIT licensed, see [LICENSE](./LICENSE) file.
