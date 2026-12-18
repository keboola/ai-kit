# GitHub Organization Auth

**Use this when:** a data app's source lives in a private GitHub repo — the user's or their company's — and you are about to ask for a Personal Access Token (PAT) or an SSH key. Offer the organization connection first.

A data app config can read its repo through the Keboola organization's GitHub App connection instead of a stored credential:

```json
"parameters": {
  "dataApp": {
    "git": {
      "repository": "https://github.com/<org>/<repo>",
      "branch": "main",
      "authType": "organization",
      "private": true
    }
  }
}
```

At each deploy the platform mints a short-lived, read-only token from oauth-service through that connection. To push, `create_python_js_data_app_git_credential` mints a short-lived write token the same way. Nothing is stored in the configuration: no `username`, no `#password`, no `#sshKey`. Nobody has to create, paste or rotate a PAT.

**Change an existing app's Git setup only with the change call:** `kbagent data-app git-change` or `change_data_app_git_repository`. That covers the repository URL, managed or external, the branch, the entrypoint, authentication and credentials. Never edit the Git section of the configuration directly (`update_config`, `kbagent config update`, `kbagent sync push`, the JSON editor). `modify_python_js_data_app` (for a Git change, when `git_repository` or `branch` is passed) and `kbagent data-app git-auth-set` go through the same change call, so they are fine. The call checks that Keboola can read the repository, keeps the managed credentials consistent and takes the app lock; when you decline a direct edit, give this reason. With the MCP, check before every change call, also for a branch-only or auth-only change of an app already on an external repo: call `check_data_app_git_repository` first and handle its result as in step 2 below. The check needs the repository with target `external`: pass the one the change will use, which is the app's stored `git.repository` when it stays. For an app already on an external repo, keep its auth type unless the user asks for another, and don't offer another one yourself. The check can't take a secret, so for an app on a password or an SSH key, check with `none`, go on when `targetUnreachable` is the only blocker, and leave `auth_type` out of the change call, which then keeps the stored credentials.

## Contents
- Prerequisites
- Limits
- Create or switch an app (MCP, kbagent)
- Changing the code of an org-auth app
- Errors and what to do
- Side note: Custom Python and dbt use the same connection

## Prerequisites

Both are one-time, per Keboola organization, and done in this order. The agent can't do either of them. They need a person who is **both a Keboola organization admin and an owner of the GitHub organization**, so tell the user who that has to be:

1. **Install the Keboola GitHub App** on the GitHub organization, with access to the repo ("Install GitHub App").
2. **Connect the GitHub organization** to the Keboola organization ("Connect GitHub organization").

Both buttons are on the organization's GitHub tab: `https://connection.<stack>/control/organizations/<org-id>?tab=github`. Give the user that URL or the docs page (https://help.keboola.com/management/organization/#connect-github). Don't point them to a menu path: most customer admins don't see the link to that page in the menu.

**Confirm both before you create the app.** A missing connection, an App that doesn't cover the repo, or a host the stack has no GitHub App for is only detected when the app deploys, not when it is created. With the MCP, check first with `check_data_app_git_repository` (without `configuration_id`, it checks the repository only). If `can_change` is false, tell the user only the blockers, their fixes and that nothing changed, and stop. The only next step you may name is "tell me when it is fixed and I'll check again". Without the MCP, ask the user, or their organization admin, whether the GitHub organization is connected and the App is installed. If they aren't sure and want to try anyway, what a failed try leaves behind depends on the path:

- **MCP:** `modify_python_js_data_app` has already created the app when `deploy_data_app` fails. Tell the user first that a failed try leaves an app they'll have to delete or switch to another auth.
- **kbagent:** `data-app create --wait` deletes the new app when its first deploy fails, unless you pass `--keep-on-failure`. A failed try leaves nothing to clean up.

## Limits

| Limit | Consequence |
|---|---|
| `https://` URL only | `git@github.com:org/repo.git` is refused. Use `https://github.com/org/repo` |
| github.com or a GitHub Enterprise host the stack is configured for | The MCP accepts only `github.com` and `*.ghe.com`. A GHE Server host on its own domain works through kbagent, not the MCP. GitLab, Bitbucket and other hosts still need a PAT or SSH key. The stack checks the host at deploy time |
| Short-lived push token | `create_python_js_data_app_git_credential` returns a token valid for about an hour (`expires_at`), for that one repository. On a 401/403, mint a new one and `git remote set-url`. It needs the GitHub organization owner to approve the GitHub App's write access |
| The draft flow assumes prod on `main` | Drafts and their preview links work as on a managed repo, branched off `main`, and promote pushes back to `main`. For an app on another branch, push to its branch and redeploy prod |
| `main` may move and may be protected | Before promote, merge `origin/main` into the draft branch. When the push to `main` is refused, open a pull request with the push token and redeploy prod once it is merged |
| An app on a Keboola-managed repo moves in two steps | Move it with `change_data_app_git_repository` or `kbagent data-app git-change` after the code is copied (see below) |
| Exclusive with credentials | A `git` block with `authType: organization` and a `username` / `#password` / `#sshKey` is rejected |

When one of these rules it out (a GitLab repo, say), fall back to the Keboola-managed repo (`keboola-git` skill) or to a PAT or SSH key.

## Create or switch an app

Pick the driver per [deployment-paths.md](deployment-paths.md) — don't mix.

**MCP** — `modify_python_js_data_app` with `git_repository` and `git_auth='organization'` creates a prod app on that repo, with no managed repo:

```python
modify_python_js_data_app(
    name="Revenue Dashboard",
    description="...",
    configuration_id="",           # CREATE a prod app; say so in your reply first
    git_repository="https://github.com/acme/revenue-dashboard",
    git_auth="organization",
    branch="main",                 # default
)
deploy_data_app(action="deploy", configuration_id="<id-from-above>")   # prod mode
```

For an existing app, `modify_python_js_data_app` with a `configuration_id` (`git_repository`, `git_auth`, `branch`) and `kbagent data-app git-auth-set` go through the same change call as `change_data_app_git_repository`, so they are fine for a repository or sign-in change on an app already on an external repo (`is_managed_git_repo: false`). `change_data_app_git_repository` with `target="external"`, the repository and `auth_type="organization"` does the same. Its stored credentials are dropped.

**An app on a Keboola-managed repository** (`is_managed_git_repo: true`, or not reported) is the case that needs care. Call it "the Keboola-managed repository" every time, never "Keboola's copy" or another name. That covers every app created from the Keboola Apps page or by Kai. Move it with `change_data_app_git_repository` or `kbagent data-app git-change`. It changes only where the app reads its code from: it does not copy code and does not deploy. So the order matters:

1. **Ask how Keboola will read the repository**, unless the user already named the way: then use it. Ask for the repository URL and the branch the same way, as a normal chat question: they are not secrets, so never collect them, or anything else in the switch, with a credentials form (Kai's `request_credentials`). Don't assume one way, and don't say that a private repository must become public. Offer the four ways, as `auth_type`: `organization` (a repository of a GitHub organization connected to the Keboola organization, not of a personal account; the only way drafts and previews work), `none` (public), `password` (a username with a password or token) or `ssh_key` (an SSH key, with an SSH URL). A password, token or SSH key goes only through `kbagent data-app git-change` with `--git-username <user> --git-pat-stdin` (a hidden prompt; or `--git-pat-file`, `--git-pat-env`) or `--git-ssh-key-file`, `--dry-run` first, then `--deploy`: the secret stays on the user's computer and out of the chat. kbagent once: `curl -LsSf https://raw.githubusercontent.com/keboola/cli/main/install.sh | sh`, then `kbagent project add --alias <alias> --url https://connection.<stack> --token-stdin` with an admin Storage token. Never ask for a password, token or SSH key in the chat, never accept one there, and never pass one to the MCP tools. When the user pastes one anyway, don't use it: give the kbagent steps and tell them to revoke it, because it is now in the chat history.
2. **Check first.** Call `check_data_app_git_repository(configuration_id, target="external", repository, branch, auth_type)`. It changes nothing. Until it returns `can_change: true`, don't describe the switch, the deletion or the copy, also when a tool fails: then say what failed and offer to try again. It reports every blocker at once: `blockers` is a list of `reason`, `message` and `fix` (open drafts, not an admin, no GitHub connection, repository not covered by the Keboola GitHub App, host without a GitHub App, unreadable repository, missing branch). If `can_change` is false, tell the user only the blockers, their fixes and that nothing changed, and stop. The only next step you may name is "tell me when it is fixed and I'll check again". Say nothing about later steps (the copy, the deletion, the switch, the deploy), not even as a preview or a closing line, and keep any suggested next step on the blockers. This holds on every path, also after you declined a direct configuration edit. Check again after the user says a blocker is fixed. Run one check with the user's way; never run another check with a different `auth_type` on your own to get past a blocker. On the kbagent way you have no secret: check with `none`. That check still reports open drafts, admin rights and `source_repository_empty`, but it can't read a private repository or its branch. When `targetUnreachable` is the only blocker, don't relay it and go on: only the real `git-change` checks the repository and the branch. Its `--dry-run` only shows the request and checks nothing; the real call refuses and changes nothing when it can't read them. On a missing GitHub connection, you may name the other ways as one more fix: the app keeps working, the user's team develops it in GitHub, and drafts no longer work for it. When the check reports `source_repository_empty: true`, the Keboola-managed repository has no code, so don't ask for a copy. With `can_change: true`, tell the user its `message_for_user`; on the kbagent way, say it in your own words. An empty target repository is not a blocker. The check can't see whether the GitHub App has write access.
3. **Get the user's yes**, only when `can_change` is true. The move deletes the Keboola-managed repository, and its push tokens stop working at once. Drafts and previews then need a repository on `https://github.com/` with organization auth, deployed from `main`. With another way, also say once, as information: the user's team develops the app in GitHub; drafts can't be made for it without the GitHub connection.
4. **Close open drafts** (delete or publish them), if the check lists `openDrafts`. The change is refused while a draft exists.
5. **Copy the code into the GitHub repository** with all branches and tags; never say that one commit or only `main` is enough. Give the whole recipe at once, for a user with no clone: a read-only token for the Keboola-managed repository (`kbagent data-app git-credentials-create --project <alias> --app-id <id> --type http_token --permissions readOnly`, shown only in the user's terminal; if their project has it, the app page's **Deployment → Use your own Git repository** also creates one, "Copy code to another repository"; never a `readWrite` one for a copy), then `git clone --mirror <Keboola-managed repository URL> app-copy.git`, `cd app-copy.git`, `git push <GitHub URL> --all`, `git push <GitHub URL> --tags` and `git ls-remote <GitHub URL>`. For the Keboola-managed repository, git asks for a username and a password: any username works (for example `kai`), and the token is the password. For GitHub, the user signs in as usual. No token goes in a URL. The `keboola-git` skill has the details. The call checks that Keboola can read the repo and branch, but it can't tell whether the code is there.
6. **Switch:**

```python
change_data_app_git_repository(
    configuration_id="<id>",
    target="external",
    repository="https://github.com/acme/revenue-dashboard",
    branch="main",
    auth_type="organization",
)
```

   `target` is `managed` or `external`. `auth_type` is `organization`, `password`, `ssh_key` or `none`. The `password` type takes `username` and `password`, and `ssh_key` takes `ssh_key`. `entrypoint` is for Streamlit apps only. A field you leave out keeps its stored value.
7. **Deploy prod** (`deploy_data_app(action="deploy", ...)`, or `--deploy` on `git-change`) once the repository holds the app's code; never deploy from an empty repository: the build fails. Then tell the user that the Keboola-managed repository is deleted and its tokens stopped working.

**When something doesn't match** (an empty repository, a state you don't expect): tell the user in two or three sentences what you found and what you can't know, give the next step, and stop. Don't test Git protocols or repeat reads to find out more.

**Back to a Keboola-managed repository:** check and call with `target="managed"` and no `repository` or `auth_type`. Before the call, tell the user: it creates a new, empty Keboola-managed repository and copies no code, their GitHub repository stays as it is, and the app keeps running until the next deploy. Then push all branches and tags into the new repository and deploy: `git clone --mirror <GitHub URL> app-mirror`, then in `app-mirror` `git push <Keboola-managed repository URL> --all` and `--tags`. Whoever holds the clone pushes. When the user clones with their own GitHub sign-in (always for a password or SSH repository), the user also pushes, with a token from `kbagent data-app git-credentials-create --project <alias> --app-id <id> --type http_token --permissions readWrite`, shown only in their terminal; don't mint one in the chat for them. When you run git yourself (with organization auth, `create_python_js_data_app_git_credential` gives you a read token for the GitHub repository and, after the call, a push token for the new one), write each token only to the credential-helper file below. This recipe wins over the `keboola-git` push recipe, which keeps the token in a remote and pushes one branch. Never put a token in a command, a URL, a variable, an `echo`, `export`, `curl` or `sed` command, a mask or a reply, and never keep one in a remote: let git ask for it, or give git a credential helper that reads it from a file (`git -c credential.helper= -c 'credential.helper=!f(){ test "$1" = get && cat <file>; }; f' <command>`, the file holding `username=<user>` and `password=<token>` lines).

When the user wants to stay on the managed repo, push the code from GitHub into it instead (the `keboola-git` skill). That keeps drafts and previews.

**kbagent:**

```bash
kbagent data-app create --project P --name "Revenue Dashboard" --slug revenue-dashboard \
  --git-repo https://github.com/acme/revenue-dashboard --git-auth organization --git-branch main \
  --type python-js --wait
```

`create` deploys the app as part of the call, so don't run a separate `data-app deploy` after it. `--slug` is required. `--git-auth organization` excludes `--git-public`, `--git-username`, the `--git-pat-*` flags and `--use-managed-git-repo`.

To switch an existing app (on an external repo with a PAT or SSH key, or on the managed repo) to org auth, use `git-change` (`git-auth-set` works only for an app already on an external repo; it refuses a managed one). Don't use `config update`, `sync push` or a hand edit for it: they write the configuration directly. For an app on the managed repo, copy the code and close the drafts first. Example:

```bash
kbagent data-app git-change --project P --app-id N --git-repo https://github.com/acme/revenue-dashboard --git-branch main --git-auth organization --dry-run   # shows the request; checks nothing
kbagent data-app git-change --project P --app-id N --git-repo https://github.com/acme/revenue-dashboard --git-branch main --git-auth organization --deploy
```

`--git-auth` is `organization` or `none`. For a PAT, pass `--git-username` and one of `--git-pat-file`, `--git-pat-env` or `--git-pat-stdin`. For an SSH key, pass `--git-ssh-key-file` or `--git-ssh-key-stdin` alone: these replace `--git-auth`. `--managed` replaces `--git-repo` and moves an external app back to a new, empty managed repository; the code is not copied, so push it to the new repository (`git clone --mirror` the old one, then `git push <url> --all` and `git push <url> --tags`; use the token from `git-credentials-create --type http_token --permissions readWrite` as the password, with any username (for example `kai`); never put it in the URL; never `git push --mirror`) before you deploy. `--deploy` always deploys, also when nothing changed, so pass it only after the code is in place. `--yes` skips the confirmation. `--entrypoint` is for Streamlit apps only. Don't switch with `kbagent config update --merge`: the merge can't delete keys, so the old credentials stay next to `authType`, and the deploy fails. For an external app, `git-change` drops the old credentials in the same call.

`kbagent data-app validate-repo` never uses the organization connection. To validate an org-auth repo with it, use a PAT that can read the repo, or check the layout from a local clone.

**Streamlit:** `modify_streamlit_data_app` has no git mode, so the MCP path can't set up org auth for a Streamlit app. Use kbagent with `--type streamlit` in place of `--type python-js`. Everything else in the create snippet stays the same.

## Changing the code of an org-auth app

Through the MCP, an org-auth app on `main` takes the draft flow in [python-js-prod-and-drafts.md](python-js-prod-and-drafts.md): `create_python_js_data_app_git_credential` gives the push token, the draft serves your branch, and promote merges it into `main`. The customer's team sees the draft branches: name them after the change. Commits carry your own git identity, never the user's: the pull request description names who asked for the change. Never ask the user for a GitHub token.

Promote on such a repo:

1. `git fetch --prune origin`, merge `origin/main` into the draft branch and push it: the customer's team may have pushed since the draft started. On a conflict, abort the merge, tell the user what each side changed, and ask which to keep.
2. Push the draft branch to `main` as a fast-forward (`git push origin <branch>:main`). Never force it.
3. Refused by branch protection or a ruleset (`GH006`, `GH013`): open a pull request from the draft branch into `main` with the push token, which carries Pull requests: write (`POST https://api.github.com/repos/<owner>/<repo>/pulls`, `Authorization: Bearer <token>`). When GitHub refuses that too, give the user `https://github.com/<owner>/<repo>/compare/main...<branch>?expand=1` to open it themselves. Hand the user the link, keep the draft and its branch, and redeploy prod only once the pull request is merged.

Without the MCP (kbagent has no draft command), or for an app on another branch:

1. Validate and run the change locally ([dev-workflow.md](dev-workflow.md)).
2. Push it to the GitHub repo on the branch the app serves (or open a PR there and let the user merge it), with git access that is already set up locally. No such access? Describe the change, or hand over the changed files, and let the user push it.
3. Redeploy the prod app (`deploy_data_app(action="deploy", ...)` or `kbagent data-app deploy --wait`). The deploy locks the new commit.

## Errors and what to do

The **When** column says where each error shows up:

- **Create / rebind:** `modify_python_js_data_app`, `kbagent data-app create` or `git-auth-set`. On a refusal nothing is written.
- **Change repository:** `change_data_app_git_repository` or `kbagent data-app git-change`.
- **Deploy:** `deploy_data_app`, the deploy inside `kbagent data-app create --wait`, `deploy --wait`, or `kbagent data-app runs`.
- **Push token:** `create_python_js_data_app_git_credential`, before a draft or a promote.

| When | What the error says | What to tell the user |
|---|---|---|
| Deploy | No GitHub App is registered for the host (HTTP 412) | The stack has no GitHub App for this host. For a GHE host, the stack has to be configured for it first; until then use a PAT or the managed repo |
| Deploy | The organization is not connected, or the App is not installed on the GitHub account | A Keboola organization admin who owns the GitHub organization installs the Keboola GitHub App, then connects the GitHub organization, on `https://connection.<stack>/control/organizations/<org-id>?tab=github` (see Prerequisites) |
| Create / rebind | URL not `https://HOST/OWNER/REPO`, or (MCP only) a host other than `github.com` / `*.ghe.com`. kbagent doesn't check the host; a host the stack has no GitHub App for fails at deploy (the HTTP 412 row) | Use the `https://github.com/<org>/<repo>` form. Other hosts need a PAT or SSH key |
| Create / rebind | Org auth combined with credentials | Remove `username` / `#password` / `#sshKey` (`kbagent data-app git-change --git-auth organization` does it in one call) |
| Create / rebind | Rebind or `git-auth-set` refused on an app that is on a managed repo | To leave the managed repo, use `change_data_app_git_repository` or `kbagent data-app git-change` after the code is copied, or stay on the managed repo |
| Change repository | Refused because drafts are open (HTTP 409) | Delete or publish the drafts, then run the change again |
| Change repository | The repository or branch can't be read (HTTP 409) | Check the URL, the branch and the access. With organization auth, check the Prerequisites |
| Change repository | The app is busy (HTTP 409) | Another change, draft or deploy is running for this app. Wait a moment and try again |
| Deploy | `deploy_data_app(mode='dev')` refused | Expected for every app: deploy prod without `mode`, and preview a change in a draft (`create_python_js_data_app_draft`) |
| Push token | Write access is waiting for approval (HTTP 400 "not approved") | An owner of the GitHub organization approves the Keboola GitHub App's write access in the organization's GitHub Apps settings. No draft until then |
| Push token | Read-only role, or a broken organization connection (other HTTP 400) | A read-only role can't push: someone with a write role does it. For a broken connection, the Prerequisites again |
| Push token | The stack cannot issue push tokens (`supports_access_token: false` on an org-auth app, or HTTP 502/503) | No admin can fix it: tell the user to contact Keboola support, and don't retry in a loop. Until then, change the code through the customer's own process and redeploy prod |

## Side note: Custom Python and dbt use the same connection

The same organization connection serves private GitHub repos outside data apps. Custom Python (`kds-team.app-custom-python`) and dbt (`keboola.dbt-transformation`) use it when you set `authType: "organization"` in their git settings: dbt `parameters.git.authType`, and the `authType` field of Custom Python's git settings. In the UI it is shown as **Organization GitHub connection** / **Use the organization's GitHub App**. With the same prerequisites in place, they need no PAT either. Don't write `authorization.githubApp` into a configuration: the platform injects it at run time, and a value written there does nothing.
