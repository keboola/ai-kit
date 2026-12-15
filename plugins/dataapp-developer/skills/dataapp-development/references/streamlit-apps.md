# Streamlit Apps

**Use this when:** you're building, modifying, or debugging a Streamlit app on Keboola.

This reference covers Keboola-specific concerns for Streamlit apps: how they get deployed, what's already in the image, how secrets and themes work, and how to keep local dev in parity with production. For the iterative change loop (validate -> build -> verify) on an existing app, see [dev-workflow.md](dev-workflow.md).

## Contents
- Deployment modes (Code mode vs Git Repository mode)
- Base image and packages
- Secrets (MCP `secrets` argument, UI upload, repo-based `.streamlit/secrets.toml`)
- Theming
- AgGrid Enterprise
- Storage access from Streamlit
- Local development
- Capturing errors for platform logs

## Deployment modes

Keboola supports two ways to ship Streamlit code into a data app slot. The choice is a one-line decision in the configuration UI, but it changes how you manage code, dependencies, and secrets.

**Code mode** lets you paste Python source directly into the Keboola UI. This is the fastest path for a single-file prototype or a demo. The UI also exposes a Packages field for extra pip dependencies that aren't pre-installed in the base image. Code mode has two real limitations:

- There is no file tree. Anything beyond a single `streamlit_app.py` -- multiple pages, helper modules, static assets, custom themes via `.streamlit/config.toml` -- has nowhere to live.
- Theme overrides have to be smuggled in via `parameters.dataApp.streamlit.config.toml` as a TOML string in the JSON editor (see Theming below).

**Git Repository mode** points the data app at a GitHub repository. The repo can be public or private. For private repos, Keboola accepts:

- **Organization auth (offer this first)** — `parameters.dataApp.git.authType: "organization"`, set with `kbagent data-app git-change`, never by editing the configuration. The platform reads the repo through the Keboola organization's GitHub App connection, so no credential is stored. Needs the Keboola GitHub App installed on the GitHub organization and that organization connected to the Keboola organization, both done by someone who is a Keboola organization admin and an owner of the GitHub organization ([how](https://help.keboola.com/management/organization/#connect-github)). https GitHub/GHE URLs only, read-only, no dev mode yet. Set it up with `kbagent data-app create --type streamlit --git-auth organization …`; `modify_streamlit_data_app` has no git mode, so the MCP-only path can't. See [github-organization-auth.md](github-organization-auth.md).
- A GitHub username + Personal Access Token (PAT) pair, or
- An SSH private key for deploy-key style access.

Git mode is the right choice whenever the app has more than one file, needs a real `pyproject.toml`, or wants a committed `.streamlit/config.toml` and `.streamlit/secrets.toml.example`.

Regardless of mode, **never paste secrets into a public repo**. API tokens, database passwords, and OAuth client secrets belong in `dataApp.secrets` on the configuration -- they get injected as environment variables at runtime. The repo only sees a `.streamlit/secrets.toml.example` with placeholder values.

## Base image and packages

The Keboola Streamlit base image already includes the libraries most data apps need, so you usually don't need to declare them. Pre-installed across all backend versions:

- Streamlit core stack: `streamlit`, `pandas`, `numpy`, `matplotlib`, `plotly`, `scikit-learn`, `seaborn`
- Utilities: `graphviz`, `deepmerge`, `python-dotenv`, `toml`
- Keboola helpers: `keboola.component`, `streamlit-aggrid`, `streamlit-keboola-api`, `streamlit_authenticator`

If you need anything else -- `duckdb`, `pydeck`, `altair`, an LLM SDK, an HTTP client -- declare it in the **Packages** field on the configuration. The field accepts pip-style lines, one per package, and runs at container start.

From backend version 1.15.0 onward, the runtime exposes a Python version selector with **3.10**, **3.11**, and **3.13** available; **3.10** is the default. Lock the version explicitly if your dependencies require a specific minor release.

## Secrets

Secrets reach a Streamlit app on Keboola through `st.secrets`, but how they get there depends on the deployment mode. There are three ways to set them and they behave differently.

**1. MCP `secrets` argument (the default for an app deployed on Keboola).** Pass `secrets` on create or update. A secrets-only update: `modify_streamlit_data_app(name='', description='', source_code='', packages=[], authentication_type='default', configuration_id=..., secrets={"NAME": "value"})`. How it behaves:

- `{"NAME": "value"}` sets or replaces; `{"NAME": null}` removes (removing a missing name does nothing). Names not in the call are kept; without `secrets` the stored secrets are untouched.
- The app gets them on `deploy_data_app`. In the secrets-only update, the empty values keep the script, packages, slug, name and description, and `authentication_type='default'` keeps the auth.
- The key is `NAME` or `#NAME` (the same secret); `NAME` must match `^[A-Za-z_][A-Za-z0-9_]*$`. Streamlit keeps the case: `#api_key` and `#API_KEY` are two secrets. Two keys naming the same secret in one call are refused.
- The value is a non-empty string. `""` is refused (use `null` to remove), and so is the `[REDACTED]` placeholder config reads return. A `KBC::` cipher is stored as is.
- Stored encrypted as `#NAME`. Values are never returned: the output lists names only (`secrets_set` / `secrets_removed`) and errors name keys, never values. No MCP tool lists or reads secrets; `kbagent data-app secrets-list` lists names.
- The whole call is validated first: one invalid entry refuses it and nothing is written.
- `update_config` refuses the `keboola.data-apps` component; use the `secrets` argument.
- Never ask the user to paste a secret value into chat when the client offers a secure input. Never echo or print a value.

The same argument works on `modify_python_js_data_app`, where names match case-insensitively and secrets go on the prod app: [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) §Secrets and drafts.

**2. Direct UI upload of `secrets.toml`.** In the configuration UI you can paste or upload a `secrets.toml` file. Keboola parses it and stores each value as a flat, top-level secret. Importantly, **TOML sections are not preserved**. A file like:

```toml
[snowflake]
account = "abc-12345"
user = "data_app_user"
```

is imported as two flat keys: `snowflake.account` collapses to `account`, and you access it as `st.secrets["account"]`, not `st.secrets["snowflake"]["account"]`. If you rely on grouped access, either flatten the keys yourself (`snowflake_account`, `snowflake_user`) or use the repo path below.

**3. Repo-based `.streamlit/secrets.toml`.** For Git-deployed apps you can commit a `.streamlit/secrets.toml` (only when the repo is private, obviously). Streamlit reads it directly and nested groups work the way the TOML spec says they do:

```toml
[snowflake]
account = "abc-12345"
user = "data_app_user"
```

```python
account = st.secrets["snowflake"]["account"]
```

Two more rules apply regardless of upload path:

- **Do not name a secret `KBC_TOKEN`, `KBC_URL`, `WORKSPACE_ID` or `BRANCH_ID`.** The platform sets `KBC_TOKEN` automatically -- you get a scoped Storage API token at runtime without doing anything -- and `WORKSPACE_ID` / `BRANCH_ID` are managed by the MCP server and `storage_access`. The MCP refuses to set or remove these names, in any case.
- **The `#`-prefix convention** from `dataApp.secrets` strips the `#` and uppercases the name when exporting as an environment variable. So a secret called `#my_api_key` lands in the container as `MY_API_KEY`. `st.secrets` strips the `#` but keeps the case: `st.secrets["my_api_key"]`. Use the env var for anything you also want to read via `os.environ` rather than `st.secrets`.

## Theming

Two paths to a custom theme:

1. **Theming UI** in the Keboola app configuration — presets (Keboola, Light Red, Light Purple, Light Blue, Dark Green, Dark Amber, Dark Orange) plus color pickers for the four customizable channels.
2. **Raw `config.toml`** — committed `.streamlit/config.toml` for git-deployed apps; `parameters.dataApp.streamlit.config.toml` as a TOML-formatted string in the JSON config editor for Code-deployed apps.

The default Keboola palette and the canonical theme `config.toml` snippets live in [styling-guide.md](styling-guide.md) §Streamlit.

**One Theming UI behavior worth knowing:** it overwrites the `[theme]` section on save but **preserves other sections** like `[server]` or `[browser]`. You can safely keep server-side options alongside the theme — they survive a colleague tweaking colors in the UI:

```toml
[server]
maxUploadSize = 500

[browser]
gatherUsageStats = false
```

## AgGrid Enterprise

AgGrid Enterprise is licensed platform-wide, so any data app can use the enterprise features (set filters, master-detail, range selection, server-side row model) without bringing its own license key. The key is exposed through the `keboola-streamlit` helper:

```python
import streamlit as st
from keboola_streamlit import KeboolaStreamlit

URL = st.secrets["kbc_url"]
TOKEN = st.secrets["kbc_token"]

keboola = KeboolaStreamlit(URL, TOKEN)
license_key = keboola.aggrid_license_key
```

Pass `license_key` straight into the AgGrid component:

```python
from st_aggrid import AgGrid, GridOptionsBuilder

gb = GridOptionsBuilder.from_dataframe(df)
gb.configure_default_column(filterable=True, sortable=True)
grid_options = gb.build()

AgGrid(
    df,
    gridOptions=grid_options,
    license_key=license_key,
    enable_enterprise_modules=True,
)
```

Without `enable_enterprise_modules=True` the license key is ignored and you fall back to the community feature set.

## Storage access from Streamlit

For the full pattern -- which workspace gets mounted, how RO/RW differs across Snowflake and BigQuery, and which Keboola SDK to use -- see [storage-access.md](storage-access.md).

Short version: by default a Streamlit data app gets a read-only workspace, which you query through the Query Service on both Snowflake and BigQuery projects (on BigQuery the SQL quoting and dataset names differ — see [storage-access.md](storage-access.md); a Storage API endpoint is also available there as an alternative). The runtime injects `KBC_URL` and `KBC_TOKEN`, and mounts the app's workspace manifest at `KBC_WORKSPACE_MANIFEST_PATH`, which `get_workspace()` from `keboola-streamlit` reads. In production these come from the platform; for local development you set `KBC_URL` and `KBC_TOKEN` in `.streamlit/secrets.toml` (read via the env-parity pattern below) and point `KBC_WORKSPACE_MANIFEST_PATH` to a small manifest file.

### Cache the Storage client across reruns

Streamlit reruns the script top-to-bottom on every user interaction. If you construct your Storage / SDK client inside the script body, you'll re-read env vars, re-parse the workspace manifest, and re-open an HTTP client on every interaction. Wrap construction with `@st.cache_resource` so the client persists across reruns:

```python
import streamlit as st
from storage import Storage  # the wrapper from storage-access.md §Wrap the SDK in a single module

@st.cache_resource
def get_storage() -> Storage:
    return Storage()

storage = get_storage()
# Snowflake quoting; on BigQuery use `out_c_data_app`.`mvc-crashes` — see storage-access.md
rows = storage.select('SELECT * FROM "KBC_REGION_PROJID"."out.c-data-app"."mvc-crashes" LIMIT 100')
st.dataframe(rows)
```

`@st.cache_resource` is for connection-like objects (DB clients, ML models) that should never be re-created. For caching the rows themselves across reruns, wrap the read with `@st.cache_data(ttl=60)` instead. It is one cache for all sessions and users of the app; see "Row-level security" below for a per-user key:

```python
@st.cache_data(ttl=60)
def load_recent_crashes() -> list[dict]:
    return storage.select('SELECT * FROM "..."."..." ORDER BY "created_at" DESC LIMIT 100')
```

If you reach this question, you usually want both — `@st.cache_resource` for the client, `@st.cache_data` for the result data with a TTL appropriate to how stale the user can tolerate.

### Row-level security

In a workspace governed by row-level security, Query Service returns only the rows of the signed-in user. It needs the user token (`X-Kbc-App-User-Token`) that Keboola's apps proxy adds to the request.

Streamlit holds one WebSocket open for the whole session and sees only its first request. The apps proxy signs the token once, when the socket opens, and the token lives 5 minutes. So it also adds a refresh token, and `get_app_user_token()` from `keboola-streamlit` 0.4.0 or newer gets a new user token from the proxy less than a minute before the old one expires. The proxy closes the socket after at most 1 hour; Streamlit reconnects at once and gets a new pair. When the sign-in ends (sign-out, lost access), the app shows "Your sign-in to this app has expired. Reload the page."

What the template does, and what to keep when you change `utils/data_loader.py`:

- The token comes only from `keboola-streamlit` (`get_app_user_token()`, `get_app_user_key()`); never read `X-Kbc-App-User-Token` from `st.context.headers` yourself, or the token stops working after 5 minutes. `_auth()` picks the credential once per query, before the cache: the user's token through `AppUserToken(<callable>, storage_token=...)`, together with the app's Storage token (the SDK calls the callable before every request); in a governed workspace with no user signed in it raises; elsewhere without a user, the Storage token alone. The client (`@st.cache_resource`) is shared and never holds the user's token.
- `@st.cache_data` is one cache for all users of the app, keyed only by the function's arguments. The template's cached function takes `user_key`, the token's `idp` and `sub` from `get_app_user_key()`, and the workspace's `id` and `governed`, so a result does not outlive a change of the workspace or of its row-level security. Streamlit leaves arguments whose name starts with `_` out of the key, so never rename it to `_user_key`: one user's rows would go to the next user. Key any new `@st.cache_data` of query results the same way.
- The workspace comes from `get_workspace()` (`keboola-streamlit` 0.5.0 or newer), which reads the workspace manifest on every call; a local run points `KBC_WORKSPACE_MANIFEST_PATH` to a small manifest file with the app's workspace ID. When `governed` is `True` and no user is signed in, the template shows "This app's data needs a signed-in user." and sends nothing, before the cache. Otherwise nothing changes; Query Service still refuses what the user may not read.
- A failed query raises inside the cached function, so it is not cached. A row-level security refusal (`RowLevelSecurityError`) shows "You have no access to this data."; an expired sign-in (`AppUserTokenError`) shows its own message.
- The tests in `tests/` check this; run `uv run --group dev pytest -q tests`.
- The shared DuckDB cache does not fit a governed workspace; `templates/duckdb-cache/python/cache.py` turns itself off when the manifest says `"governed": true`, or when Query Service refuses its refresh (`enabled()` is then False).

See "Row-level security" in [storage-access.md](storage-access.md) for the governed workspace and its policies.

## Local development

**This section applies to git-deployed apps (Path B / C in [deployment-paths.md](deployment-paths.md)) and to humans iterating on a checkout.** If you're an agent deploying via `modify_streamlit_data_app` (Path A), skip — the tool argument is the deployment artifact, there's no local-vs-prod parity to maintain, and even Claude Desktop's sandbox filesystem doesn't change that. Compose the source code directly into the tool call.

Running the app on your laptop should look like Keboola without trying to be Keboola. Same code, same secrets shape, same `streamlit_app.py` entrypoint -- only the source of the credentials changes.

```bash
# Install
uv sync
# (or fallback: pip install -e .)

# Set local credentials
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Edit secrets.toml with real KBC_URL, KBC_TOKEN, BRANCH_ID

# The app's workspace: the platform mounts its manifest; locally, write one with the app's workspace ID
echo '{"workspaceId": "12345", "governed": false}' > workspace-manifest.json

# Run
KBC_WORKSPACE_MANIFEST_PATH=workspace-manifest.json streamlit run streamlit_app.py
```

Then open http://localhost:8501.

See [storage-access.md](storage-access.md) §Getting the env vars for local development for where to find each value in the Keboola UI.

The key pattern for keeping prod and local in sync is **read config from env first, fall back to `st.secrets`**:

```python
import os
import streamlit as st

kbc_token = os.environ.get('KBC_TOKEN') or st.secrets.get('KBC_TOKEN')
kbc_url = os.environ.get('KBC_URL') or st.secrets.get('KBC_URL')
```

The workspace is the exception: `get_workspace()` from `keboola-streamlit` reads the app's workspace manifest (`KBC_WORKSPACE_MANIFEST_PATH`), never `st.secrets`. Locally, point it to a manifest file as shown above.

In Keboola the env vars are populated from `dataApp.secrets` and the first lookup wins. Locally, env vars are typically unset, so the code falls through to `st.secrets`, which Streamlit loads from `.streamlit/secrets.toml`. Same module, both environments, no `if PRODUCTION:` branching.

Hot reload comes for free -- save the file and Streamlit re-runs the script. No watcher to configure.

A starter `.streamlit/secrets.toml.example` to commit:

```toml
# Copy to .streamlit/secrets.toml and fill in real values.
# Never commit secrets.toml -- it should be in .gitignore.
KBC_URL = "https://connection.keboola.com"
KBC_TOKEN = "your-storage-api-token"
BRANCH_ID = "1234567"
```

For the inner-loop workflow on an existing app -- changing a query, adding a filter, fixing a layout -- see [dev-workflow.md](dev-workflow.md), which covers the validate -> build -> verify cycle with the right browser + MCP checkpoints. For deciding when a Streamlit app is the right tool at all (versus a FastAPI service or a Next.js frontend), see [choosing-app-type.md](choosing-app-type.md).

## Capturing errors for platform logs

**Streamlit silently swallows uncaught exceptions into its UI.** It shows the traceback to the user in the browser but does NOT write it to `stdout` / `stderr` by default. Platform-side log readers (the Terminal Log tab, `mcp__keboola__get_data_apps([cfg_id]).deployment_info.logs`) therefore see nothing — making remote debugging impossible.

Wrap `main()` in a logging decorator that catches, logs, then re-raises so Streamlit still shows the error in the UI:

```python
import functools
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def log_exceptions(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logger.error(f"Unhandled exception: {e}", exc_info=True)
            raise  # re-raise so Streamlit still shows it in the UI
    return wrapper


@log_exceptions
def main():
    # all your Streamlit code here
    ...


main()
```

Apply the same wrapper to long-running callback functions, background threads, or any code path that runs outside of Streamlit's main rerun loop. Python/JS apps (Flask, FastAPI, Express) don't need this — their frameworks already log uncaught exceptions to `stderr`, which supervisord forwards to platform logs.

For reading the logs once they're emitted, see [troubleshooting.md](troubleshooting.md) §Reading logs.
