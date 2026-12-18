# Storage Access

**Use this when:** the app reads from or writes to Keboola Storage tables.

## Contents
- Enabling Storage access on a deployed app (the `storage_access` argument)
- Getting the env vars for local development (`KBC_URL`, `KBC_TOKEN`, `WORKSPACE_ID`, `BRANCH_ID`)
- Preferred default for read-only apps: DuckDB-cached RO
- Direct RO workspace queries (Query Service SDK; BigQuery dialect + alternative Storage API endpoint)
- Read-write direct access (Writable Tables via kbagent / MCP / UI, never a Storage token; Storage Access wrapper + SQL injection validation)
- Query Service return shape — cells come back as strings (both backends)
- Input mapping — discouraged for new apps
- The app user token — always with the Storage token, a credential provider, a rotating Storage token
- Row-level security — simple queries only, preprocessing in a transformation, the refusal, per-user caches, background jobs

## Enabling Storage access on a deployed app

A deployed data app can reach Storage only if the platform gives it a workspace, which the app
sees as the `WORKSPACE_ID` env var. Without one it fails at runtime with
`missing required env vars: WORKSPACE_ID`.

**For python-js apps, turn it on through MCP — do not send the user to the UI.**

```
modify_python_js_data_app(
    configuration_id="<cfg id>",
    storage_access=True,
    change_description="Enable read-only Storage access",
)
```

Then call `deploy_data_app` to apply it to the running app.

- Works on **create** and **update**. On create it defaults to on; pass `False` for an app that
  must not read Storage.
- On update it is the **only** argument that moves Storage access, and **omitting it changes
  nothing** — a rename can never grant or revoke access. Turning it on for an existing app
  therefore needs an explicit `storage_access=True`.
- Read `data_app.storage_access_enabled` from the response to confirm the result rather than
  assuming it.
- Do **not** reach for `update_config` with a `runtime.workspace` payload. It is rejected for
  `keboola.data-apps` by design, and the rejection is not a sign that the UI is the only way.
- Streamlit apps get their workspace wiring automatically; `modify_streamlit_data_app` has no
  such argument.
- Needs MCP server **1.87.3+**. If `storage_access` is absent from the tool schema you are on an
  older server, and the UI toggle (app configuration → Advanced Settings → Storage Access) is
  then the only route.

**Tell the user what this grants.** The workspace is scoped to the **whole project**, not to the
tables the app happens to query: the app can read every table in the project's Storage. That is
normally what is wanted, and it is why the RO workspace is the default pattern — but the user
should hear it from you before you switch it on, not discover it later. Two cases deserve more
than a passing mention:

- **The app is `no-auth`.** Anyone with the URL can reach whatever the app exposes, backed by
  project-wide read. Pair `storage_access` with `no-auth` only when the user has said they want a
  public app and understands that.
- **The project holds data the app's audience should not see.** Storage access is all-or-nothing
  here. If the app must be limited to particular tables, that is input mapping or a
  purpose-scoped workspace, not `storage_access` — see §Input mapping and §WORKSPACE_ID.

**Set it on the prod app, before the draft.** A draft copies the prod config when it is created,
and a git merge moves source code, not config. See
[python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) §2.

Underneath, this sets `runtime.workspace.enabled` in the app's configuration. That per-app switch
is the only thing that decides Storage access; no project feature is involved.

## Getting the env vars for local development

Production: Keboola auto-injects these as env vars from `dataApp.secrets` when the app deploys. Local dev: the **user** sets them yourself, once per machine, from values in the Keboola project UI.

The Python/JS templates load local env vars from `.env` or `.env.local` (both supported; `.env.local` overrides `.env` if both exist). Pick whichever fits your project. Both filenames must be gitignored. The Streamlit template uses `.streamlit/secrets.toml` instead, matching the Streamlit convention.

**Agent: pre-fill what you can, ask for what's missing, then offer to run.** When the local file is missing or incomplete, **do NOT grep the filesystem, scan shell history, or probe unrelated environment variables hoping to find something that looks like a token.** That's a security smell. Do this proactively instead:

1. **Pre-create `.env.local`** (or `.streamlit/secrets.toml` for Streamlit) with every required key. Resolve the values you can yourself: `mcp__keboola__get_project_info` returns `branch_id`, `workspace_id`, and the project URL (which gives you `KBC_URL`; `QUERY_SERVICE_URL` is listed in the Storage API index (`GET {KBC_URL}/v2/storage/?exclude=components` → the `services` entry with `id: "query"`)). Use those to populate the file. Only the user's Storage API token (`KBC_TOKEN`) is genuinely user-input.
2. **Check whether `KBC_TOKEN` is already set** in the shell environment, in `.env.local`, or in `.streamlit/secrets.toml`. Looking up a specific named variable is fine; scanning every env var is not. If it's already there, skip the next step.
3. **If `KBC_TOKEN` is missing**, tell the user exactly which value you still need and point them at §`KBC_TOKEN` for where to fetch it in the Keboola UI. Wait for confirmation that they've filled it in.
4. **Once `.env.local` is complete, offer to start the app** with the right command for the framework so the user can preview it (`uv run streamlit run streamlit_app.py`, `npm run dev`, `node --watch server.js`, `uv run uvicorn ...`). Don't auto-start without asking — the user might want to inspect first.

This is non-negotiable for local-dev credentials regardless of which path the user chose (MCP, kbagent, or git). The goal is: user provides the one secret value, the agent does everything else.

### KBC_URL

The base URL of the Keboola project's stack — not the project-specific URL.

- Open the project in your browser.
- The URL bar shows `https://connection.<stack>.keboola.com/admin/projects/<id>/...`.
- `KBC_URL` is the prefix WITHOUT `/admin/...`: `https://connection.<stack>.keboola.com`.

Stack examples (replace `<stack>` with your actual stack):
- `us-east4.gcp.keboola.com`
- `north-europe.azure.keboola.com`
- `europe-west3.gcp.keboola.com`
- `eu-central-1.keboola.com` (legacy AWS EU)

### KBC_TOKEN

Storage API token. **In production, the platform injects this automatically** — `KBC_TOKEN` is a reserved env var name and you **must NOT add `#KBC_TOKEN`** to `dataApp.secrets` (it would collide with the platform value).

For **local development** the token has to be project-wide. Narrow-scoped (single-bucket / single-table) Storage API tokens **do not work with the Query Service** — calls fail with auth errors. The Query Service evaluates access at the workspace level, and only project-wide tokens carry the required grants.

Two ways to obtain a usable token:

1. **Master token of your user account.** Refresh it via the Keboola UI (Settings → API Tokens → your own token → Refresh) or grab the current value via the **Keboola Dev Tools** Chrome extension. This token is full-power and tied to your identity; treat it like a password.
2. **Dedicated project-wide Storage API token.** Settings → API Tokens → New Token → check **Full Access** to all buckets and components. Give it a descriptive name (e.g. `my-app-local-dev`) so you can revoke it later without touching anyone else's tokens. Copy the value immediately — Keboola shows it once.

Whichever you pick, paste the value into `.env.local` as `KBC_TOKEN=...`. Treat it like a password: never commit it, never paste it in screenshots / chat / Slack. Add `.env.local` to `.gitignore` if it isn't already.

### WORKSPACE_ID

A provisioned compute workspace (Snowflake by default; BigQuery on BigQuery-backed projects). The right way to obtain one depends on whether the app reads or also writes.

**Read-only data app — reuse the MCP session's workspace.** Call `mcp__keboola__get_project_info` and read the `workspace_id` field. That's the workspace the agent's MCP session is already using; it has read access to everything in the project. Paste it into `.env.local` and you're done. No need to create a new workspace just for local dev.

**Read-write data app — create a dedicated workspace.** The platform provisions a permission-scoped workspace at deploy time, but that workspace doesn't exist locally. For local testing of writes, you need to create your own workspace with grants matching the production setup:

- Via the UI: project → **Workspaces** → **New Workspace** → Snowflake/BigQuery → pick a size (XS or S is enough). Open the workspace detail and grant it write access on the same tables the app's `direct-grant` output mapping covers.
- Via kbagent (if you're already on that path): `kbagent workspace create ...` then grant the same tables.

In both cases, use the numeric ID (e.g. `12345`), not the Snowflake schema name (e.g. `WORKSPACE_12345`).

Notes:
- One read-only workspace can serve multiple local-dev sessions across developers — no need to provision per-person.
- Never reuse a write-enabled local workspace for production data app deployment. The platform owns workspace provisioning for deployed apps and uses its own workspaces with `direct-grant` output mappings (see "Read-write direct access" below).

### BRANCH_ID

Defaults to `default` (production). Almost always leave it that way.

**Important context:** data apps themselves only live in the **production branch** — the platform does not deploy or run data apps from development branches. So `BRANCH_ID` is not about where the app runs (it always runs in production), but about which branch's tables the app reads from at runtime.

You only need to set `BRANCH_ID` explicitly if:

- The app needs to read tables that live in a **development branch** (e.g. previewing data from an in-progress migration before it lands in production).
- In that case, find the numeric branch ID in the project UI under **Development Branches** — the URL of the branch shows it.

For every other case → omit `BRANCH_ID` (or set it to `default`) and the app reads production tables.

**Local dev with direct Query Service calls needs a numeric `BRANCH_ID`.** The string `"default"` is rejected by the Query Service with a parse error. Don't construct an HTTP call to `/v2/storage/dev-branches` — call `mcp__keboola__get_project_info` and read:

- `branch_id` — the numeric ID to paste into `.env.local`.
- `is_development_branch` — confirms which branch the MCP session is currently scoped to. **Must be `false`** before relying on `branch_id`. If `true`, the MCP is in a dev-branch context — switch to the production branch in your MCP setup and re-run, otherwise you'll paste a dev-branch ID into `.env.local` and the app will read dev-branch tables locally.

## Preferred default for read-only apps: DuckDB-cached RO

For any read-only dashboarding app, this is the default. Don't query the warehouse on every render — cache once into an in-memory DuckDB and serve every dashboard query from local memory.

Why this is the default:
- Querying the warehouse on every render burns DWH credits. A dashboard with 5 KPIs viewed by 100 users per day is 500 queries/day for data that changed once. Multiply by every dashboard the customer runs.
- A single pull from the warehouse into an in-memory DuckDB costs ONE query and serves every subsequent dashboard render at local-process speed (typically sub-millisecond).
- Most dashboards tolerate minutes-old data; users do not notice a 30-minute refresh interval on aggregate KPIs.

The pattern (applies on both Snowflake and BigQuery):
1. On app start: `init()` creates an in-memory DuckDB with the right table schemas.
2. `refresh()` pulls from the warehouse once (via the Query Service, which works on both backends) and bulk-inserts the rows into DuckDB.
3. A background interval (`setInterval` in Node, `threading.Timer` in Python) re-runs `refresh()` every N minutes — typical interval 30-60 min.
4. An admin endpoint (`POST /api/refresh`) forces a refresh on demand for operators who can't wait for the next interval.
5. Every dashboard query runs against DuckDB, not the warehouse.

When NOT to use this default:
- The workspace is governed by row-level security — see "Row-level security" below. A shared cache would show one user's rows to another, and Query Service refuses the background refresh.
- The app writes back via Storage Access — see "Read-write direct access" below. Every read must be current; no caching.
- The user needs sub-minute freshness (live operational monitoring) — see "Direct RO workspace queries".
- The cached dataset would exceed container memory. Rule of thumb: pulling more than a few hundred MB at a time is the warning sign — either pull aggregates instead of raw rows, or fall back to "Direct RO workspace queries".

Full reference and runnable harness: [duckdb-caching.md](duckdb-caching.md) and `templates/duckdb-cache/`. This section is the "why" and "when"; that reference is the "how".

## Direct RO workspace queries

Use this when:
- You're using the MCP `modify_streamlit_data_app` flow, which replaces the `{QUERY_DATA_FUNCTION}` placeholder with a `query_data` helper. Most agent-driven Streamlit creation works this way.
- The cached dataset would be too large for an in-memory cache, OR the freshness requirement is sub-minute.
- You're prototyping and haven't wired DuckDB yet.

Two paths to call the workspace:

- **MCP-injected `query_data`** — when `modify_streamlit_data_app` saves the app, it replaces the `{QUERY_DATA_FUNCTION}` placeholder with a `query_data(sql) -> pd.DataFrame` function. Use it as-is; don't roll your own. Only this MCP tool does the replacement — the placeholder is not a platform feature. If the configuration is written any other way (Storage API, kbagent, a script), leave the placeholder out and define `query_data` yourself with one of the options below, or the app breaks (see [deployment-paths.md](deployment-paths.md), Path A).
- **Query Service via the official SDK** — for Python/JS apps without MCP injection, call the Query Service API (`https://query.<stack>.keboola.com/api/v1/...`) using `keboola-query-service` (Python) or `@keboola/api-client`'s `queryService` client + `queryService` SDK (JS/TS: `createQueryServiceSdk({ queryServiceClient })`). The SDK handles submit + poll + paginate; you call `executeQuery(...)` and get back columns + rows.

**On Snowflake, do NOT post to `/v2/storage/branch/<b>/workspaces/<w>/query`.** That older Storage API workspace-query endpoint returns `workspace.workspaceNotFound` 404s on Snowflake projects — use the Query Service instead. On BigQuery it does work and is a valid alternative (see "Alternative: Storage API workspace-query endpoint" below), but default to the Query Service on both backends.

Required env vars (Keboola auto-injects them on deploy once Storage access is enabled — see
"Enabling Storage access on a deployed app" above if the app is missing `WORKSPACE_ID`):
- `KBC_URL`, `KBC_TOKEN` — auth + base host. In a deployed app the Storage token is also the file named by `STORAGE_API_TOKEN_PATH`, which the platform can rotate; the image then restarts the app (see "The app user token" below).
- `QUERY_SERVICE_URL` — Query Service host. If unset, read it from the Storage API index (`GET {KBC_URL}/v2/storage/?exclude=components` → the `services` entry with `id: "query"`); the React + Vite template's `runQuery` does that for you.
- `KBC_WORKSPACE_MANIFEST_PATH` — JSON file with `{ "workspaceId": "...", "governed": true|false }`. Preferred source per the docs; falls back to the `WORKSPACE_ID` env var (numeric). `governed` says whether row-level security governs the workspace.
- `BRANCH_ID` — **must be numeric.** Query Service rejects the string `"default"`. Get it from `mcp__keboola__get_project_info.branch_id`.

The **Query Service is the preferred path on both backends** — Snowflake and BigQuery alike. The Query Service passes SQL through to the backend unchanged; it does **not** translate dialects, so the one thing that changes between backends is the SQL dialect you emit — identifier quoting and dataset naming. See "BigQuery SQL dialect" below.

BigQuery has an additional option — the Storage API workspace-query endpoint (see "Alternative: Storage API workspace-query endpoint" below). It works, but default to the Query Service.

The MCP-injected `query_data` function signature is consistent across backends; the SDK is also consistent. The SQL you write is the only thing that differs by backend.

Usage pattern in a Streamlit app (Snowflake project, Query Service path):

```python
# Snowflake quoting. On a BigQuery project see "BigQuery SQL dialect" below.
df = query_data('SELECT * FROM "KBC_REGION_PROJID"."in.c-main"."customers" LIMIT 100')
st.dataframe(df)
```

**On Snowflake, always use the full fully-qualified name** — `"<DATABASE>"."<BUCKET>"."<TABLE>"`. Get the exact string from `mcp__keboola__get_tables`' `fully_qualified_name` field (with the table in `table_ids`) (or the equivalent `fqn` field returned by other MCP tools). The database prefix is required: without it, the session default database only sees in-project tables, so any Data Catalog (cross-project linked) tables fail to resolve. A null `fully_qualified_name` means the table cannot be queried from this project — on BigQuery that is every alias table linked from another project; say so instead of building an FQN by hand. Data apps always run in the production branch, so the FQN you get from MCP against main is the right one for the deployed app.

On **BigQuery** the identifier syntax and dataset names differ — backticks, and the bucket's `in`/`out` stage stays inside the single mangled dataset name (e.g. `in_c_main`), never a separate segment. See "BigQuery SQL dialect" below before writing any query.

### Query Service SDK call shape

Python (`keboola-query-service`):

```python
import os
from keboola_query_service import Client

# Injected with Storage access; locally see QUERY_SERVICE_URL under "Getting the env vars" above.
client = Client(base_url=os.environ["QUERY_SERVICE_URL"], token=os.environ["KBC_TOKEN"])

results = client.execute_query(
    branch_id=os.environ["BRANCH_ID"],   # numeric, not "default"
    workspace_id=os.environ["WORKSPACE_ID"],
    statements=['SELECT * FROM "KBC_REGION_PROJID"."in.c-main"."customers" LIMIT 100'],
)
result = results[0]
cols = [c.name for c in result.columns]
rows = [dict(zip(cols, row)) for row in result.data]
```

JS/TS (`@keboola/api-client`'s `queryService` client + `queryService` SDK):

```javascript
import { createQueryServiceClient } from '@keboola/api-client/queryService';
import { createQueryServiceSdk } from '@keboola/api-client/sdk/queryService';

// Injected with Storage access; locally see QUERY_SERVICE_URL under "Getting the env vars" above.
const queryServiceClient = createQueryServiceClient({
  baseUrl: process.env.QUERY_SERVICE_URL,
  auth: { type: 'sapi-token', token: process.env.KBC_TOKEN },
  middlewares: [],
});
const sdk = createQueryServiceSdk({ queryServiceClient });

const [result] = await sdk.executeQuery(
  process.env.BRANCH_ID,      // numeric
  process.env.WORKSPACE_ID,
  {
    statements: ['SELECT * FROM "KBC_REGION_PROJID"."in.c-main"."customers" LIMIT 100'],
    transactional: true,
  },
);
const cols = result.columns.map((c) => c.name);
const rows = result.data.map((row) =>
  Object.fromEntries(cols.map((name, i) => [name, row[i]])),
);
```

The SDKs handle the submit-job → poll-status → paginate-results dance internally. Don't hand-roll that — it's three endpoints, eventual consistency, and partial-page edge cases.

Two statement-level rules (verified on BigQuery, apply on both backends):
- **One SQL command per statement.** Each entry in `statements` must be a single command — a semicolon-joined script in one string is rejected (`ValidationError: Each statement must contain exactly one SQL command`). To run several commands, pass them as separate list items.
- **Statements in one `execute_query` (Python) / `executeQuery` (JS) call share a session/transaction** (default `transactional=True`). A `CREATE TEMP TABLE` in the first statement is visible to an `INSERT` and `SELECT` in later statements of the same call. DML works and `result.rows_affected` is populated (e.g. a two-row `INSERT` returns `rows_affected=2`). A workspace governed by row-level security runs neither: only plain `SELECT`s, see §Row-level security, "Simple queries only".

### How to know which SQL dialect to emit

Call `mcp__keboola__get_project_info` and read the `sql_dialect` field:
- `"Snowflake"` → quote identifiers with double quotes (`"bucket"."table"`), as shown above.
- `"BigQuery"` → quote identifiers with backticks and reference datasets by their mangled bucket name (the `in`/`out` stage stays inside that name, not a separate segment). See "BigQuery SQL dialect" below.

Both dialects go through the **Query Service** (the preferred path). `sql_dialect` tells you which SQL syntax to generate, not which API to call. There are no other dialects today. If `sql_dialect` is missing or returns something else, stop and ask the user before guessing.

### BigQuery SQL dialect — quoting and dataset names

On BigQuery projects, every SQL example on this page that uses Snowflake double-quote quoting (`"bucket"."table"`) has to be rewritten. Two rules cover it. They apply to **both** the read queries here and the read-write Storage Access path below — the Query Service passes SQL through unchanged, so your app is responsible for emitting the correct syntax for the project's backend.

**1. Quote identifiers with backticks, not double quotes.** BigQuery uses backticks (`` ` ``) where Snowflake uses double quotes. A table reference is **two parts** — `dataset.table` — and you may write it either as `` `dataset`.`table` `` or as `` `dataset.table` `` (both are valid; quoting each segment separately is not required). The real trap is **adding a third leading segment**: do not prepend the Keboola stage (`in`/`out`) or a Snowflake-style "database", and do not split the dotted bucket ID into separate backticked parts. BigQuery reads a three-part name as `project.dataset.table` and tries to resolve the first segment as a Google Cloud project — you'll see `The project <stage> has not enabled BigQuery`. (Verified against a live BigQuery project.)

```sql
-- ✅ Correct — dataset.table (two parts); either quoting works
SELECT * FROM `in_c_main`.`customers` LIMIT 1000
SELECT * FROM `in_c_main.customers`  LIMIT 1000

-- ❌ Wrong — the Keboola stage `in` becomes a third (project) segment
SELECT * FROM `in`.`c-main`.`customers` LIMIT 1000
SELECT * FROM `in.c-main.customers`     LIMIT 1000
```

| Backend | Identifier quoting | Example |
| --- | --- | --- |
| Snowflake | Double quotes, full 3-part FQN | `"KBC_REGION_PROJID"."in.c-main"."customers"` |
| BigQuery | Backticks, 2-part `dataset.table` (stage stays in the dataset name) | `` `in_c_main`.`customers` `` |

**2. Reference the dataset by its mangled bucket name.** BigQuery dataset names cannot contain dots (`.`) or hyphens (`-`), so a Keboola bucket is not exposed under its literal bucket ID. The bucket ID maps to a dataset name by replacing every `.` and `-` with an underscore (`_`):

| Keboola bucket ID | BigQuery dataset name |
| --- | --- |
| `in.c-main` | `in_c_main` |
| `out.c-Test-Data---Customers-Products-Orders` | `out_c_Test_Data___Customers_Products_Orders` |

So a table `customers` in bucket `out.c-Test-Data---Customers-Products-Orders` is referenced as:

```sql
SELECT * FROM `out_c_Test_Data___Customers_Products_Orders`.`customers` LIMIT 100
```

Only the **dataset** (bucket) name is mangled — the **table** name keeps its original form. A table named `cashier-data` stays `cashier-data`; it just needs backticks because of the hyphen.

**Find the exact names without deriving them by hand.** Open the table in **Storage** → **Overview** tab; it shows the **Dataset Name** (the bucket's BigQuery dataset, e.g. `in_c_shared_bucket`) and the **Table Name** to use in your queries. If the app needs to discover names dynamically at runtime, query `INFORMATION_SCHEMA.SCHEMATA` to list the datasets the workspace can see (not on a workspace governed by row-level security, which refuses it; see "Row-level security" below). (`mcp__keboola__get_tables`' `fully_qualified_name`/`fqn` is Snowflake-style — on BigQuery, prefer Storage → Overview or translate by the two rules above.)

### Alternative: Storage API workspace-query endpoint (BigQuery)

For BigQuery projects there's an alternative to the Query Service: post to `{KBC_URL}/v2/storage/branch/<branch>/workspaces/<workspace>/query`. **Prefer the Query Service** (above) for new apps; this endpoint is here as another option — e.g. when you want a synchronous call with native-typed rows, or you're maintaining an app already built on it. The call is synchronous (no submit/poll/paginate) and returns rows as dicts with native types — no string coercion needed. (On Snowflake projects this endpoint returns 404 — see the warning above.)

Required env vars: `KBC_URL`, `KBC_TOKEN`, `WORKSPACE_ID` (numeric), `BRANCH_ID` (can be the string `"default"` here — the Storage API accepts it, unlike Query Service).

Python:

```python
import os
import pandas as pd
import requests

def query_data(sql: str) -> pd.DataFrame:
    endpoint = (
        f"{os.environ['KBC_URL']}/v2/storage/branch/"
        f"{os.environ.get('BRANCH_ID', 'default')}/workspaces/"
        f"{os.environ['WORKSPACE_ID']}/query"
    )
    response = requests.post(
        endpoint,
        headers={"X-StorageAPI-Token": os.environ["KBC_TOKEN"]},
        json={"query": sql},
        timeout=60,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("status") == "error":
        raise ValueError(body.get("message"))
    return pd.DataFrame(body["data"]["rows"])
```

JS/TS:

```javascript
async function runQuery(sql) {
  const endpoint =
    `${process.env.KBC_URL}/v2/storage/branch/` +
    `${process.env.BRANCH_ID || 'default'}/workspaces/` +
    `${process.env.WORKSPACE_ID}/query`;
  const res = await fetch(endpoint, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-StorageAPI-Token': process.env.KBC_TOKEN,
    },
    body: JSON.stringify({ query: sql }),
  });
  if (!res.ok) throw new Error(`Workspace query failed: ${res.status} ${await res.text()}`);
  const body = await res.json();
  if (body.status === 'error') throw new Error(body.message);
  return body.data.rows;  // array of { column_name: value } with native types
}
```

A few things worth noting on the BQ path that differ from Query Service:

- **Rows arrive as objects keyed by column name**, not arrays + separate columns metadata. Iterate directly.
- **Cell values are native types** (numbers, booleans, ISO strings for timestamps) — the string-cell coercion you do on the Query Service path is unnecessary here.
- **No submit/poll/paginate.** The endpoint returns the full result in one synchronous response. For very large result sets, add a `LIMIT` on the SQL side; the response doesn't paginate.
- **The skill's templates (`templates/streamlit/`, `templates/react-vite-app/`) are wired for the Query Service with Snowflake quoting.** The Query Service works on BigQuery too, so on a BigQuery project you keep the same client — the React + Vite template's `runQuery` (`server/kbcQuery.ts`) or `keboola-query-service` in Python — and only adjust the SQL (backtick quoting and mangled dataset names, see "BigQuery SQL dialect" above). Switch to this Storage API endpoint only if you specifically want it.

## Read-write direct access (Storage Access)

Real-time read AND write to Keboola Storage. Works on **both Snowflake and BigQuery** backends through the Query Service. No caching — every read must reflect the latest state. Not on a workspace governed by row-level security, which refuses every write (§Row-level security, "Writes").

On BigQuery, the SQL you send must use BigQuery quoting and dataset names — see "BigQuery SQL dialect" under "Direct RO workspace queries" above. Everything else (setup, workspace lifecycle, env vars, the SDK wrapper, SQL-injection validation) is identical across backends.

**Write-back uses Writable Tables. Never put a Storage API token (or any `#…TOKEN` secret) into the
app's secrets to write to Storage.** A token is a long-lived, broad credential; a Writable Table is a
grant scoped to the named tables, which the platform makes to the app's workspace at deploy.
Exception: an app that hosts the Keboola MCP server needs `#KBC_STORAGE_TOKEN` for its tools; follow
the `mcp-data-app` skill.

Writable tables live in the prod app's `storage` block, set like `storage_access` before the draft
is created — see [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) §2. Forgetting them on prod fails
differently from forgetting Storage access: reads keep working and only the writes fail, because
the workspace has no grant on the destination table.

Setup (this is about **writable tables** — the app's own read-only workspace is the separate
`storage_access` argument covered in "Enabling Storage access on a deployed app" above). Use the route of the Keboola path
chosen for this session (SKILL.md rule 7):

1. **kbagent.**
   - Existing app: `kbagent data-app writable-tables-add --project P --app-id ID --table out.c-data-app.records`
     (`--table` repeats; `--dry-run` previews), then `kbagent data-app deploy --project P --app-id ID --wait`.
     The add does not deploy: its result says `deploy_required` and gives the next step. It refuses a
     malformed table ID, a missing bucket or table, and a read-only, linked or external bucket.
   - New app: `kbagent data-app create ... --writable-table out.c-data-app.records` (repeatable).
   - Check: `kbagent data-app writable-tables-list --project P --app-id ID` shows each entry's
     `exists` and `grantable`, plus the app's `storage_access_enabled` and `governed`.
   - Remove: `kbagent data-app writable-tables-remove --project P --app-id ID --table <id>`
     (`--dry-run`). Confirm the removal with the user, then pass `--yes`: with no terminal the
     command refuses without `--yes` (`--json` also skips the prompt). It checks only the ID format, so it also
     removes an entry whose table was dropped. Deploy afterwards.
   - Needs a kbagent that has `data-app writable-tables-add` (check `kbagent data-app --help`;
     upgrade with `kbagent update`). If yours lacks it, use the MCP route or the UI. Still no token.
2. **MCP:** `modify_python_js_data_app(storage={...})` on the prod app, then `deploy_data_app` —
   see [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) §2. `storage` replaces the whole block.
   Python/JS apps only: `modify_streamlit_data_app` has no `storage` argument, so for a Streamlit app use kbagent or the UI.
3. **UI:** App configuration → Advanced Settings → Storage Access section → add writable tables.

What these routes write into the app's configuration — shown so you can read a config, **not to
hand-edit it**: a `storage.output.tables[]` entry per table, with the table ID as `destination` and
`unload_strategy: "direct-grant"`:

```json
{
  "storage": {
    "output": {
      "tables": [
        { "destination": "out.c-data-app.records", "unload_strategy": "direct-grant" }
      ]
    }
  }
}
```

Prerequisites:
- **Storage access is on** (`runtime.workspace.enabled`). kbagent `data-app create` turns it on by
  default. For an existing app: `kbagent config update --project P --component-id keboola.data-apps --config-id <cfg> --merge --set 'runtime.workspace.enabled=true'`
  then `kbagent data-app deploy`, or, for a Python/JS app, MCP `storage_access=True` — see "Enabling Storage access on a
  deployed app" above.
- **The runtime is Streamlit 1.16+ or Python/JS 1.3+.** Check the pin: `runtime.image.version`, or
  `parameters.imageVersion` on older apps; no pin means the default runtime, which is fine. Move a
  pinned older app to a newer runtime first (e.g. the UI runtime selector), then deploy. The UI
  enforces this; kbagent and MCP do not, so check it before adding writable tables through them.
- **The destination table already exists.** The platform never creates it, and a missing table is
  skipped silently: the app deploys, and its writes fail. Create the table first.
- **The bucket is writable.** A read-only, linked or external(-schema) bucket fails the whole deploy:
  the app does not deploy at all, not only its writes. kbagent's `writable-tables-add` /
  `create --writable-table` refuse it up front; the MCP and UI routes do not, so check the bucket
  before adding it there.
- **The app is not governed by row-level / column-level security (RLS/CLS).** A governed workspace
  refuses every write — §Row-level security, "Writes".
- **Deploy after every change.** Grants are made at deploy; adding, removing or changing a writable
  table takes effect on the next deploy.

**Bucket stage doesn't restrict writes.** The destination can be in any stage — `out.`, `in.`, or otherwise — as long as the workspace has write privileges on it. The `out.` examples here are convention; writing back into an `in.` bucket your workspace owns is equally valid. The `direct-grant` strategy is what makes the grant work; the bucket-name prefix is just a label.

Workspace lifecycle: **managed by the platform**. The workspace is kept while the app sleeps and wakes. Each redeploy creates a new workspace, so read its ID at startup and never copy it into config or secrets.

Env vars set when Storage Access is enabled:
- `KBC_WORKSPACE_MANIFEST_PATH` — path to a JSON manifest with `workspaceId` and other metadata. **Preferred source for the workspace ID.**
- `WORKSPACE_ID`, `BRANCH_ID`, `QUERY_SERVICE_URL`, `KBC_TOKEN`.

`QUERY_SERVICE_URL` is the project's Query Service host. Keboola injects it when the app has Storage access. Elsewhere (local dev, older apps) read it from the Storage API index (`GET {KBC_URL}/v2/storage/?exclude=components` → the `services` entry with `id: "query"`) instead of guessing it from the `KBC_URL` hostname.

Library:
- Python: `keboola-query-service`
- JS/TS: `@keboola/api-client`'s `queryService` client (`@keboola/api-client/queryService`) + `queryService` SDK (`@keboola/api-client/sdk/queryService`)

### Wrap the SDK in a single module

Concentrate all env-var reads and SDK construction in one wrapper module. The rest of the app calls `select(sql)` / `execute(sql)` — it never touches `os.environ` or the raw `Client`. Module-level singleton initialisation fails fast on missing env vars, before the first request.

**Python** (`storage.py`):

```python
"""Thin wrapper around keboola-query-service Client."""
import json
import os
from typing import Any

try:  # dev-only — silently ignored in container
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except ImportError:
    pass

from keboola_query_service import Client


class Storage:
    def __init__(self) -> None:
        self.branch_id = os.environ["BRANCH_ID"]
        with open(os.environ["KBC_WORKSPACE_MANIFEST_PATH"]) as f:
            self.workspace_id = json.load(f)["workspaceId"]
        self.client = Client(
            base_url=os.environ["QUERY_SERVICE_URL"],
            token=os.environ["KBC_TOKEN"],
        )

    def select(self, sql: str) -> list[dict[str, Any]]:
        result = self.client.execute_query(
            branch_id=self.branch_id,
            workspace_id=self.workspace_id,
            statements=[sql],
        )[0]
        cols = [c.name for c in result.columns]
        return [dict(zip(cols, row)) for row in result.data]

    def execute(self, sql: str) -> None:
        self.client.execute_query(
            branch_id=self.branch_id,
            workspace_id=self.workspace_id,
            statements=[sql],
        )


storage = Storage()  # module-level singleton
```

**Node.js / TypeScript:** use `templates/react-vite-app/server/kbcQuery.ts` — `runQuery(sql)` from `@keboola/api-client/sdk/dataAppServer` reads the platform's settings on first use (a missing var fails the request, not the server start), finds the Query Service URL without guessing it, reads the Storage token before every request, and sends the signed-in user's token with it (see "The app user token" below).

Usage from the rest of the app:

```python
# Python
rows = storage.select('SELECT "id", "name" FROM "KBC_REGION_PROJID"."in.c-main"."customers" LIMIT 100')
storage.execute('INSERT INTO "KBC_REGION_PROJID"."out.c-data-app"."events" ("id","name") VALUES (\'abc-123\',\'Click\')')
```

```typescript
// TypeScript
const rows = await runQuery('SELECT "id", "name" FROM "KBC_REGION_PROJID"."in.c-main"."customers" LIMIT 100');
await runQuery(`INSERT INTO "KBC_REGION_PROJID"."out.c-data-app"."events" ("id","name") VALUES ('abc-123','Click')`);
```

These examples use Snowflake quoting. On a **BigQuery** project the same `select()` / `execute()` / `runQuery()` calls work unchanged — only the SQL differs, e.g. `` SELECT `id`, `name` FROM `in_c_main`.`customers` LIMIT 100 ``. See "BigQuery SQL dialect" above.

### SQL injection — validate every interpolated value

The Query Service accepts raw SQL and does **NOT** support parameterized queries / bind variables. Every value the app interpolates into SQL must be validated and escaped explicitly. Concentrate validation in one module so route handlers can't accidentally bypass it.

**Python** (`validation.py`):

```python
"""Validate and escape every value that goes into SQL."""
from typing import Final

ALLOWED_STATUSES: Final[frozenset[str]] = frozenset({"pending", "approved", "rejected"})
MAX_TEXT_LEN: Final[int] = 200


class ValidationError(ValueError):
    pass


def parse_int(v, field: str) -> int:
    try:
        return int(v)
    except (TypeError, ValueError) as e:
        raise ValidationError(f"{field} must be an integer") from e


def parse_status(v) -> str:
    s = (v or "").strip().lower()
    if s not in ALLOWED_STATUSES:
        raise ValidationError(f"status must be one of {sorted(ALLOWED_STATUSES)}")
    return s


def escape_sql_text(v, field: str) -> str:
    """Returns inner content; caller wraps in single quotes."""
    if not isinstance(v, str):
        raise ValidationError(f"{field} must be a string")
    if len(v) > MAX_TEXT_LEN:
        raise ValidationError(f"{field} exceeds {MAX_TEXT_LEN} characters")
    return v.replace("'", "''")
```

**TypeScript** (`validation.ts`):

```typescript
export class ValidationError extends Error {}

const ALLOWED_STATUSES = new Set(['pending', 'approved', 'rejected']);
const MAX_TEXT_LEN = 200;

export function parseInt32(v: unknown, field: string): number {
  const n = Number(v);
  if (!Number.isInteger(n) || n < -2_147_483_648 || n > 2_147_483_647) {
    throw new ValidationError(`${field} must be a 32-bit integer`);
  }
  return n;
}

export function parseStatus(v: unknown): string {
  const s = String(v ?? '').trim().toLowerCase();
  if (!ALLOWED_STATUSES.has(s)) {
    throw new ValidationError(`status must be one of ${[...ALLOWED_STATUSES].join(', ')}`);
  }
  return s;
}

export function escapeSqlText(v: unknown, field: string): string {
  if (typeof v !== 'string') throw new ValidationError(`${field} must be a string`);
  if (v.length > MAX_TEXT_LEN) throw new ValidationError(`${field} exceeds ${MAX_TEXT_LEN} characters`);
  return v.replace(/'/g, "''");
}
```

### Rules of thumb for SQL values

Apply in any language:

- **Numeric fields** — coerce to a native number (Python `int()` / `float()`, JS `Number()` + `Number.isFinite` / `Number.isInteger`), then interpolate as a bare numeric. Don't quote.
- **Dates / times** — parse strictly (Python `datetime.date.fromisoformat`, JS `new Date(iso)` + `isNaN(d.getTime())` rejection), then format to whatever the column expects.
- **Categorical fields** — enforce against a hard-coded allow-list (Python `frozenset`, JS `Set`). Reject anything not in it.
- **Free-text fields** — length-cap, then double single quotes (`'` → `''`). Wrap in single quotes at interpolation site.
- **Generated IDs** — use a UUID (`uuid.uuid4().hex` in Python, `crypto.randomUUID()` in Node ≥ 14.17). Never `MAX(id)+1` — race conditions, plus Storage columns are typically `STRING` anyway.

First-class `SQL.literal()` / `SQL.ident()` / `sql.format()` helpers are in development in the Python and JS Query Service SDKs. Once shipped, prefer them over manual sanitization. SDK source repos are listed in [glossary.md](glossary.md) §Libraries.

## Query Service return shape — cells come back as strings

Applies to the Query Service path on **both Snowflake and BigQuery** — direct RO workspace queries and Storage Access reads/writes via `keboola-query-service` / `@keboola/api-client`'s `queryService` client. On either backend, every cell comes back as a **string** regardless of SQL type. Verified on BigQuery: `INT64 42` → `"42"`, `FLOAT64 3.14` → `"3.14"`, `BOOL TRUE` → `"true"`, `NUMERIC 99.95` → `"99.95"`, `TIMESTAMP` → a string, and SQL `NULL` → `None`/`null`. The only native-typed path is the Storage API workspace endpoint (the BigQuery alternative above) — that's why its examples skip the coercion below.

`result.columns` carries the declared type so you know what to coerce, but the type names are driver-dependent: Snowflake reports lowercase internal names (`fixed`, `real`, `text`, `timestamp_ntz`), BigQuery reports uppercase (`INTEGER`, `FLOAT`, `NUMERIC`, `BOOLEAN`, `DATE`, `TIMESTAMP`).

The shape:

- `result.columns: [{ name, type, nullable, length? }]` — column metadata.
- `result.data: T[][]` — rows are **arrays of cells**, not objects. The cells are paired with `columns` by index.
- **Every cell value is a string regardless of SQL `CAST`.** A `COUNT(*)` result comes through as `"42"`, not `42`. A boolean as `"true"`. A timestamp as a string in the underlying database's serialization format.

This is documented behavior of the MCP-injected `query_data` function. Hand the raw strings to a chart library that expects numbers (e.g. `value.toFixed()`) and it crashes — usually as a silent white screen in React without an ErrorBoundary, or a less obvious type error in Streamlit.

**Python (recommended pattern for the MCP-injected `query_data`):**

```python
df = query_data('SELECT "id", "value", "created_at" FROM "KBC_REGION_PROJID"."in.c-main"."events"')
df['value'] = pd.to_numeric(df['value'], errors='coerce').fillna(0)
df['created_at'] = pd.to_datetime(df['created_at'], errors='coerce')
```

The DataFrame's dtype stays `object` (string) until you explicitly convert. Convert at the boundary — once, right after the query — not inside every chart.

**JavaScript (when using `@keboola/api-client`'s `queryService` client directly):** zip `result.data` with `result.columns` to produce objects, and coerce numeric columns. Inspect the actual `column.type` values returned by the API for your project — they're driver-dependent (Snowflake reports lowercase internal names like `"text"`, `"fixed"`, `"real"`, `"timestamp_ntz"`; BigQuery reports uppercase `"INTEGER"`, `"FLOAT"`, `"NUMERIC"`, `"BOOLEAN"`, `"DATE"`, `"TIMESTAMP"`). Don't hand the raw `result.data` straight to the UI layer.

The React + Vite template's `runQuery` (`server/kbcQuery.ts`) already does this, turns Snowflake's epoch-encoded `date` cells into `YYYY-MM-DD`, and returns timestamps from both backends as ISO strings.

```javascript
function toObjects(result) {
  const columns = result?.columns ?? [];
  const rows = result?.data ?? [];
  // Whitelist of column-type substrings that mean "this is numeric, coerce".
  // Inspect column.type from your actual API responses and expand as needed.
  const NUMERIC_TYPE = /^(fixed|real|number|float|double|decimal|integer|int|bigint|smallint|tinyint|numeric)$/i;
  const isNumeric = columns.map((c) => NUMERIC_TYPE.test(c?.type ?? ''));
  return rows.map((row) => {
    const out = {};
    for (let i = 0; i < columns.length; i++) {
      const raw = row[i];
      if (raw == null) {
        out[columns[i].name] = null;
      } else if (isNumeric[i] && typeof raw === 'string' && raw !== '') {
        const n = Number(raw);
        out[columns[i].name] = Number.isFinite(n) ? n : raw;
      } else {
        out[columns[i].name] = raw;
      }
    }
    return out;
  });
}
```

Over-coercing (calling `Number(raw)` on every cell) is just as bad as under-coercing — a zero-padded string like `"00"` becomes the number `0`, and any downstream `.localeCompare()` call crashes because numbers don't have it. Coerce only the columns you know are numeric.

## Input mapping — discouraged for new apps

Snapshot at deploy time. Files appear at `/data/in/tables/<table-name>.csv`. NO write-back. NO fresh data until redeploy.

Use ONLY for static reference data loaded once at deploy time. For everything else, use the DuckDB-cached RO default or RW Storage Access.

Read pattern:

```python
import pandas as pd
df = pd.read_csv("/data/in/tables/customers.csv")
```

## The app user token

**What it is.** Keboola's apps proxy signs a short-lived token for the signed-in user (`X-Kbc-App-User-Token`, a JWT that lives 5 minutes, new on each request) and adds it to every request it passes to the app. The app forwards it, unchanged, on every Query Service call it makes for that request. The browser cannot send it: the apps proxy drops any copy from the browser, and Query Service does not allow it in CORS. So only the server side can forward it.

**Always together with the Storage token.** A Query Service call for a user sends two headers: the user's `X-Kbc-App-User-Token` and the app's own `X-StorageApi-Token`. Never send the user token alone. A call that is not for a user (no user token) sends only the Storage token.

**The token does not depend on row-level security.** It works on any workspace, governed or not, so forward it everywhere.

**Read the Storage token before every request.** The platform mounts the app's Storage token as a file and names it in `STORAGE_API_TOKEN_PATH`; it can rotate the token. `KBC_TOKEN` holds the same value for local runs. Read the file when the variable is set, `KBC_TOKEN` otherwise. If the file cannot be read, fail the call; do not fall back to a `KBC_TOKEN` that may be stale. This is a safeguard, not a requirement: the image restarts the app when the token file changes, so existing code that reads `KBC_TOKEN` once at start is correct and needs no rewrite.

**The React + Vite template does all of this for you,** through `@keboola/api-client/sdk/dataAppServer`. `server/kbcQuery.ts` calls `initializeApp()` once; `server/index.ts` mounts `kbc.server.expressMiddleware()` first and `kbc.server.expressErrorHandler()` before its own error handler. Every Query Service call `runQuery` makes inside a request (submit, polls, result pages) then carries that request's user token with a freshly read Storage token.

Route code does nothing for it. Keep both `app.use` lines in `server/index.ts`, and call `runQuery` from the request handler (directly or through other functions), not from work started outside the request (a timer set at startup, a queue). Never share one in-flight query between requests (for example `pending ??= runQuery(sql)` to merge equal queries): the second user gets the first user's rows.

**Python apps** use `keboola-query-service` 0.4.0 or newer (0.3.0 has none of this): `Client(base_url, auth=...)` takes a credential or a provider, and every method takes a per-call `auth=`. The credentials are `StorageToken(token)` and `AppUserToken(user_token, storage_token=StorageToken(...))`; each token is a value or a callable (for example `lambda: Path(os.environ["STORAGE_API_TOKEN_PATH"]).read_text().strip()`). Pick the credential per request, as the Node provider does, never once for a shared client. A refusal raises `RowLevelSecurityError`.

A Flask backend, for example; a call outside a request (startup, a timer) gets only the Storage token:

```python
import os
from pathlib import Path

from flask import Flask, has_request_context, jsonify, request
from keboola_query_service import AppUserToken, Client, RowLevelSecurityError, StorageToken

app = Flask(__name__)


def read_storage_token() -> str:
    path = os.environ.get("STORAGE_API_TOKEN_PATH")
    return Path(path).read_text().strip() if path else os.environ["KBC_TOKEN"]


STORAGE_TOKEN = StorageToken(read_storage_token)


def credential():
    user_token = request.headers.get("X-Kbc-App-User-Token") if has_request_context() else None
    return AppUserToken(user_token, storage_token=STORAGE_TOKEN) if user_token else STORAGE_TOKEN


client = Client(base_url=os.environ["QUERY_SERVICE_URL"], auth=credential)


@app.get("/api/orders")
def orders():
    try:
        [result] = client.execute_query(
            branch_id=os.environ["BRANCH_ID"],
            workspace_id=os.environ["WORKSPACE_ID"],
            statements=['SELECT "region", COUNT(*) AS "orders" FROM "in.c-crm"."orders" GROUP BY "region"'],
        )
    except RowLevelSecurityError:
        return jsonify(error="Row-level security does not allow this query", code="ROW_LEVEL_SECURITY"), 403
    names = [column.name for column in result.columns]
    return jsonify([dict(zip(names, row)) for row in result.data])
```

Cells arrive as strings, as on every Query Service path; see "Query Service return shape" above.

## Row-level security

A project can govern its workspace with row-level security. Query Service then returns only the rows the identity of the call may see. The app does not filter rows itself.

**Who is refused.** A governed workspace refuses a call that does not carry a signed-in user. That includes every call with only the app's Storage token:

- Code outside a user request: work at startup, a `setInterval`, a scheduled refresh, a background job.
- Requests the apps proxy does not sign: apps with password login or no login, public paths, drafts and Kai's preview of a draft.

**No rows instead of a refusal.** For a signed-in app user, a table with no policy, or whose policy has no rule or `default` for that user, reads as empty: the query succeeds and returns 0 rows. The user is not told that a policy hides the rows. So an empty result is often a missing policy (a new output table, a table the app started to read), not missing data; check the table's policies first. An administrator's call (Storage token only) is refused instead.

A governed workspace refuses `SHOW` / `INFORMATION_SCHEMA` queries. Read the schema with Keboola MCP while building, not from the app at run time.

`runQuery` logs such a refusal and says why (for example "it ran outside a user request"). It never logs a token; `@keboola/api-client` redacts both tokens in its errors.

**Simple queries only.** Query Service rewrites each query so that every governed table is read through its policy, and it refuses any query it cannot rewrite safely. Write every app's read queries this way from the start, governed or not: the same app keeps working when row-level security is turned on later.

**Writes.** A governed workspace runs only reads: it refuses every `INSERT`, `UPDATE`, `MERGE` and `DELETE`. Read-write Storage access (above) works only on a workspace without row-level security, so an app that writes back to Storage cannot have row-level security. Tell the user that before you build one for a governed project.

Allowed — one `SELECT` that reads Storage tables:

- `WHERE`, `GROUP BY`, `HAVING`, `ORDER BY`, `LIMIT`, joins, CTEs (`WITH`), subqueries, `UNION`, window functions, common built-in functions (`SUM`, `COALESCE`, `CASE`, `CAST`, date functions), and reading values out of JSON (`PARSE_JSON("payload"):items[0]:product`, `JSON_EXTRACT_PATH_TEXT`, BigQuery `JSON_VALUE`).
- A multi-step model written as CTEs in one `SELECT` (aggregate, then rank, then filter). BigQuery `CROSS JOIN UNNEST(...)` over an array column.
- Tables named with their bucket: `"in.c-crm"."orders"` (the Snowflake database prefix is fine), BigQuery `` `in_c_crm`.`orders` ``.

Refused:

- Anything that is not a `SELECT`: `CREATE TABLE … AS SELECT`, `SELECT … INTO`, temporary tables, `USE SCHEMA`, `SET` variables, `EXECUTE IMMEDIATE`, stored procedures, and the writes above.
- Table functions and dynamic names: `FLATTEN` / `LATERAL FLATTEN` (one row into many, on Snowflake), `TABLE(...)`, `IDENTIFIER(...)`, `UNNEST` on Snowflake, BigQuery wildcard tables (`events_*`), user-defined functions, and built-ins the engine does not recognize (the refusal names the function: use a standard one, or move the work into a transformation).
- Tables outside Storage buckets (views or tables in the workspace's own schema), unqualified table names, BigQuery `project.dataset.table`, and modifiers on a table: `PIVOT` / `UNPIVOT`, `SAMPLE`, time travel (`AT` / `BEFORE`, `FOR SYSTEM_TIME AS OF`).
- Metadata: `SHOW`, `INFORMATION_SCHEMA`, query history, system variables, `GET_DDL` and similar.
- A CTE name the engine cannot match for sure: quoted differently than where it is declared (`WITH "x" AS (…) SELECT * FROM X`), a CTE that reads itself without `RECURSIVE`, or a name declared only in a nested query. Spell each CTE name the same way everywhere.

**Totals and ranks cover only the user's rows.** Each governed table is filtered before the rest of the query runs, so aggregates and window functions see only the rows the user may see. A rank, a running total or a share of total (`RATIO_TO_REPORT`) is computed over those rows, and two users get different numbers for "rank among all customers". When a figure must cover every row, compute it in a transformation (below) and store it as a column of the output table. Such a column tells each user something about rows they cannot see, so confirm with the user that this is acceptable.

**Preprocess in a transformation, not in the app.** When the data needs work a plain `SELECT` cannot do — flattening a JSON array into rows on Snowflake (`FLATTEN`), several statements, temporary tables — do that work in a Keboola transformation (SQL or Python) and let the app read its output table with a plain `SELECT`. Work a `SELECT` can do (JSON values, CTE models, a heavy join) may stay in the app; move it to the transformation too when every page load would repeat it on a large table. Run the transformation in a flow on a schedule that matches how fresh the app must be. Transformations run as jobs, which row-level security does not govern, so they see every row:

- Keep the column the policy filters on (owner email, region, account) in the output table. An output aggregated across it cannot be filtered per user.
- The output table is a new table: on a governed workspace it needs its own `rls-policy`, or it reads as empty for every app user.
- Its columns are text unless the table is typed, so a number sorts as text (`1, 10, 2`). Cast it in the app's query: `ORDER BY CAST("global_rank" AS INTEGER)`.
- Write it to an `out.c-…` bucket the app reads, and ask the user before creating the transformation or the flow: they are project changes outside the app.
- A Snowflake SQL transformation can read the source table by its full name (`"<DATABASE>"."in.c-crm"."orders"`) without an input mapping; each `CREATE TABLE "<name>"` it runs becomes an output table, mapped to the bucket in its output mapping. With kbagent: `kbagent transformation create --name … --sql-file … --created-table …`, then a flow with a schedule (`kbagent flow schedule`).

**The refusal.** Query Service answers `403` with the exception text `Row-level security does not allow this query`. It comes for a call with no signed-in user, a query that is not a plain `SELECT` on bucket tables, or an invalid policy; a signed-in app user gets no rows instead for a missing policy (see "No rows instead of a refusal"). The precise reason is only in the Query Service log. `@keboola/api-client` turns it into `RowLevelSecurityError` (guard `isRowLevelSecurityError`; its `message` is that text). The template's API answers it with `403 { "error": "Row-level security does not allow this query", "code": "ROW_LEVEL_SECURITY" }`, and the client shows it. Two other failures are not this refusal: a `403` "Failed to get workspace credentials", and a `503` "Row-level security could not be applied to this workspace" (Query Service could not enforce the policies; try again later).

**Caches must be per user.** A cache in the server is shared by every user of the app. In a governed workspace, one user's rows in a shared cache are a leak to the next user.

- Key every server-side cache of query results by user. In the template, use `currentUserKey()` from `server/kbcQuery.ts`: it is the token's `idp` and `sub`, the same for every token of that user. Never key by the token itself, it changes on every request. Cache nothing when `currentUserKey()` is `undefined`.
- The shared DuckDB cache ("Preferred default for read-only apps" above, [duckdb-caching.md](duckdb-caching.md)) does not work in a governed workspace. Its refresh runs outside a user request, so Query Service refuses it, and one shared table would mix users anyway. Query the workspace per request instead, with a per-user cache if it is needed.
- The client cache (TanStack Query in the browser) belongs to one user and needs no change.

**An existing Node app.** An app built before `@keboola/api-client/sdk/dataAppServer` queries with only its Storage token, so once row-level security is on, every query it makes is refused (403 `Row-level security does not allow this query`) even for a signed-in user. Move it over:

1. `@keboola/api-client` at the template's version in `package.json`, `server/kbcQuery.ts` from the template, the two `app.use` lines in `server/index.ts`; delete an old `server/userToken.ts`.
2. Check what the old `runQuery` returned. Apps from the template since 2026-10-12 got the same typed records with lower-case keys, so their callers stay as they are. Older apps got string cells (or had no `kbcQuery.ts` and call Query Service themselves): convert those callers, and drop casts such as `Number(row.TOTAL)` the SDK now does.
3. Key any server cache by `currentUserKey()` and move queries made at startup or in a timer into the request.
4. Preview on a draft as usual. A draft gets no `rlsPolicies` from prod, so it shows the data but not the filtering; the filtering applies after promote.

On a workspace without row-level security the app answers as before.

**Turning row-level security on.** A project admin writes the policies; the app only names them. Ask the user before you create or change one: a policy decides who sees which rows.

- A policy is an `rls-policy` object in Metastore, one per table: `https://metastore.<stack>` (the Connection URL with `connection.` replaced by `metastore.`), header `X-StorageApi-Token` with a project admin token. `GET /api/v1/repository/rls-policy?table=in.c-crm.orders` shows the policies of a table and the column each one filters on. `POST /api/v1/repository/rls-policy` creates one; the response's `data.id` is its ID. `GET /api/v1/schema/rls-policy/1.2.0` (no token) is the full schema.
- A rule selects readers by `groups` or `subjects` (`<idp>|<sub>`), never by email; `["*"]` selects every signed-in user. Its condition may compare a column with the reader's email, `{"$identity": "email"}` (only an email the identity provider verified). Example body, "each user sees their own rows":

  ```json
  {"name": "orders-own-rows", "branch": "main", "schemaVersion": "1.2.0", "scope": "targeted", "targetProjectIds": [<project id>],
   "data": {"table": "in.c-crm.orders", "dialect": "snowflake",
            "rules": [{"groups": ["*"], "condition": {"column": "owner_email", "op": "eq", "value": {"$identity": "email"}}}]}}
  ```

  `dialect` is optional (`snowflake` or `bigquery`); on a BigQuery project use `"bigquery"`, or leave it out.
- Row-level security for an app works only on a project whose default backend is Snowflake or BigQuery, and the project needs the **Row-Level and Column-Level Security** feature (`row-level-security`): during the free public beta (until 28 February 2027) a project admin turns it on in Project settings → Features (search for the label, not the name).
- The app names the policy IDs in its config, `runtime.workspace.rlsPolicies: ["<id>", …]`: one for every table it queries, including a transformation's output tables; a table without one reads as empty. The app deploy is refused (HTTP 400) unless the project has the `row-level-security` feature and the app has an OAuth/OIDC login on every path, so set the login and the list in one config change, then redeploy; the redeploy gives the app a new governed workspace. Saving the config alone checks neither: the refusal comes only at the deploy.
- Only the prod app is governed. A draft gets no `rlsPolicies`, so the filtering shows only after promote, with a real login.

**Streamlit** needs `keboola-streamlit` 0.4.0 or newer to keep the token valid, see [streamlit-apps.md](streamlit-apps.md) §Row-level security.

Column-level permissions are not part of this.
