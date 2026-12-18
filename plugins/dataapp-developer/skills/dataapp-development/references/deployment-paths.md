# Deployment Paths

**Use this when:** you need to pick the right tool for creating, deploying, or managing a Keboola App — depends on which client environment you're running in.

There are three deployment paths, distinguished by what the agent has access to: MCP tools only, MCP plus a local filesystem, or a CLI-driven flow without (or alongside) MCP. Pick the path that matches your client, then pick the tools within that path.

## Contents
- Pick one path per session — don't mix (detection + ask-the-user flow)
- Path A — Claude Desktop / web (MCP-only)
- Path B — Claude Code / local agent with filesystem + MCP
- Path C — CLI agent (kbagent)
- Start or restart an app from a flow
- How to choose

## Pick one path per session — don't mix

When more than one path is available — typical of Claude Code in a Keboola working directory — the agent may have multiple ways to talk to the same Keboola project, and they may point at **different branches or even different projects**. Mixing them within one session is a recipe for silent inconsistency: validating against branch X via MCP, then deploying via kbagent that's wired to branch Y, will produce confusing failures.

### Detect available paths at session start

Run **both** checks in order — don't stop after the first hit. Many agents will see MCP tools and forget kbagent is also there.

1. **kbagent CLI** — run `which kbagent` (Bash). If it returns a path, run `kbagent project list` and capture every alias + project ID + branch. Each alias is a separate candidate path.
2. **Any Keboola MCP** — scan the available tool surface for tools matching `mcp__*[Kk]eboola*` (typically `mcp__keboola-*` for project-local servers, `mcp__claude_ai_Keboola_*` for hosted ones). The config could come from project-local `.mcp.json`, user-level Claude settings, or an org-level marketplace install — all three surface tools the same way. Each distinct prefix is a separate candidate path. Don't condition detection on `.mcp.json` alone.
3. **Filesystem** — implicit by being able to `Write` / `Edit` files. Not a separate path on its own, but it enables kbagent and the local-iteration workflow.

### When more than one is present, ask the user — and list ALL of them

Before any project-mutating call, surface the choice. If kbagent and an MCP are both available, the question MUST include both. Don't silently drop kbagent because you found the MCP first.

When phrasing the question, present each path with its trade-offs honestly. Always offer kbagent when it's available — don't gatekeep — but make sure the user knows what each path costs them:

> I see both an MCP server (`keboola-test` → branch 35403) and kbagent (`new-branches` alias → project 3047, branch 37363) available, with filesystem access. Two viable paths:
>
> - **MCP-only**: compose source into `modify_streamlit_data_app`, deploy via `deploy_data_app`, debug via platform logs. No CLI work on your machine, no local environment to manage.
> - **kbagent + local iteration**: edit `streamlit_app.py` locally, run with `streamlit run` against the workspace, deploy via `kbagent data-app deploy` when it works. Faster iteration loop for non-trivial apps — but you'll be filling in `.env.local`, running shell commands, and debugging CLI output. Expect to hit a few CLI gotchas along the way.
>
> Which would you like? Note: these paths may resolve to different branches or projects.

Let the user decide based on their own comfort with the CLI workflow. Don't pre-pick MCP "to be safe" — the user knows their own context better than the agent does. The job is to surface the trade-off, not to steer.

### Why kbagent + filesystem often beats MCP-only locally

The trade-off is not just "which works" — it's iteration speed.

| Path | Iteration loop | Best for |
|---|---|---|
| **MCP-only (Path A)** | Each edit → `modify_streamlit_data_app` → `deploy_data_app` → wait for container spin-up → check logs via MCP → repeat | Small or quick apps where the first try is close. Demos. No filesystem assumed. |
| **kbagent + filesystem (Path B/C)** | Edit `streamlit_app.py` locally → `streamlit run` against real workspace creds in `.env.local` → verify in browser → only then `kbagent data-app deploy` or `git push` | Non-trivial apps. You catch SQL errors, missing columns, layout bugs locally where the loop is seconds. Only ship a working version. |

The MCP loop can be much slower for any app that needs more than one or two corrections — every cycle pays the platform's container spin-up cost (tens of seconds). The local-iterate-then-deploy loop runs at editor speed.

### Commit to the chosen path

Once the user picks, **don't use the others, not even for unrelated operations like data validation.** Mixed paths against potentially different branches lead to "the schema looked right when I checked but the deploy can't see the table" failure modes that are hard to diagnose. One tool surface per session.

## Path A — Claude Desktop / web (MCP-only to reach Keboola)

The defining constraint of this path is **the only channel to Keboola is MCP**. The agent may have a sandbox filesystem (Claude Desktop now does), a Python runner, a Bash tool — but none of those connect to your Keboola project. They run in the agent's local workspace, isolated. Anything that needs to reach Keboola — source code, deploy commands, log reads — has to go through an MCP tool call.

This matters most for the `modify_streamlit_data_app` flow: the `source_code` argument **is** the deployment artifact. Writing the same code to the sandbox FS first and then re-emitting it as the tool argument doubles output tokens for no benefit. The sandbox FS is useful for scratchpad iteration (cheap `str_replace` edits before a single expensive emit) but the artifact lives in the tool call, not the file.

Available tools:

- `modify_streamlit_data_app` — creates or updates the source code IN the data app configuration (no separate git repo).
- `deploy_data_app(action="deploy", configuration_id=...)` — deploys or restarts the app.
- `deploy_data_app(action="stop", configuration_id=...)` — suspends.
- `get_data_apps([cfg_id])` — returns the latest 20 log lines for debugging, and for a Python/JS prod app its `drafts: [...]` and `legacy_drafts: [...]`.
- `modify_python_js_data_app` — creates a Python/JS prod app (with a Keboola-managed git repo) or updates an app's metadata and config. **Read [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) before calling it** — an empty `configuration_id` creates a second app.
- `create_python_js_data_app_draft`, `delete_python_js_data_app_draft`, `get_data_app_preview_link` — a draft of a Python/JS prod app on a pushed branch, its removal, and a link to look at it.
  With `git_repository="https://github.com/<org>/<repo>"` and `git_auth="organization"` it instead creates a prod app on the customer's private GitHub repo, read through the organization's GitHub connection: no managed repo, no PAT. Drafts and previews work as on a managed repo when prod deploys from `main`. With a `configuration_id` it changes the repository, `git_auth` or `branch` of an existing app through the change call. To move an app off a Keboola-managed repo, which covers every app created from the Apps page or by Kai, use `change_data_app_git_repository` after the code is copied. A new app needs the user's yes, and your reply has to say why. See [github-organization-auth.md](github-organization-auth.md).
- `create_python_js_data_app_git_credential(configuration_id)` — mints a push `git_clone_url` for a prod app: a one-time secret on a managed repo, or a token that expires in about an hour (`expires_at`) on an org-auth repo.
- `change_data_app_git_repository(configuration_id, target, repository, branch, entrypoint, auth_type, username, password, ssh_key)` — moves an existing Python/JS or Streamlit app to another repository (`entrypoint` is for Streamlit only; Python/JS refuses it): `target` is `managed` or `external`, `auth_type` is `organization`, `password`, `ssh_key` or `none`. It does not copy code and does not deploy, and it is refused while drafts are open. Before every call, also a branch-only or auth-only change, check with `check_data_app_git_repository` (read-only, same arguments, returns `can_change` and `blockers`; an app on an external repo keeps its auth type unless the user asks for another); if `can_change` is false, tell the user only the blockers, their fixes and that nothing changed, and stop. Copy the code first, then deploy after. Steps: [github-organization-auth.md](github-organization-auth.md).
- `secrets` argument of `modify_python_js_data_app` / `modify_streamlit_data_app` — sets, rotates and removes app secrets, on create or update: `secrets={"NAME": "value"}` sets or replaces, `{"NAME": null}` removes, names left out are kept. To change only secrets, update with Python/JS `name=''`, `description=''` (e.g. `modify_python_js_data_app(name='', description='', configuration_id=PROD, secrets={"NAME": "value"})`); Streamlit additionally `source_code=''`, `packages=[]`, `authentication_type='default'` (keeps the stored auth). Then `deploy_data_app` so the app gets them. Python/JS: set them on the prod app ([python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) §Secrets and drafts). Values are never returned and there is no MCP tool to list or read them. The reserved names `KBC_TOKEN`, `KBC_URL`, `WORKSPACE_ID`, `BRANCH_ID` are refused. Never ask the user to paste a value into chat when the client offers a secure input; never echo or print a value. Details: [streamlit-apps.md](streamlit-apps.md) §Secrets.
- `query_data`, `get_tables`, `get_project_info` — for validating data before writing code.

After `modify_streamlit_data_app`, ALWAYS call `deploy_data_app(action="deploy")` — without this, changes do not take effect. The existing running app keeps serving the previous code.

For new apps, pass `configuration_id=""`. For updates, pass the existing configuration ID and a non-empty `change_description`.

**Python/JS apps work differently.** Source reaches the platform only through the app's git repo, so this path needs a runner that can speak git. See [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md).

For `authentication_type` defaults and the OIDC-downgrade footgun on updates, see [authentication.md](authentication.md) §MCP defaults.

**Limitations:** the `source_code`-in-the-tool-call flow above is Streamlit-only, and there is no Git deployment mode for Streamlit via MCP. Python/JS apps are supported via MCP, but always through git — see [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md).

**Don't write the source to a local file first.** Even when the runtime gives you a sandbox filesystem (Claude Desktop does), the `source_code` argument is the source of truth — the platform stores it directly in the data-app configuration. Drafting to `/home/claude/streamlit_app.py` and then re-emitting it as the tool argument doubles your output tokens for no benefit. Compose the code directly into the `modify_streamlit_data_app` call. If you want a review step before deploy, draft the code in your reply, get user confirmation, then make the tool call once.

The one legitimate exception: if the source is large enough that you genuinely need cheap iterative edits before a single expensive emit (e.g. via `str_replace` against a sandboxed file), use the local copy as a scratchpad — but only that, and only if the iteration savings beat the redundant emit. For small apps (<100 lines), compose-in-tool is always cheaper.

Local files only become deployment artifacts on Paths B and C (git push or kbagent). The "local development" instructions in [streamlit-apps.md](streamlit-apps.md) and [python-js-apps.md](python-js-apps.md) apply to those paths, not to Path A.

**Debug loop:** if the app fails to start or behaves wrong after deploy, call `get_data_apps(<cfg_id>)` for the latest 20 log lines, fix the `source_code`, call `modify_streamlit_data_app` again with a `change_description`, then `deploy_data_app(action="deploy")`. Repeat. There is no way to attach to a shell or read arbitrary log files from this path.

Minimal example call signature (annotated, not executable):

```python
modify_streamlit_data_app(
    name="My App",
    description="...",
    source_code="""
import streamlit as st
# MCP replaces the next line with the query_data(sql) helper
{QUERY_DATA_FUNCTION}
# ... your app code using query_data(sql)
""",
    packages=["pandas", "plotly"],
    authentication_type="basic-auth",  # "default" on update; "no-auth" only when the user asked to make the app public
    configuration_id="",  # empty for new app
    change_description="",
)

# Then:
deploy_data_app(action="deploy", configuration_id="<id-from-above>")
```

**The `{QUERY_DATA_FUNCTION}` placeholder is an MCP feature, not a platform feature.**

- Only `modify_streamlit_data_app` replaces it, when it saves the configuration.
- On an update you can send either the existing code with the injected `query_data` block, or the placeholder. The tool handles both.
- A configuration written any other way keeps the literal placeholder. That includes the Storage API, kbagent, or a script. In that case don't use the placeholder: define `query_data` in the app code yourself (see "Direct RO workspace queries" in [storage-access.md](storage-access.md)).
- If the literal placeholder reaches the runtime, the app breaks. Streamlit runtime `3.0.1_python-3.13_streamlit-1.64` and newer refuse to start it, with an error that names the placeholder. Older runtimes start, but show `NameError: name 'QUERY_DATA_FUNCTION' is not defined` in the browser.

## Path B — Claude Code / local agent with filesystem + MCP

The most flexible path. Edit code locally with Read/Edit/Write tools. Use a browser (a browser tool, or a headless browser CLI) for visual verification. Use Keboola MCP for storage validation.

For **Streamlit** apps:

- Code mode: edit local file, then push to git OR use `modify_streamlit_data_app` to paste the contents into the data app config.
- Git mode: edit local file, `git push`, then `deploy_data_app` via MCP picks up the new commit.

For **Python/JS** apps:

- Must use git (no Code mode for this type). Work happens on a **draft** branched off the prod app's repo, never on a second app — see [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md).
- Edit locally, push to the draft branch (the draft serves it in seconds), then publish: merge into `main` and `deploy_data_app` via MCP or `kbagent data-app deploy`. Both MCP and kbagent drive the same tools here.
- A customer-provided private GitHub repo: connect it with organization auth before asking for a PAT or SSH key — [github-organization-auth.md](github-organization-auth.md). Through the MCP, such an app on `main` takes the draft flow with a short-lived push token.

Secrets, both types: the MCP `secrets` argument as in Path A, then `deploy_data_app`.

Best fit for:

- Iterating on existing apps with complex changes.
- Multi-file refactors.
- Apps with custom `keboola-config/` setup.
- Anything where visual verification matters (a browser).

**Typical loop:**

1. Validate data with `query_data` / `get_tables` (MCP).
2. Edit code locally with Read/Edit/Write.
3. Push to the draft branch (Python/JS) or paste via `modify_streamlit_data_app` (Streamlit Code mode).
4. Streamlit: `deploy_data_app(action="deploy", ...)` via MCP, or `kbagent data-app deploy --wait` if Path C. Python/JS: no deploy; the draft serves the push.
5. Look at it, take a screenshot, iterate: the running app (Streamlit), or the draft's preview link from `get_data_app_preview_link(configuration_id=PROD, draft_id=DRAFT_ID)` (Python/JS). Deploy a Python/JS app only to publish.

## Path C — CLI agent (kbagent)

**Heads-up: this path expects CLI comfort.** Shell commands, local environment management, hand-edited `.env` files, debugging kbagent output — none individually hard, but they add up. If the user is happy with that workflow, this is the fastest iteration loop on offer. If they're not, Path A (MCP-only) is a lower-friction alternative — surface the trade-off when both are available and let them choose.

Full lifecycle via the `kbagent data-app` command group. Use this when:

- You're working in an agentic CLI environment without MCP (or in addition to MCP).
- You need fine-grained control over deployment versions, simpleAuth passwords, or want to list secret names. Setting and removing secrets doesn't need this path: the MCP `secrets` argument does it (Path A).
- You want to validate the repo before burning a deploy cycle.
- You want the fast local-iteration loop (`streamlit run` against real workspace creds) and you can handle CLI errors when they happen.

Commands:

| Goal                            | Command                                                                                            |
| ------------------------------- | -------------------------------------------------------------------------------------------------- |
| Inventory                       | `kbagent data-app list --project P`                                                                |
| Inspect                         | `kbagent data-app detail --project P --app-id N`                                                   |
| Pre-flight repo before create   | `kbagent data-app validate-repo --git-repo URL --type python-js`                                   |
| Create new app from git repo    | `kbagent data-app create ...`                                                                      |
| Create app with a Keboola-managed repo | `kbagent data-app create --project P --name "My App" --slug my-app --type python-js --use-managed-git-repo --no-deploy` |
| Git credential for a managed repo | `kbagent data-app git-credentials-create --project P --app-id N --type http_token --permissions readWrite --yes` (never print it)|
| Move an app to another repo | `kbagent data-app git-change --project P --app-id N --git-repo URL --git-branch main --git-auth organization` (add `--dry-run` to inspect, `--deploy` to deploy right after the change, also when nothing changed; without it nothing is deployed; `--managed` instead of `--git-repo` to go back to managed). Copy the code and close drafts first |
| Redeploy latest code            | `kbagent data-app deploy --project P --app-id N --wait`                                            |
| Wake auto-suspended app         | `kbagent data-app start --app-id N`                                                                |
| Suspend                         | `kbagent data-app stop --app-id N`                                                                 |
| Read basic-auth password        | `kbagent data-app password --app-id N`                                                             |
| Set / rotate secrets            | `kbagent data-app secrets-set --app-id N --secret '#KEY=VAL'` then `data-app deploy --wait`        |
| List secrets (metadata only)    | `kbagent data-app secrets-list --app-id N`                                                         |
| Remove a secret                 | `kbagent data-app secrets-remove --app-id N --key '#KEY' --yes`                                    |
| Delete app                      | `kbagent data-app delete --app-id N --yes`                                                         |

With MCP available, set and remove secrets with the MCP `secrets` argument (Path A); the kbagent `secrets-set` / `secrets-remove` rows are the alternative. `secrets-list` is the only way to list secret names: MCP has no list tool.

Typical create flow:

```bash
kbagent data-app validate-repo --git-repo URL --git-branch main --type python-js
kbagent data-app create --project P --git-repo URL --git-branch main --type python-js --name "My App" --slug my-app
kbagent data-app deploy --project P --app-id N --wait
kbagent data-app password --app-id N    # if basic-auth
```

**Best practices:**

- Run `kbagent data-app validate-repo --git-repo URL --git-branch BRANCH --type python-js` BEFORE `create`. It walks the repo via GitHub API and emits BLOCKING / WARN / OK per check (golden-rule structure, no `pip install` in setup.sh, port-match, etc.). Saves a full deploy cycle on a misconfigured repo.

- **A private GitHub repo: offer organization auth first.** The platform reads the repo through the Keboola organization's GitHub App connection, so no PAT is created or stored:

  ```bash
  kbagent data-app create --project P --name "My App" --slug my-app \
    --git-repo https://github.com/<org>/<repo> --git-auth organization --git-branch main --type python-js --wait
  ```

  It needs the Keboola GitHub App installed on the GitHub organization and that organization connected to the Keboola organization, both done by someone who is a Keboola organization admin and an owner of the GitHub organization ([how](https://help.keboola.com/management/organization/#connect-github)). It takes https GitHub/GHE URLs only. kbagent has no draft command: drafts and previews of such an app go through the MCP. `create` deploys as part of the call, so no separate deploy is needed. To move an existing app on an external repo (PAT or SSH key) over, run `kbagent data-app git-change --app-id N --git-repo URL --git-auth organization --deploy`. The same command moves an app off the managed repo, after the code is copied. A missing organization connection only fails at deploy, so confirm it before you create. `create --wait` then deletes the new app unless `--keep-on-failure` is passed. Prerequisites, limits and errors: [github-organization-auth.md](github-organization-auth.md).

- When org auth doesn't fit (GitLab or another host, the organization isn't connected), `--git-pat-env GITHUB_PAT_DATAAPP` is the preferred PAT auth — the plaintext token never appears in argv:

  ```bash
  export GITHUB_PAT_DATAAPP=ghp_xxx
  kbagent data-app create --project P --git-repo URL --git-username myuser --git-pat-env GITHUB_PAT_DATAAPP ...
  ```

- For Storage config fields (size, auto-suspend), use `kbagent config update` then `kbagent data-app deploy`. Never use it on the Git section: that goes through `kbagent data-app git-change` or `git-auth-set` (see the table above, and [github-organization-auth.md](github-organization-auth.md)):

  ```bash
  kbagent config update --component-id keboola.data-apps --config-id ID --set 'runtime.backend.size="medium"' --merge
  kbagent data-app deploy --project P --app-id N --wait
  ```

  The deployment record's `configVersion` does NOT auto-advance when Storage advances. You must redeploy to pick up the new config.

- Detailed gotchas (per-project KMS encryption, transient `state == stopped` during initial deploy, auto-injected `parameters.id`) live in the kbagent skill's `references/data-app-workflow.md`. Don't duplicate them here — link there if needed.

---

## Start or restart an app from a flow

To start or restart an app on a schedule or after other jobs, add a task with the `keboola.data-app-control` component to a flow. `appId` is the app's ID. You find it as **App ID** in the app's **App Info** panel; it is the same value as `parameters.id` in the app's `keboola.data-apps` config. The task has no `configId`:

```json
{
  "type": "job",
  "componentId": "keboola.data-app-control",
  "configData": {
    "parameters": {
      "appId": "<App ID>"
    }
  },
  "mode": "run"
}
```

By default (`forceRestart` true) the task restarts the app's currently deployed version in place, or starts it if it is not running. The restart keeps the same code and the same configuration version. The task never builds new code and never deploys a new configuration version, so new code or saved settings need `kbagent data-app deploy` / `deploy_data_app` first. Add `"forceRestart": false` to `configData.parameters` to only start a stopped or sleeping app and leave a running one alone.

The job waits until the new container serves. A failed restart leaves the app stopped. An app with no production deployment fails the job, unless a deployment is being promoted: then the job waits for it. Deploy the app first.

**Do not run `keboola.data-apps` as a job or add it as a flow task.** The `keboola.data-apps` configs only store app settings. Start, stop and deploy an app with the data-app tools (`deploy_data_app`, `kbagent data-app ...`), or with the flow task above. Reading and updating these configs (`config detail`, `config update --component-id keboola.data-apps`) is fine.

---

## How to choose

| Your client                                | Recommended path                                                       |
| ------------------------------------------ | ---------------------------------------------------------------------- |
| Claude Desktop / claude.ai (no filesystem or with sandbox) | Path A (MCP-only) — Streamlit, or Python/JS if the runner can speak git. Compose Streamlit code in-tool; don't drift into "local dev" mode even when a sandbox FS is available. |
| Claude Code or local IDE agent             | Path B (filesystem + MCP). Either MCP or kbagent drives Python/JS — pick one per session |
| Agentic CLI without MCP                    | Path C (kbagent) for everything                                        |
| CI/CD pipeline                             | Path C (kbagent) — non-interactive, scriptable                         |

If both Path B and Path C are available, prefer Path B for one-off changes and Path C when you need batch operations, validate-repo, or non-interactive scripting.

**Decision shortcuts:**

- You can't write to a local filesystem -> Path A, and Streamlit only (Python/JS needs git).
- You're building a Python or JS (non-Streamlit) app -> any path with git; read [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) first.
- You want to iterate on a Streamlit dashboard with screenshots -> Path B.
- You're scripting deploys in CI -> Path C.
- You need to set, rotate or remove secrets -> the MCP `secrets` argument (Path A / B), then `deploy_data_app`. Path C (`kbagent data-app secrets-set`) is the alternative, and the way to list secret names.
- The app's code is in a private GitHub repo -> organization auth on any path with git, before a PAT ([github-organization-auth.md](github-organization-auth.md)).

See [streamlit-apps.md](streamlit-apps.md) and [python-js-apps.md](python-js-apps.md) for the per-type build details once you've picked a path. For Python/JS, [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md) decides which app you build into.
