#!/usr/bin/env python3
"""Semantic-layer helpers for the sl-toolkit plugin.

Standard library only. Run it from the user's project root:

    python3 <skill>/scripts/metastore.py <command> ...

With kbagent installed, the skill talks to the metastore through
`kbagent --json semantic-layer ...`; this script then only does local work:
`validate --file` and `bundle` (a model file → a `semantic-layer import`
file with each dataset's `fqn`), plus `schemas`, which reads column details
through the kbagent CLI. It never reads kbagent's config file.

Without kbagent, the metastore commands (whoami, models, show, validate
--model, create, create-model, update, delete, snapshot, push) call the
metastore directly with KBC_TOKEN + KBC_STACK_URL (or KBC_URL).

A dataset's `fqn` is always its table's warehouse location, built from the
owning bucket's Storage `backendPath` (linked buckets name the source
project), the same rule as kbagent's `sql_path`.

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
DIALECTS = ("Snowflake", "BigQuery")
PUSH_ATTEMPTS = 3


class MetastoreError(Exception):
    """An error the user can act on. exit_code 1 = input, 2 = API/environment."""

    def __init__(self, message: str, exit_code: int = 2, retryable: bool = False,
                 status: int | None = None) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.status = status  # HTTP status of a failed request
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


def resolve_credentials() -> tuple[str, str]:
    """Return (token, connection URL) from KBC_TOKEN + KBC_STACK_URL (or KBC_URL)."""
    token = os.environ.get("KBC_TOKEN", "")
    stack = os.environ.get("KBC_STACK_URL") or os.environ.get("KBC_URL", "")
    if not token or not stack:
        raise MetastoreError(
            "No credentials: set KBC_TOKEN and KBC_STACK_URL, or use "
            "`kbagent --json semantic-layer ...` when kbagent is installed.",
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
                                 retryable=e.code == 503, status=e.code) from None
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

    def table_fqn(self, table_id: str) -> str | None:
        """The table's warehouse location from Storage (None when Storage reports none)."""
        url = f"{self.stack}/v2/storage/tables/{urllib.parse.quote(table_id, safe='')}"
        try:
            table = self._request("GET", url)
        except MetastoreError as e:
            if e.status == 404:
                return None
            raise
        if not isinstance(table, dict) or not isinstance(table.get("bucket"), dict):
            return None
        bucket = table["bucket"]
        return table_sql_path(bucket.get("backend"), bucket.get("backendPath"),
                              bucket.get("databaseName"), table.get("name"))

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


def table_sql_path(backend: Any, backend_path: Any, database_name: Any, table_name: Any) -> str | None:
    """Quote a table's warehouse location the way its backend expects.

    Mirrors kbagent's `table_sql_path` (`storage table-detail` → `sql_path`):
    `backend_path` is the owning bucket's Storage backendPath, used verbatim, so
    a linked bucket resolves to the source project's database and schema.
    Snowflake: "DB"."SCHEMA"."TABLE"; BigQuery: `[project`.]`dataset`.`table`.
    None when the backend is neither, the path is too short, or an identifier
    contains the quote character.
    """
    if not isinstance(backend_path, list) or not all(isinstance(p, str) for p in backend_path):
        return None
    backend = backend.lower() if isinstance(backend, str) else ""
    if backend == "snowflake" and len(backend_path) >= 2:
        quote, segments = '"', [backend_path[0], backend_path[1], table_name]
    elif backend == "bigquery" and backend_path:
        quote, segments = "`", [backend_path[0], table_name]
        if database_name:
            segments.insert(0, database_name)
    else:
        return None
    if not all(isinstance(x, str) and x and quote not in x for x in segments):
        return None
    return ".".join(f"{quote}{x}{quote}" for x in segments)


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
    for d in model.get("datasets") or []:
        if not isinstance(d.get("tableId", ""), str):
            raise MetastoreError(f"Dataset {d.get('name')!r}: tableId must be a string", 1)
    for c in model.get("constraints") or []:
        if not isinstance(c.get("metrics") or [], list):
            raise MetastoreError(f"Constraint {c.get('name')!r}: metrics must be a list of names", 1)
    return model


def load_model(path: str) -> dict[str, Any]:
    """A model file (the /sl-build JSON) or a powerbi-to-sl output directory.

    The directory holds semantic-model.json and one folder per item type
    (semantic-dataset/, semantic-metric/, …) with one JSON object per file.
    Items keep their fields; a local `modelUUID` is dropped.
    """
    p = Path(path)
    if not p.is_dir():
        return check_model_shape(load_json_arg("@" + path))
    header = p / "semantic-model.json"
    model: dict[str, Any] = load_json_arg("@" + str(header)) if header.is_file() else {}
    if not isinstance(model, dict):
        raise MetastoreError(f"{header} must be a JSON object", 1)
    for type_, key in MODEL_KEYS.items():
        items = [load_json_arg("@" + str(f)) for f in sorted((p / type_).glob("*.json"))]
        model[key] = [{k: v for k, v in i.items() if k != "modelUUID"} if isinstance(i, dict) else i
                      for i in items]
    return check_model_shape(model)


def dataset_table_ids(model: dict[str, Any]) -> set[str]:
    """Table ids of the model's datasets (check_model_shape made them strings)."""
    return {d["tableId"] for d in model.get("datasets") or [] if d.get("tableId")}


def load_schemas(path: str) -> dict[str, Any]:
    schemas = load_json_arg("@" + path)
    if not isinstance(schemas, dict):
        raise MetastoreError("--schemas must be a JSON object keyed by tableId", 1)
    return schemas


def with_fqns(model: dict[str, Any], fqn_of: Any) -> list[dict[str, Any]]:
    """The model's datasets with `fqn` set from `fqn_of(tableId)`; refuses any table without one."""
    datasets = model.get("datasets") or []
    no_table = sorted(str(d.get("name")) for d in datasets if not d.get("tableId"))
    if no_table:
        raise MetastoreError(f"Datasets {no_table} have no tableId", 1)
    tids = sorted(dataset_table_ids(model))
    with ThreadPoolExecutor(max_workers=10) as ex:
        fqns = dict(zip(tids, ex.map(fqn_of, tids)))
    missing = sorted(t for t in tids if not (isinstance(fqns[t], str) and fqns[t]))
    if missing:
        raise MetastoreError(
            f"No warehouse location (fqn) for tables {missing}: check each tableId exists in "
            "Storage and its bucket has a backendPath (`schemas` needs kbagent 0.95+ for sql_path; "
            "every table missing at once can also mean a wrong stack URL).",
            1,
        )
    return [{**d, "fqn": fqns[d["tableId"]]} for d in datasets]


def resolve_dialect(declared: Any, datasets: list[dict[str, Any]]) -> str:
    """The model's sql_dialect: the one its tables' backend implies, which a declared one must match."""
    found = {"BigQuery" if d["fqn"].startswith("`") else "Snowflake" for d in datasets}
    if len(found) > 1:
        raise MetastoreError("The model's tables are on both Snowflake and BigQuery", 1)
    canonical = {d.lower(): d for d in DIALECTS}
    dialect = canonical.get(declared.lower(), declared) if isinstance(declared, str) else declared
    dialect = dialect or next(iter(found), "Snowflake")
    if dialect not in DIALECTS:
        raise MetastoreError(f"sql_dialect must be one of {DIALECTS}, got {dialect!r}", 1)
    if found and dialect not in found:
        raise MetastoreError(f"sql_dialect {dialect!r} does not match the tables' backend ({found.pop()})", 1)
    return dialect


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
        if not isinstance(c.get("rule"), str) or not c["rule"].strip():
            errors.append(f"CONSTRAINT RULE '{c.get('name')}': rule must be a non-empty string expression")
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


def cmd_whoami(client: Client, _args: argparse.Namespace) -> Any:
    return {"stack": client.stack, "metastore": client.metastore, "project_id": client.project_id()}


def cmd_models(client: Client, _args: argparse.Namespace) -> Any:
    return [{"id": m.get("id"), **attrs(m)} for m in client.get("semantic-model")]


def cmd_show(client: Client, args: argparse.Namespace) -> Any:
    return client.model(args.model, (args.type,) if args.type else ITEM_TYPES)


def cmd_validate(client: Client | None, args: argparse.Namespace) -> Any:
    if args.file:
        model = load_model(args.file)
    elif client and args.model:
        model = client.model(args.model)
    else:
        raise MetastoreError("validate needs --model UUID or --file MODEL.json", 1)
    schemas = None
    if args.schemas and Path(args.schemas).is_file():
        schemas = load_schemas(args.schemas)
    result = validate(model, schemas)
    result["schema_checks"] = schemas is not None
    if args.schemas and schemas is None:
        result["warnings"].append(f"--schemas file {args.schemas} not found; schema checks were skipped")
    if schemas is not None:
        missing = sorted(dataset_table_ids(model) - set(schemas))
        if missing:
            result["warnings"].append(f"no column details for {missing}; their schema checks were skipped")
    return result


def cmd_schemas(_client: Client | None, args: argparse.Namespace) -> Any:
    tables = set(args.tables)
    if args.file:
        tables |= dataset_table_ids(load_model(args.file))
    if not tables:
        raise MetastoreError("schemas needs table ids or --file with datasets", 1)
    schemas = kbagent_table_schemas(args.project, sorted(tables))
    if args.out:
        Path(args.out).write_text(json.dumps(schemas))
        return {"out": args.out, "tables": sorted(schemas), "missing": sorted(tables - set(schemas))}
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
        # The cascade rewrites metrics[], not the rule text that names the metric.
        "rules_to_update": {attrs(c).get("name"): attrs(c).get("rule") for c in cascade
                            if old_name in str(attrs(c).get("rule") or "")},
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


def cmd_bundle(_client: Client | None, args: argparse.Namespace) -> Any:
    """Write a `kbagent semantic-layer import` file; `fqn` comes from the schemas' `sql_path`."""
    model = load_model(args.file)
    schemas = load_schemas(args.schemas) if args.schemas else {}
    datasets = with_fqns(model, lambda tid: e.get("sql_path") if isinstance(e := schemas.get(tid), dict) else None)
    snapshot: dict[str, Any] = {"model": {"name": model.get("name"), "description": model.get("description"),
                                          "sql_dialect": resolve_dialect(model.get("sql_dialect"), datasets)}}
    for key in MODEL_KEYS.values():
        items = datasets if key == "datasets" else model.get(key) or []
        snapshot[key] = [{"attributes": i} for i in items]
    Path(args.out).write_text(json.dumps(snapshot, indent=2, ensure_ascii=False))
    return {"out": args.out, "model": snapshot["model"],
            "counts": {key: len(snapshot[key]) for key in MODEL_KEYS.values()}}


def cmd_push(client: Client, args: argparse.Namespace) -> Any:
    """Push a model file or directory: create the model (or use --model), then POST every item."""
    model = load_model(args.file)
    uuid = args.model
    declared = model.get("sql_dialect")
    if uuid:
        found = next((m for m in client.get("semantic-model") if m.get("id") == uuid), None)
        if found is None:
            raise MetastoreError(f"No semantic model {uuid}", 1)
        declared = attrs(found).get("sql_dialect")
    elif not (isinstance(model.get("name"), str) and model["name"].strip()):
        raise MetastoreError("The model needs a non-empty name (or pass --model UUID)", 1)
    # Every fqn is resolved, and checked against the dialect, before anything is written.
    model = {**model, "datasets": with_fqns(model, client.table_fqn)}
    dialect = resolve_dialect(declared, model["datasets"])
    if not uuid:
        uuid = create_model(client, model["name"], model.get("description"), dialect)
    report: dict[str, Any] = {"model": uuid, "results": {}}

    def post(type_: str, item: dict[str, Any]) -> dict[str, Any] | None:
        data = {**item, "modelUUID": uuid}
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
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("whoami", help="stack, metastore URL and project id")
    sub.add_parser("models", help="list semantic models")

    s = sub.add_parser("show", help="all items of a model")
    s.add_argument("--model", required=True)
    s.add_argument("--type", type=item_type, metavar="|".join(SHORT_TYPES))

    s = sub.add_parser("validate", help="validate a model (remote or a local file)")
    s.add_argument("--model")
    s.add_argument("--file", help="local model: /sl-build JSON file or powerbi-to-sl output directory")
    s.add_argument("--schemas", help="tableId → kbagent table-detail data, JSON file")

    s = sub.add_parser("schemas", help="column details and sql_path of tables via the kbagent CLI")
    s.add_argument("tables", nargs="*", help="table ids")
    s.add_argument("--file", help="also every dataset table of this model file or directory")
    s.add_argument("--project", required=True, help="kbagent project alias")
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

    s = sub.add_parser("bundle", help="model file or directory → `kbagent semantic-layer import` file")
    s.add_argument("--file", required=True, help="/sl-build JSON file or powerbi-to-sl output directory")
    s.add_argument("--schemas", help="output of `schemas --out` for the model's tables (needed for datasets)")
    s.add_argument("--out", required=True, help="where to write the import file")

    s = sub.add_parser("push", help="push a model file or directory (without kbagent)")
    s.add_argument("--file", required=True, help="/sl-build JSON file or powerbi-to-sl output directory")
    s.add_argument("--model", help="existing model UUID to add the items to")
    return p


COMMANDS = {
    "whoami": cmd_whoami, "models": cmd_models, "show": cmd_show,
    "validate": cmd_validate, "schemas": cmd_schemas, "create": cmd_create, "create-model": cmd_create_model,
    "update": cmd_update, "delete": cmd_delete, "snapshot": cmd_snapshot, "push": cmd_push,
    "bundle": cmd_bundle,
}
NO_CREDENTIALS = {"schemas", "bundle"}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = None
        local_validate = args.command == "validate" and args.file
        if args.command not in NO_CREDENTIALS and not local_validate:
            client = Client(*resolve_credentials())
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
