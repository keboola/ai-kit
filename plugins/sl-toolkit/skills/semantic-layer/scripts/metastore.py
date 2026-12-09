#!/usr/bin/env python3
"""Keboola metastore (semantic layer) client for the sl-toolkit plugin.

Standard library only. Run it from the user's project root:

    python3 <skill>/scripts/metastore.py [--project ALIAS] <command> ...

Credentials, first match wins:
  1. --project ALIAS: a project registered in kbagent (`kbagent --json project list`).
  2. KBC_TOKEN + KBC_STACK_URL (or KBC_URL) environment variables.

Commands print JSON on stdout. Errors go to stderr: exit 1 for a usage or
input error, 2 for an API or environment error (also when `update` or `push`
finished with some items failed; the JSON lists them). `validate` exits 3 when
the model has errors.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

API = "/api/v1/repository"
# Keys of a model file (the /sl-build model JSON) per item type.
MODEL_KEYS = {
    "semantic-dataset": "datasets",
    "semantic-metric": "metrics",
    "semantic-relationship": "relationships",
    "semantic-glossary": "glossary",
    "semantic-constraint": "constraints",
}
ITEM_TYPES = tuple(MODEL_KEYS)
ALL_TYPES = ("semantic-model",) + ITEM_TYPES
SEVERITY_SUFFIXES = ("_critical", "_warning", "_healthy", "_review")
SESSION_TOKEN_PREFIX = "kbc-session://"
DIALECTS = ("Snowflake", "BigQuery")
PUSH_ATTEMPTS = 3


class MetastoreError(Exception):
    """An error the user can act on. exit_code 1 = input, 2 = API/environment."""

    def __init__(self, message: str, exit_code: int = 2, retryable: bool = False) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        # True only when the request surely did not take effect (no connection, or
        # 503 Service Unavailable), so repeating it cannot create a duplicate. 502/504
        # are not retried: the metastore may have created the item behind the gateway.
        self.retryable = retryable


# ---- URLs -----------------------------------------------------------------


def stack_host(stack_url: Any) -> str:
    """Return the `connection.…` host of a stack URL, with or without scheme."""
    if not isinstance(stack_url, str) or not stack_url.strip():
        raise MetastoreError(f"Stack URL must be a non-empty string, got {stack_url!r}", 1)
    raw = stack_url.strip()
    if "://" not in raw:
        raw = "https://" + raw
    host = (urllib.parse.urlparse(raw).hostname or "").lower()
    if not host.startswith("connection.") or host == "connection.":
        raise MetastoreError(
            f"Cannot derive the metastore from {stack_url!r}: expected a Keboola "
            "connection host such as connection.keboola.com or "
            "connection.europe-west3.gcp.keboola.com",
            1,
        )
    return host


def connection_url(stack_url: Any) -> str:
    return f"https://{stack_host(stack_url)}"


def metastore_url(stack_url: Any) -> str:
    """connection.<rest> → https://metastore.<rest>, for every cloud.

    AWS stacks have no cloud segment (connection.keboola.com,
    connection.eu-central-1.keboola.com), so the region is never parsed out:
    only the `connection.` prefix is swapped.
    """
    return "https://metastore." + stack_host(stack_url)[len("connection.") :]


# ---- Credentials -----------------------------------------------------------


def kbagent_config_path(cwd: Path | None = None) -> Path:
    """Locate kbagent's config.json in the order kbagent itself uses."""
    env_dir = os.environ.get("KBAGENT_CONFIG_DIR")
    if env_dir:
        return Path(env_dir) / "config.json"
    home = Path.home().resolve()
    current = (cwd or Path.cwd()).resolve()
    while True:
        candidate = current / ".kbagent" / "config.json"
        if candidate.is_file():
            return candidate
        if current in (home, current.parent):
            break
        current = current.parent
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    return base / "keboola-agent-cli" / "config.json"


def kbagent_json(*args: str, timeout: int = 120) -> Any:
    """`kbagent --json ARGS`, returning the `data` of its envelope."""
    try:
        r = subprocess.run(["kbagent", "--json", *args], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise MetastoreError("kbagent is not installed; set KBC_TOKEN and KBC_STACK_URL instead") from None
    except subprocess.TimeoutExpired:
        raise MetastoreError(f"`kbagent {' '.join(args[:2])}` timed out after {timeout}s") from None
    try:
        data = json.loads(r.stdout).get("data")
    except (json.JSONDecodeError, AttributeError):
        data = None
    if r.returncode != 0 or data is None:
        raise MetastoreError(f"`kbagent {' '.join(args[:2])}` failed: {(r.stderr or r.stdout).strip()[:300]}")
    return data


def kbagent_projects() -> list[dict[str, Any]]:
    """Projects registered in kbagent, via its CLI (tokens masked)."""
    data = kbagent_json("project", "list", timeout=60)
    if not isinstance(data, list):
        raise MetastoreError("`kbagent project list` returned no project list")
    return data


def resolve_credentials(project: str | None) -> tuple[str, str]:
    """Return (token, connection URL)."""
    if project:
        path = kbagent_config_path()
        try:
            projects = json.loads(path.read_text()).get("projects") or {}
        except (OSError, json.JSONDecodeError, AttributeError) as e:
            raise MetastoreError(f"Cannot read kbagent config at {path}: {e}") from None
        if not isinstance(projects, dict):
            raise MetastoreError(f"kbagent config at {path} has no project map")
        entry = projects.get(project)
        if not isinstance(entry, dict):
            raise MetastoreError(
                f"Project alias {project!r} is not in {path}. Known: {sorted(projects)}", 1
            )
        token, stack = entry.get("token"), entry.get("stack_url")
        if not isinstance(token, str) or not token:
            raise MetastoreError(f"Project {project!r} has no token in {path}")
        if token.startswith(SESSION_TOKEN_PREFIX):
            raise MetastoreError(
                f"Project {project!r} uses a browser-login session, which this script cannot "
                "use. Set KBC_TOKEN and KBC_STACK_URL to a Storage API token instead."
            )
        return token, connection_url(stack)
    token = os.environ.get("KBC_TOKEN", "")
    stack = os.environ.get("KBC_STACK_URL") or os.environ.get("KBC_URL", "")
    if not token or not stack:
        raise MetastoreError(
            "No credentials: pass --project ALIAS (a kbagent project) or set "
            "KBC_TOKEN and KBC_STACK_URL.",
            1,
        )
    return token, connection_url(stack)


# ---- HTTP -------------------------------------------------------------------


class Client:
    def __init__(self, token: str, stack_url: str) -> None:
        self.token = token
        self.stack = connection_url(stack_url)
        self.metastore = metastore_url(stack_url)

    def _request(self, method: str, url: str, body: Any = None, timeout: int = 30) -> Any:
        headers = {"X-StorageAPI-Token": self.token}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = urllib.request.Request(url, data, headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            raise MetastoreError(f"{method} {url} → {e.code}: {detail}",
                                 retryable=e.code == 503) from None
        except urllib.error.URLError as e:
            # Only DNS failures and refused connections surely happened before the request was sent.
            raise MetastoreError(f"{method} {url} failed: {e.reason}",
                                 retryable=isinstance(e.reason, (socket.gaierror, ConnectionRefusedError))) from None
        except (TimeoutError, OSError) as e:
            raise MetastoreError(f"{method} {url} failed: {e}") from None
        try:
            return json.loads(raw) if raw else None
        except json.JSONDecodeError:
            raise MetastoreError(f"{method} {url} returned non-JSON: {raw[:200]!r}") from None

    def _data(self, method: str, url: str, body: Any) -> dict[str, Any]:
        resp = self._request(method, url, body)
        if not isinstance(resp, dict) or not isinstance(resp.get("data"), dict):
            raise MetastoreError(f"{method} {url} returned no data object: {str(resp)[:200]}")
        return resp["data"]

    def get(self, type_: str) -> list[dict[str, Any]]:
        return (self._request("GET", f"{self.metastore}{API}/{type_}") or {}).get("data") or []

    def post(self, type_: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._data("POST", f"{self.metastore}{API}/{type_}", body)

    def patch(self, type_: str, item_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._data("PATCH", f"{self.metastore}{API}/{type_}/{item_id}", body)

    def delete(self, type_: str, item_id: str) -> None:
        self._request("DELETE", f"{self.metastore}{API}/{type_}/{item_id}")

    def project_id(self) -> int:
        verify = self._request("GET", f"{self.stack}/v2/storage/tokens/verify")
        try:
            return int(verify["owner"]["id"])
        except (KeyError, TypeError, ValueError):
            raise MetastoreError("Token verify response has no owner.id") from None

    def items(self, type_: str, model_uuid: str) -> list[dict[str, Any]]:
        """Items of one model. The ?modelId query parameter is unreliable, so filter here."""
        return [i for i in self.get(type_) if attrs(i).get("modelUUID") == model_uuid]

    def model(self, model_uuid: str, types: tuple[str, ...] = ITEM_TYPES) -> dict[str, list[dict[str, Any]]]:
        """Items of a model in the /sl-build file shape ({"datasets": [...], ...}),
        each item its attributes plus `id`; types fetched in parallel."""

        def fetch(t: str) -> tuple[str, list[dict[str, Any]]]:
            return MODEL_KEYS[t], [{**attrs(i), "id": i.get("id")} for i in self.items(t, model_uuid)]

        with ThreadPoolExecutor(max_workers=len(types)) as ex:
            return dict(ex.map(fetch, types))


# ---- Pure helpers -----------------------------------------------------------


def db_name(project_id: int) -> str:
    """Snowflake database of a project. Never bare KEBOOLA."""
    return f"KEBOOLA_{project_id}"


def fqn(table_id: str, db: str) -> str:
    """out.c-gold.FACT → "DB"."out.c-gold"."FACT" (split on the last dot only)."""
    schema, _, table = table_id.rpartition(".")
    return f'"{db}"."{schema}"."{table}"'


def code_metric(name: str) -> str:
    """The CODE_METRIC key downstream pipelines derive from a metric name."""
    return re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


def envelope(name: str, data: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "data": data, "branch": "main", "schemaVersion": "1.0.0", "scope": "project"}


def attrs(item: dict[str, Any]) -> dict[str, Any]:
    return item.get("attributes") or {}


def item_name(item: dict[str, Any]) -> str:
    return item.get("name") or item.get("term") or ""


def check_model_shape(model: Any) -> dict[str, list[dict[str, Any]]]:
    """Refuse a model file that is not {key: [object, …]} with list-valued constraint metrics."""
    if not isinstance(model, dict):
        raise MetastoreError("A model must be a JSON object with datasets, metrics, … lists", 1)
    for key in MODEL_KEYS.values():
        items = model.get(key) or []
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise MetastoreError(f"Model key {key!r} must be a list of objects", 1)
    for c in model.get("constraints") or []:
        if not isinstance(c.get("metrics") or [], list):
            raise MetastoreError(f"Constraint {c.get('name')!r}: metrics must be a list of names", 1)
    return model


def validate(model: dict[str, list[dict[str, Any]]],
             schemas: dict[str, dict[str, Any]] | None = None) -> dict[str, list[str]]:
    """Check a model against the rules in SKILL.md.

    `model` uses the /sl-build keys (datasets, metrics, relationships, glossary,
    constraints). `schemas` maps tableId → {"columns": [...], "column_details":
    [{"name", "type"}]} (kbagent `storage table-detail` data); when given, the
    phantom-field and type checks run too.
    """
    datasets = model.get("datasets") or []
    metrics = model.get("metrics") or []
    relationships = model.get("relationships") or []
    glossary = model.get("glossary") or []
    constraints = model.get("constraints") or []
    errors: list[str] = []
    warnings: list[str] = []

    for section, key, items in (("datasets", "name", datasets), ("metrics", "name", metrics),
                                ("relationships", "name", relationships), ("glossary", "term", glossary)):
        counts = Counter(i.get(key) for i in items)
        dups = sorted(n for n, c in counts.items() if n is not None and c > 1)
        if dups:
            errors.append(f"DUPLICATES in {section}: {dups}")

    all_tids = {d.get("tableId") for d in datasets}
    metric_names = {m.get("name") for m in metrics}
    cols = {tid: set(s.get("columns") or []) for tid, s in (schemas or {}).items()}
    types = {tid: {c.get("name"): c.get("type", "") for c in s.get("column_details") or []}
             for tid, s in (schemas or {}).items()}

    for r in relationships:
        for side in ("from", "to"):
            tid = r.get(side)
            if tid and tid not in all_tids:
                errors.append(f"DANGLING REL {r.get('name')}.{side}={tid}")
        for table, col in re.findall(r'"([^"]+)"\."([^"]+)"', r.get("on") or ""):
            tid = next((t for t in all_tids if t and t.rsplit(".", 1)[-1] == table), None)
            if tid in cols and cols[tid] and col not in cols[tid]:
                errors.append(f"REL PHANTOM {r.get('name')} col={table}.{col}")

    for m in metrics:
        sql, tid = m.get("sql") or "", m.get("dataset")
        if tid and tid not in all_tids:
            errors.append(f"DANGLING METRIC '{m.get('name')}' dataset={tid}")
        if re.search(r"SUM\([^)]*PCT[^)]*\)", sql, re.IGNORECASE):
            errors.append(f"SUM ON PCT '{m.get('name')}'")
        actual = cols.get(tid) or set()
        for col in re.findall(r'"[^"]+"\."([^"]+)"', sql):
            if actual and col not in actual:
                errors.append(f"METRIC PHANTOM '{m.get('name')}' col={col}")
        for col in re.findall(r'\b(?:SUM|AVG)\s*\(\s*"[^"]+"\."([^"]+)"\s*\)', sql, re.IGNORECASE):
            if (types.get(tid) or {}).get(col) == "STRING":
                errors.append(f"AGG ON STRING '{m.get('name')}' col={col}")

    for d in datasets:
        actual = cols.get(d.get("tableId")) or set()
        sf_types = types.get(d.get("tableId")) or {}
        for f in d.get("fields") or []:
            if actual and f.get("name") not in actual:
                errors.append(f"PHANTOM FIELD {d.get('name')}.{f.get('name')}")
            if sf_types.get(f.get("name")) == "STRING" and f.get("type") not in ("string", "json"):
                warnings.append(f"TYPE MISMATCH {d.get('name')}.{f.get('name')}: "
                                f"declared {f.get('type')} but Snowflake STRING")

    for c in constraints:
        for mn in c.get("metrics") or []:
            if mn not in metric_names:
                errors.append(f"CONSTRAINT ORPHAN '{c.get('name')}' → '{mn}' not in model")
        if not str(c.get("name", "")).lower().endswith(SEVERITY_SUFFIXES):
            warnings.append(f"constraint '{c.get('name')}' has no _critical/_warning/_healthy/_review suffix")

    return {"errors": sorted(set(errors)), "warnings": sorted(set(warnings))}


def kbagent_table_schemas(project: str, table_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Column details per table via `kbagent storage table-detail`."""

    def fetch(tid: str) -> tuple[str, Any]:
        try:
            return tid, kbagent_json("storage", "table-detail", "--project", project, "--table-id", tid)
        except MetastoreError as e:
            print(f"warning: {tid}: {e}", file=sys.stderr)
            return tid, None

    with ThreadPoolExecutor(max_workers=10) as ex:
        return {tid: d for tid, d in ex.map(fetch, table_ids) if isinstance(d, dict)}


# ---- Commands ---------------------------------------------------------------


def load_json_arg(value: str) -> Any:
    """A JSON literal, or @path to a JSON file."""
    try:
        if value.startswith("@"):
            return json.loads(Path(value[1:]).read_text())
        return json.loads(value)
    except (OSError, json.JSONDecodeError) as e:
        raise MetastoreError(f"Invalid JSON argument {value[:80]!r}: {e}", 1) from None


def find_item(client: Client, type_: str, model_uuid: str, ref: str) -> dict[str, Any]:
    """An item of the model by id, or by name/term (case-insensitive)."""
    items = client.items(type_, model_uuid)
    for i in items:
        a = attrs(i)
        if i.get("id") == ref or item_name(a).lower() == ref.lower():
            return i
    names = sorted(item_name(attrs(i)) for i in items)
    raise MetastoreError(f"No {type_} {ref!r} in model {model_uuid}. Available: {names}", 1)


def constraints_referencing(client: Client, model_uuid: str, metric_name: str) -> list[dict[str, Any]]:
    return [c for c in client.items("semantic-constraint", model_uuid)
            if metric_name in (attrs(c).get("metrics") or [])]


def cmd_projects(_client: Client | None, _args: argparse.Namespace) -> Any:
    return [{k: p.get(k) for k in ("alias", "project_name", "project_id", "stack_url", "auth_mode", "is_default")}
            for p in kbagent_projects()]


def cmd_whoami(client: Client, _args: argparse.Namespace) -> Any:
    pid = client.project_id()
    return {"stack": client.stack, "metastore": client.metastore, "project_id": pid, "db": db_name(pid)}


def cmd_models(client: Client, _args: argparse.Namespace) -> Any:
    return [{"id": m.get("id"), **attrs(m)} for m in client.get("semantic-model")]


def cmd_show(client: Client, args: argparse.Namespace) -> Any:
    return client.model(args.model, (args.type,) if args.type else ITEM_TYPES)


def cmd_validate(client: Client | None, args: argparse.Namespace) -> Any:
    if args.file:
        model = check_model_shape(load_json_arg("@" + args.file))
    elif client and args.model:
        model = client.model(args.model)
    else:
        raise MetastoreError("validate needs --model UUID or --file MODEL.json", 1)
    schemas = None
    if args.schemas and Path(args.schemas).is_file():
        schemas = load_json_arg("@" + args.schemas)
        if not isinstance(schemas, dict):
            raise MetastoreError("--schemas must be a JSON object keyed by tableId", 1)
    if args.deep:
        if not args.project:
            raise MetastoreError("--deep needs --project (kbagent alias)", 1)
        tids = sorted({d.get("tableId") for d in model.get("datasets") or [] if d.get("tableId")})
        schemas = kbagent_table_schemas(args.project, tids)
    result = validate(model, schemas)
    result["schema_checks"] = schemas is not None
    if schemas is not None:
        missing = sorted({d.get("tableId") for d in model.get("datasets") or []} - set(schemas) - {None})
        if missing:
            result["warnings"].append(f"no column details for {missing}; their schema checks were skipped")
    return result


def cmd_schemas(_client: Client | None, args: argparse.Namespace) -> Any:
    if not args.project:
        raise MetastoreError("schemas needs --project (kbagent alias)", 1)
    schemas = kbagent_table_schemas(args.project, sorted(set(args.tables)))
    if args.out:
        Path(args.out).write_text(json.dumps(schemas))
        return {"out": args.out, "tables": sorted(schemas), "missing": sorted(set(args.tables) - set(schemas))}
    return schemas


def cmd_create(client: Client, args: argparse.Namespace) -> Any:
    item = load_json_arg(args.data)
    if not isinstance(item, dict):
        raise MetastoreError("--data must be a JSON object", 1)
    type_ = args.type
    if type_ == "semantic-constraint":
        known = {attrs(m).get("name") for m in client.items("semantic-metric", args.model)}
        missing = [m for m in item.get("metrics") or [] if m not in known]
        if missing:
            raise MetastoreError(f"Constraint references metrics not in the model: {missing}", 1)
    created = client.post(type_, envelope(item_name(item), {**item, "modelUUID": args.model}))
    return {"created": created.get("id"), "type": type_}


def create_model(client: Client, name: str, description: str | None, dialect: str) -> str:
    data = {"name": name, "description": description or "", "sql_dialect": dialect}
    return client.post("semantic-model", envelope(name, data)).get("id")


def cmd_create_model(client: Client, args: argparse.Namespace) -> Any:
    return {"created": create_model(client, args.name, args.description, args.dialect)}


def cmd_update(client: Client, args: argparse.Namespace) -> Any:
    """PATCH in place; a metric rename also updates the constraints that name it."""
    changes = load_json_arg(args.data)
    if not isinstance(changes, dict) or not changes:
        raise MetastoreError("--data must be a non-empty JSON object of changed fields", 1)
    type_ = args.type
    target = find_item(client, type_, args.model, args.item)
    old_name = item_name(attrs(target))
    new_name = changes.get("name") or changes.get("term") or old_name
    renamed = new_name != old_name
    metric_rename = renamed and type_ == "semantic-metric"
    cascade = constraints_referencing(client, args.model, old_name) if metric_rename else []
    plan = {
        "type": type_, "id": target.get("id"), "name": old_name, "changes": changes,
        "before": {k: attrs(target).get(k) for k in changes},
        "constraints_to_update": [attrs(c).get("name") for c in cascade],
    }
    if metric_rename and any(item_name(attrs(m)) == new_name for m in client.items(type_, args.model)):
        raise MetastoreError(f"A metric named {new_name!r} already exists in the model", 1)
    if type_ == "semantic-constraint" and "metrics" in changes:
        if not isinstance(changes["metrics"], list):
            raise MetastoreError("metrics must be a list of metric names", 1)
        known = {item_name(attrs(m)) for m in client.items("semantic-metric", args.model)}
        missing = [m for m in changes["metrics"] if m not in known]
        if missing:
            raise MetastoreError(f"Constraint references metrics not in the model: {missing}", 1)
    if metric_rename:
        plan["code_metric"] = {"from": code_metric(old_name), "to": code_metric(new_name)}
    if args.dry_run:
        return {"dry_run": True, **plan}
    body: dict[str, Any] = {"data": changes}
    if renamed:
        body["name"] = new_name  # keeps the metastore's meta.name in sync
    updated = client.patch(type_, target["id"], body)
    done, failed = [], []
    for c in cascade:
        metrics = [new_name if m == old_name else m for m in attrs(c).get("metrics") or []]
        try:
            client.patch("semantic-constraint", c["id"], {"data": {"metrics": metrics}})
            done.append(attrs(c).get("name"))
        except MetastoreError as e:
            failed.append({"name": attrs(c).get("name"), "error": str(e)})
    return {**plan, "revision": (updated.get("meta") or {}).get("revision"),
            "constraints_updated": done, "constraints_failed": failed}


def cmd_delete(client: Client, args: argparse.Namespace) -> Any:
    type_ = args.type
    target = find_item(client, type_, args.model, args.item)
    name = item_name(attrs(target))
    refs = []
    if type_ == "semantic-metric":
        refs = [attrs(c).get("name") for c in constraints_referencing(client, args.model, name)]
    plan = {"type": type_, "id": target.get("id"), "name": name, "referenced_by_constraints": refs}
    if args.dry_run:
        return {"dry_run": True, **plan}
    client.delete(type_, target["id"])
    return {"deleted": True, **plan}


def cmd_snapshot(client: Client, args: argparse.Namespace) -> Any:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    with ThreadPoolExecutor(max_workers=len(ALL_TYPES)) as ex:
        for t, items in zip(ALL_TYPES, ex.map(client.get, ALL_TYPES)):
            (out / f"{t}.json").write_text(json.dumps(items, indent=2))
            written[t] = len(items)
    return {"dir": str(out), "items": written}


def cmd_push(client: Client, args: argparse.Namespace) -> Any:
    """Push a /sl-build model file: create the model (or use --model), then POST every item."""
    model = check_model_shape(load_json_arg("@" + args.file))
    db = db_name(client.project_id())
    uuid = args.model
    if not uuid and not (isinstance(model.get("name"), str) and model["name"].strip()):
        raise MetastoreError("The model file needs a non-empty name (or pass --model UUID)", 1)
    if uuid:
        found = next((m for m in client.get("semantic-model") if m.get("id") == uuid), None)
        if found is None:
            raise MetastoreError(f"No semantic model {uuid}", 1)
        if attrs(found).get("sql_dialect") != "Snowflake":
            raise MetastoreError("push writes Snowflake FQNs; this model is not Snowflake (UT-6676)", 1)
    else:
        # Snowflake only: fqn() builds the Snowflake form; BigQuery needs the table's
        # backendPath (UT-6676).
        uuid = create_model(client, model.get("name"), model.get("description"), "Snowflake")
    report: dict[str, Any] = {"model": uuid, "db": db, "results": {}}
    def post(type_: str, item: dict[str, Any]) -> dict[str, Any] | None:
        data = {**item, "modelUUID": uuid}
        if type_ == "semantic-dataset" and item.get("tableId"):
            data["fqn"] = fqn(item["tableId"], db)
        for attempt in range(PUSH_ATTEMPTS):
            try:
                client.post(type_, envelope(item_name(item), data))
                return None
            except MetastoreError as e:
                if not e.retryable or attempt == PUSH_ATTEMPTS - 1:
                    return {"name": item_name(item), "error": str(e)}
                time.sleep(1 + attempt)
        return None

    # Types in dependency order (datasets before the items that point at them);
    # items of one type in parallel.
    with ThreadPoolExecutor(max_workers=8) as ex:
        for type_, key in MODEL_KEYS.items():
            items = model.get(key) or []
            failed = [f for f in ex.map(post, [type_] * len(items), items) if f]
            report["results"][type_] = {"ok": len(items) - len(failed), "failed": failed}
    return report


# ---- CLI --------------------------------------------------------------------

SHORT_TYPES = [t.removeprefix("semantic-") for t in ITEM_TYPES]


def item_type(short: str) -> str:
    """argparse type: `metric` → `semantic-metric`."""
    if short not in SHORT_TYPES:
        raise argparse.ArgumentTypeError(f"choose from {', '.join(SHORT_TYPES)}")
    return f"semantic-{short}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--project", help="kbagent project alias (else KBC_TOKEN + KBC_STACK_URL)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("projects", help="list kbagent projects")
    sub.add_parser("whoami", help="stack, metastore URL, project id and Snowflake DB")
    sub.add_parser("models", help="list semantic models")

    s = sub.add_parser("show", help="all items of a model")
    s.add_argument("--model", required=True)
    s.add_argument("--type", type=item_type, metavar="|".join(SHORT_TYPES))

    s = sub.add_parser("validate", help="validate a model (remote or a local file)")
    s.add_argument("--model")
    s.add_argument("--file", help="local model JSON (/sl-build format)")
    s.add_argument("--schemas", help="tableId → kbagent table-detail data, JSON file")
    s.add_argument("--deep", action="store_true", help="fetch table schemas with kbagent (needs --project)")

    s = sub.add_parser("schemas", help="column details of tables via kbagent (needs --project)")
    s.add_argument("tables", nargs="+", help="table ids")
    s.add_argument("--out", help="write the JSON here (the --schemas input of validate)")

    s = sub.add_parser("create", help="POST one item")
    s.add_argument("type", type=item_type, metavar="|".join(SHORT_TYPES))
    s.add_argument("--model", required=True)
    s.add_argument("--data", required=True, help="item JSON or @file")

    s = sub.add_parser("create-model", help="POST a semantic model")
    s.add_argument("--name", required=True)
    s.add_argument("--description")
    s.add_argument("--dialect", choices=DIALECTS, required=True)

    for name, help_ in (("update", "PATCH one item in place"), ("delete", "DELETE one item")):
        s = sub.add_parser(name, help=help_)
        s.add_argument("type", type=item_type, metavar="|".join(SHORT_TYPES))
        s.add_argument("item", help="item id or name/term")
        s.add_argument("--model", required=True)
        if name == "update":
            s.add_argument("--data", required=True, help="changed fields JSON or @file")
        s.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")

    s = sub.add_parser("snapshot", help="save every item of every type to a directory")
    s.add_argument("--out", required=True)

    s = sub.add_parser("push", help="push a /sl-build model file (Snowflake models only)")
    s.add_argument("--file", required=True)
    s.add_argument("--model", help="existing Snowflake model UUID to add the items to")
    return p


COMMANDS = {
    "projects": cmd_projects, "whoami": cmd_whoami, "models": cmd_models, "show": cmd_show,
    "validate": cmd_validate, "schemas": cmd_schemas, "create": cmd_create, "create-model": cmd_create_model,
    "update": cmd_update, "delete": cmd_delete, "snapshot": cmd_snapshot, "push": cmd_push,
}
NO_CREDENTIALS = {"projects", "schemas"}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = None
        local_validate = args.command == "validate" and args.file
        if args.command not in NO_CREDENTIALS and not local_validate:
            client = Client(*resolve_credentials(args.project))
        result = COMMANDS[args.command](client, args)
    except MetastoreError as e:
        print(f"error: {e}", file=sys.stderr)
        return e.exit_code
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    if args.command == "validate" and result["errors"]:
        return 3
    partial = result.get("constraints_failed") if isinstance(result, dict) else None
    if args.command == "push":
        partial = any(r["failed"] for r in result["results"].values())
    return 2 if partial else 0


if __name__ == "__main__":
    sys.exit(main())
