"""Unit tests for skills/semantic-layer/scripts/metastore.py (no network)."""
import email.message
import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

import metastore as ms
import pytest

# ---- URL → metastore -------------------------------------------------------

@pytest.mark.parametrize("stack, expected", [
    # AWS stacks have no cloud segment; they used to fall back to us-east4.gcp.
    ("connection.keboola.com", "https://metastore.keboola.com"),
    ("connection.eu-central-1.keboola.com", "https://metastore.eu-central-1.keboola.com"),
    ("connection.north-europe.azure.keboola.com", "https://metastore.north-europe.azure.keboola.com"),
    ("connection.us-east4.gcp.keboola.com", "https://metastore.us-east4.gcp.keboola.com"),
    ("https://connection.europe-west3.gcp.keboola.com/", "https://metastore.europe-west3.gcp.keboola.com"),
    ("HTTPS://Connection.Keboola.com/admin/projects/1", "https://metastore.keboola.com"),
])
def test_metastore_url(stack, expected):
    assert ms.metastore_url(stack) == expected


@pytest.mark.parametrize("bad", [
    "", "   ", "keboola.com", "https://metastore.keboola.com", "queue.eu-central-1.keboola.com",
    "connection.", None, 42, ["connection.keboola.com"], {"url": "connection.keboola.com"},
])
def test_metastore_url_fails_loudly(bad):
    with pytest.raises(ms.MetastoreError):
        ms.metastore_url(bad)


def test_connection_url_normalizes():
    assert ms.connection_url("connection.keboola.com/") == "https://connection.keboola.com"


# ---- credentials -----------------------------------------------------------

def test_env_credentials(monkeypatch):
    monkeypatch.setenv("KBC_TOKEN", "123-abc")
    monkeypatch.setenv("KBC_STACK_URL", "connection.eu-central-1.keboola.com")
    assert ms.resolve_credentials(None) == ("123-abc", "https://connection.eu-central-1.keboola.com")


def test_kbc_url_fallback(monkeypatch):
    monkeypatch.setenv("KBC_TOKEN", "t")
    monkeypatch.delenv("KBC_STACK_URL", raising=False)
    monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
    assert ms.resolve_credentials(None)[1] == "https://connection.keboola.com"


def test_missing_credentials(monkeypatch):
    for k in ("KBC_TOKEN", "KBC_STACK_URL", "KBC_URL"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(ms.MetastoreError, match="No credentials"):
        ms.resolve_credentials(None)


def _kbagent_config(tmp_path, monkeypatch, projects):
    (tmp_path / "config.json").write_text(json.dumps({"projects": projects}))
    monkeypatch.setenv("KBAGENT_CONFIG_DIR", str(tmp_path))


def test_kbagent_project(tmp_path, monkeypatch):
    _kbagent_config(tmp_path, monkeypatch, {"prod": {"token": "9-x", "stack_url": "https://connection.keboola.com"}})
    assert ms.resolve_credentials("prod") == ("9-x", "https://connection.keboola.com")


def test_kbagent_unknown_alias(tmp_path, monkeypatch):
    _kbagent_config(tmp_path, monkeypatch, {"prod": {"token": "9-x", "stack_url": "connection.keboola.com"}})
    with pytest.raises(ms.MetastoreError, match="prod"):
        ms.resolve_credentials("dev")


def test_kbagent_session_token_refused(tmp_path, monkeypatch):
    _kbagent_config(tmp_path, monkeypatch,
                    {"p": {"token": "kbc-session://42", "stack_url": "connection.keboola.com"}})
    with pytest.raises(ms.MetastoreError, match="browser-login"):
        ms.resolve_credentials("p")


def test_kbagent_config_walks_up_to_local_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("KBAGENT_CONFIG_DIR", raising=False)
    monkeypatch.setattr(ms.Path, "home", staticmethod(lambda: tmp_path))
    (tmp_path / "repo" / ".kbagent").mkdir(parents=True)
    (tmp_path / "repo" / ".kbagent" / "config.json").write_text("{}")
    (tmp_path / "repo" / "sub").mkdir()
    assert ms.kbagent_config_path(tmp_path / "repo" / "sub") == tmp_path / "repo" / ".kbagent" / "config.json"


# ---- helpers ---------------------------------------------------------------

def test_fqn_splits_on_last_dot():
    assert ms.fqn("out.c-gold.FACT_REVENUE", "KEBOOLA_293") == '"KEBOOLA_293"."out.c-gold"."FACT_REVENUE"'
    assert ms.fqn("in.c-source.dotted.TABLE_X", "KEBOOLA_42") == '"KEBOOLA_42"."in.c-source.dotted"."TABLE_X"'


def test_db_name_is_project_specific():
    assert ms.db_name(293) == "KEBOOLA_293"


def test_code_metric():
    assert ms.code_metric("Net Profit Margin %") == "NET_PROFIT_MARGIN"


# ---- validate --------------------------------------------------------------

def _model(**over):
    m = {
        "datasets": [{"name": "rev", "tableId": "out.c-g.FACT", "fields": [
            {"name": "AMOUNT", "type": "decimal"}, {"name": "LABEL", "type": "integer"}]}],
        "metrics": [{"name": "Revenue", "dataset": "out.c-g.FACT", "sql": 'SUM("FACT"."AMOUNT")'}],
        "relationships": [], "glossary": [],
        "constraints": [{"name": "rev_critical", "metrics": ["Revenue"]}],
    }
    m.update(over)
    return m


def test_validate_clean():
    assert ms.validate(_model()) == {"errors": [], "warnings": []}


def test_validate_rules():
    model = _model(
        metrics=[{"name": "Margin", "dataset": "out.c-g.MISSING", "sql": 'SUM("FACT"."MARGIN_PCT")'},
                 {"name": "Margin", "dataset": "out.c-g.FACT", "sql": "1"}],
        relationships=[{"name": "r", "from": "out.c-g.FACT", "to": "out.c-g.DIM", "on": "x"}],
        constraints=[{"name": "no_suffix", "metrics": ["Revenue"]}],
    )
    out = ms.validate(model)
    joined = "\n".join(out["errors"])
    for code in ("DUPLICATES in metrics", "DANGLING METRIC", "SUM ON PCT", "DANGLING REL", "CONSTRAINT ORPHAN"):
        assert code in joined
    assert any("suffix" in w for w in out["warnings"])


def test_validate_with_schemas():
    schemas = {"out.c-g.FACT": {"columns": ["AMOUNT", "LABEL"],
                                "column_details": [{"name": "AMOUNT", "type": "STRING"},
                                                   {"name": "LABEL", "type": "STRING"}]}}
    model = _model()
    model["datasets"][0]["fields"].append({"name": "GHOST", "type": "string"})
    out = ms.validate(model, schemas)
    assert "PHANTOM FIELD rev.GHOST" in out["errors"]
    assert any(e.startswith("AGG ON STRING 'Revenue'") for e in out["errors"])
    assert any("TYPE MISMATCH rev.LABEL" in w for w in out["warnings"])


# ---- client (mocked HTTP) ---------------------------------------------------

class FakeClient(ms.Client):
    """In-memory metastore. `fail` maps (method, type) to errors raised in order."""

    def __init__(self, store, fail=None):
        super().__init__("t", "connection.keboola.com")
        self.store, self.calls, self.fail = store, [], fail or {}

    def _maybe_fail(self, method, type_):
        errors = self.fail.get((method, type_))
        if errors:
            raise errors.pop(0)

    def get(self, type_):
        return self.store.get(type_, [])

    def patch(self, type_, item_id, body):
        self.calls.append(("PATCH", type_, item_id, body))
        self._maybe_fail("PATCH", type_)
        return {"id": item_id, "meta": {"revision": 2}}

    def delete(self, type_, item_id):
        self.calls.append(("DELETE", type_, item_id))

    def post(self, type_, body):
        self.calls.append(("POST", type_, body))
        self._maybe_fail("POST", type_)
        return {"id": f"new-{len(self.calls)}"}

    def project_id(self):
        return 293


def _store():
    return {
        "semantic-metric": [{"id": "m1", "attributes": {"name": "Revenue", "modelUUID": "U"}},
                            {"id": "m9", "attributes": {"name": "Revenue", "modelUUID": "OTHER"}}],
        "semantic-constraint": [{"id": "c1", "attributes": {"name": "rev_critical", "modelUUID": "U",
                                                            "metrics": ["Revenue", "Cost"]}}],
    }


def _args(**kw):
    return ms.argparse.Namespace(**kw)


def test_update_rename_cascades_to_constraints():
    c = FakeClient(_store())
    out = ms.cmd_update(c, _args(type="semantic-metric", item="revenue", model="U",
                                 data='{"name": "Total Revenue"}', dry_run=False))
    assert c.calls[0] == ("PATCH", "semantic-metric", "m1", {"data": {"name": "Total Revenue"}, "name": "Total Revenue"})
    assert c.calls[1] == ("PATCH", "semantic-constraint", "c1", {"data": {"metrics": ["Total Revenue", "Cost"]}})
    assert out["code_metric"] == {"from": "REVENUE", "to": "TOTAL_REVENUE"}
    assert out["constraints_updated"] == ["rev_critical"]


def test_update_dry_run_writes_nothing():
    c = FakeClient(_store())
    out = ms.cmd_update(c, _args(type="semantic-metric", item="m1", model="U", data='{"sql": "1"}', dry_run=True))
    assert c.calls == [] and out["dry_run"] and out["constraints_to_update"] == []


def test_delete_reports_constraint_refs():
    c = FakeClient(_store())
    out = ms.cmd_delete(c, _args(type="semantic-metric", item="Revenue", model="U", dry_run=True))
    assert out["referenced_by_constraints"] == ["rev_critical"] and c.calls == []


def test_push_posts_every_type_with_project_fqn(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"name": "M", "description": "d", **_model(
        glossary=[{"term": "ARR", "definition": "x"}],
        relationships=[{"name": "r", "from": "out.c-g.FACT", "to": "out.c-g.FACT", "on": "1=1"}])}))
    c = FakeClient({})
    out = ms.cmd_push(c, _args(file=str(f), model=None))
    posted = [(call[1], call[2]["name"]) for call in c.calls]
    assert posted[0] == ("semantic-model", "M")
    assert {t for t, _ in posted[1:]} == set(ms.ITEM_TYPES)  # constraints included
    ds = next(call[2] for call in c.calls if call[1] == "semantic-dataset")
    assert ds["data"]["fqn"] == '"KEBOOLA_293"."out.c-g"."FACT"'
    assert ds["data"]["modelUUID"] == out["model"] == "new-1"
    assert c.calls[0][2]["data"]["sql_dialect"] == "Snowflake"


def test_update_reports_failed_cascade_and_continues():
    store = _store()
    store["semantic-constraint"].append({"id": "c2", "attributes": {"name": "rev_warning", "modelUUID": "U",
                                                                     "metrics": ["Revenue"]}})
    c = FakeClient(store, {("PATCH", "semantic-constraint"): [ms.MetastoreError("500")]})
    out = ms.cmd_update(c, _args(type="semantic-metric", item="Revenue", model="U",
                                 data='{"name": "Total Revenue"}', dry_run=False))
    assert out["constraints_failed"] == [{"name": "rev_critical", "error": "500"}]
    assert out["constraints_updated"] == ["rev_warning"]


def test_update_refuses_rename_collision_and_unknown_constraint_metric():
    store = _store()
    store["semantic-metric"].append({"id": "m2", "attributes": {"name": "Cost", "modelUUID": "U"}})
    with pytest.raises(ms.MetastoreError, match="already exists"):
        ms.cmd_update(FakeClient(store), _args(type="semantic-metric", item="Revenue", model="U",
                                               data='{"name": "Cost"}', dry_run=True))
    with pytest.raises(ms.MetastoreError, match="Typo"):
        ms.cmd_update(FakeClient(store), _args(type="semantic-constraint", item="rev_critical", model="U",
                                               data='{"metrics": ["Typo"]}', dry_run=True))


def test_push_retries_only_retryable_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(ms.time, "sleep", lambda _s: None)
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"name": "M", "metrics": [{"name": "A"}, {"name": "B"}]}))
    c = FakeClient({"semantic-model": [{"id": "U", "attributes": {"sql_dialect": "Snowflake"}}]},
                   {("POST", "semantic-metric"): [ms.MetastoreError("503", retryable=True),
                                                       ms.MetastoreError("422 bad")]})
    out = ms.cmd_push(c, _args(file=str(f), model="U"))
    res = out["results"]["semantic-metric"]
    assert res["ok"] == 1 and [x["error"] for x in res["failed"]] == ["422 bad"]
    assert sum(1 for call in c.calls if call[1] == "semantic-metric") == 3  # one retry, one give-up


@pytest.mark.parametrize("models", [[], [{"id": "U", "attributes": {"sql_dialect": "BigQuery"}}],
                                    [{"id": "U", "attributes": None}]])
def test_push_into_existing_model_needs_snowflake(tmp_path, models):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"name": "M", "metrics": [{"name": "A"}]}))
    c = FakeClient({"semantic-model": models})
    with pytest.raises(ms.MetastoreError):
        ms.cmd_push(c, _args(file=str(f), model="U"))
    assert not c.calls


@pytest.mark.parametrize("model", [[], {"metrics": "x"}, {"metrics": [1]},
                                   {"constraints": [{"name": "c", "metrics": "Revenue"}]}])
def test_bad_model_shape_is_a_clean_error(tmp_path, capsys, model):
    f = tmp_path / "m.json"
    f.write_text(json.dumps(model))
    assert ms.main(["validate", "--file", str(f)]) == 1
    assert "error:" in capsys.readouterr().err


def test_validate_without_schemas_file_skips_schema_checks(tmp_path, capsys):
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_model()))
    assert ms.main(["validate", "--file", str(f), "--schemas", str(tmp_path / "none.json")]) == 0
    assert json.loads(capsys.readouterr().out)["schema_checks"] is False


def test_non_json_response_is_a_metastore_error():
    resp = MagicMock()
    resp.read.return_value = b"<html>gateway</html>"
    resp.__enter__ = lambda self: self
    resp.__exit__ = lambda *a: None
    with patch("urllib.request.urlopen", return_value=resp):
        with pytest.raises(ms.MetastoreError, match="non-JSON"):
            ms.Client("t", "connection.keboola.com").get("semantic-model")


def test_find_item_lists_available_names():
    with pytest.raises(ms.MetastoreError, match="Revenue"):
        ms.find_item(FakeClient(_store()), "semantic-metric", "U", "nope")


@pytest.mark.parametrize("data", ['[]', '"x"', "{}", "not json"])
def test_update_rejects_bad_data(data):
    with pytest.raises(ms.MetastoreError):
        ms.cmd_update(FakeClient(_store()), _args(type="semantic-metric", item="m1", model="U", data=data, dry_run=True))


def test_http_error_becomes_metastore_error():
    err = urllib.error.HTTPError("u", 401, "Unauthorized", email.message.Message(), io.BytesIO(b"bad token"))
    with patch("urllib.request.urlopen", side_effect=err):
        with pytest.raises(ms.MetastoreError, match="401: bad token"):
            ms.Client("t", "connection.keboola.com").get("semantic-model")


def test_project_id_from_token_verify():
    resp = MagicMock()
    resp.read.return_value = json.dumps({"owner": {"id": 293}}).encode()
    resp.__enter__ = lambda self: self
    resp.__exit__ = lambda *a: None
    with patch("urllib.request.urlopen", return_value=resp) as urlopen:
        assert ms.Client("t", "connection.keboola.com").project_id() == 293
    assert urlopen.call_args[0][0].full_url == "https://connection.keboola.com/v2/storage/tokens/verify"


def test_cli_validate_local_file(tmp_path, capsys):
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_model(metrics=[])))
    assert ms.main(["validate", "--file", str(f)]) == 3  # constraint orphan
    assert "CONSTRAINT ORPHAN" in capsys.readouterr().out


def test_cli_without_credentials_exits_1(monkeypatch, capsys):
    for k in ("KBC_TOKEN", "KBC_STACK_URL", "KBC_URL"):
        monkeypatch.delenv(k, raising=False)
    assert ms.main(["models"]) == 1
    assert "No credentials" in capsys.readouterr().err
