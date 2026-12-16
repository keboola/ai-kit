"""Unit tests for skills/semantic-layer/scripts/metastore.py (no network)."""
import email.message
import io
import json
import sys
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
    assert ms.resolve_credentials() == ("123-abc", "https://connection.eu-central-1.keboola.com")


def test_kbc_url_fallback(monkeypatch):
    monkeypatch.setenv("KBC_TOKEN", "t")
    monkeypatch.delenv("KBC_STACK_URL", raising=False)
    monkeypatch.setenv("KBC_URL", "https://connection.keboola.com")
    assert ms.resolve_credentials()[1] == "https://connection.keboola.com"


def test_missing_credentials(monkeypatch):
    for k in ("KBC_TOKEN", "KBC_STACK_URL", "KBC_URL"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(ms.MetastoreError, match="No credentials"):
        ms.resolve_credentials()


def test_no_kbagent_alias_option():
    """Credentials come only from the environment; kbagent's config is kbagent's business."""
    with pytest.raises(SystemExit):
        ms.build_parser().parse_args(["--project", "p", "models"])


# ---- helpers ---------------------------------------------------------------

@pytest.mark.parametrize("args, expected", [
    (("snowflake", ["KEBOOLA_293", "out.c-gold"], "", "FACT"), '"KEBOOLA_293"."out.c-gold"."FACT"'),
    # Linked bucket: backendPath names the source project's database and schema.
    (("snowflake", ["KEBOOLA_7", "out.c-shared"], "", "DIM"), '"KEBOOLA_7"."out.c-shared"."DIM"'),
    (("Snowflake", ["SAPI_9", "in.c-x"], "", "T"), '"SAPI_9"."in.c-x"."T"'),
    (("bigquery", ["out_c_gold"], "", "FACT"), "`out_c_gold`.`FACT`"),
    (("bigquery", ["out_c_gold"], "gcp-proj", "FACT"), "`gcp-proj`.`out_c_gold`.`FACT`"),
    (("snowflake", ["ONLY_DB"], "", "T"), None),
    (("bigquery", [], "", "T"), None),
    (("synapse", ["a", "b"], "", "T"), None),
    (("snowflake", ["DB", 'bad"schema'], "", "T"), None),
    (("snowflake", ["DB", "S"], "", ""), None),
    (("snowflake", "DB.S", "", "T"), None),
    ((None, None, None, None), None),
    (("snowflake", ["DB", ["S"]], "", "T"), None),
    (("snowflake", ["DB", "S"], "", {"t": 1}), None),
])
def test_table_sql_path(args, expected):
    assert ms.table_sql_path(*args) == expected


def test_code_metric():
    assert ms.code_metric("Net Profit Margin %") == "NET_PROFIT_MARGIN"


# ---- validate --------------------------------------------------------------

def _model(**over):
    m = {
        "datasets": [{"name": "rev", "tableId": "out.c-g.FACT", "fields": [
            {"name": "AMOUNT", "type": "decimal"}, {"name": "LABEL", "type": "integer"}]}],
        "metrics": [{"name": "Revenue", "dataset": "out.c-g.FACT", "sql": 'SUM("FACT"."AMOUNT")'}],
        "relationships": [], "glossary": [],
        "constraints": [{"name": "rev_critical", "metrics": ["Revenue"], "rule": "Revenue >= 0"}],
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
        constraints=[{"name": "no_suffix", "metrics": ["Revenue"], "rule": "Revenue >= 0"},
                     {"name": "old_shape_review", "metrics": ["Revenue"], "ruleExpression": {"bounds": {"min": 0}}}],
    )
    out = ms.validate(model)
    joined = "\n".join(out["errors"])
    for code in ("DUPLICATES in metrics", "DANGLING METRIC", "SUM ON PCT", "DANGLING REL", "CONSTRAINT ORPHAN",
                 "CONSTRAINT RULE 'old_shape_review'"):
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

    def table_fqn(self, table_id):
        self.calls.append(("FQN", table_id))
        if "MISSING" in table_id:
            return None
        if ".c-bq." in table_id:
            return "`out_c_bq`.`X`"
        return f'"KEBOOLA_7"."{table_id.rpartition(".")[0]}"."X"'


def _store():
    return {
        "semantic-metric": [{"id": "m1", "attributes": {"name": "Revenue", "modelUUID": "U"}},
                            {"id": "m9", "attributes": {"name": "Revenue", "modelUUID": "OTHER"}}],
        "semantic-constraint": [{"id": "c1", "attributes": {"name": "rev_critical", "modelUUID": "U",
                                                            "metrics": ["Revenue", "Cost"],
                                                            "rule": "Revenue >= Cost"}}],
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
    assert out["rules_to_update"] == {"rev_critical": "Revenue >= Cost"}


def test_update_dry_run_writes_nothing():
    c = FakeClient(_store())
    out = ms.cmd_update(c, _args(type="semantic-metric", item="m1", model="U", data='{"sql": "1"}', dry_run=True))
    assert c.calls == [] and out["dry_run"] and out["constraints_to_update"] == []


def test_delete_reports_constraint_refs():
    c = FakeClient(_store())
    out = ms.cmd_delete(c, _args(type="semantic-metric", item="Revenue", model="U", dry_run=True))
    assert out["referenced_by_constraints"] == ["rev_critical"] and c.calls == []


def test_push_posts_every_type_with_storage_fqn(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"name": "M", "description": "d", **_model(
        glossary=[{"term": "ARR", "definition": "x"}],
        relationships=[{"name": "r", "from": "out.c-g.FACT", "to": "out.c-g.FACT", "on": "1=1"}])}))
    c = FakeClient({})
    out = ms.cmd_push(c, _args(file=str(f), model=None))
    assert c.calls[0] == ("FQN", "out.c-g.FACT")  # resolved before any write
    posted = [(call[1], call[2]["name"]) for call in c.calls if call[0] == "POST"]
    assert posted[0] == ("semantic-model", "M")
    assert {t for t, _ in posted[1:]} == set(ms.ITEM_TYPES)  # constraints included
    ds = next(call[2] for call in c.calls if call[1] == "semantic-dataset")
    assert ds["data"]["fqn"] == '"KEBOOLA_7"."out.c-g"."X"'
    assert ds["data"]["modelUUID"] == out["model"] == "new-2"
    assert c.calls[1][2]["data"]["sql_dialect"] == "Snowflake"


def _bq_model(**over):
    m = _model()
    m["datasets"][0]["tableId"] = m["metrics"][0]["dataset"] = "out.c-bq.FACT"
    return {"name": "M", **m, **over}


def test_push_takes_dialect_from_the_tables_backend(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_bq_model()))  # no sql_dialect declared
    c = FakeClient({})
    ms.cmd_push(c, _args(file=str(f), model=None))
    assert c.calls[1][2]["data"]["sql_dialect"] == "BigQuery"


@pytest.mark.parametrize("store, model", [
    ({}, {"sql_dialect": "Snowflake"}),  # declared dialect vs BigQuery tables
    ({"semantic-model": [{"id": "U", "attributes": {"sql_dialect": "Snowflake"}}]}, {}),  # existing model
])
def test_push_refuses_dialect_mismatch_before_writing(tmp_path, store, model):
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_bq_model(**model)))
    c = FakeClient(store)
    with pytest.raises(ms.MetastoreError, match="does not match"):
        ms.cmd_push(c, _args(file=str(f), model="U" if store else None))
    assert all(call[0] == "FQN" for call in c.calls)


def test_push_refuses_unknown_table_and_missing_table_id(tmp_path):
    f = tmp_path / "m.json"
    model = _model()
    model["datasets"].append({"name": "ghost", "tableId": "out.c-g.MISSING"})
    f.write_text(json.dumps({"name": "M", **model}))
    c = FakeClient({})
    with pytest.raises(ms.MetastoreError, match="out.c-g.MISSING"):
        ms.cmd_push(c, _args(file=str(f), model=None))
    assert all(call[0] == "FQN" for call in c.calls)  # nothing written
    model["datasets"][-1] = {"name": "loose"}
    f.write_text(json.dumps({"name": "M", **model}))
    with pytest.raises(ms.MetastoreError, match="no tableId"):
        ms.cmd_push(FakeClient({}), _args(file=str(f), model=None))


def test_resolve_dialect_refuses_mixed_backends():
    with pytest.raises(ms.MetastoreError, match="both"):
        ms.resolve_dialect(None, [{"fqn": '"A"."B"."C"'}, {"fqn": "`a`.`b`"}])
    assert ms.resolve_dialect(None, []) == "Snowflake"
    assert ms.resolve_dialect("snowflake", [{"fqn": '"A"."B"."C"'}]) == "Snowflake"
    with pytest.raises(ms.MetastoreError, match="one of"):
        ms.resolve_dialect("Redshift", [])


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


def test_push_into_unknown_model_writes_nothing(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps({"name": "M", "metrics": [{"name": "A"}]}))
    c = FakeClient({"semantic-model": [{"id": "OTHER", "attributes": {}}]})
    with pytest.raises(ms.MetastoreError, match="No semantic model"):
        ms.cmd_push(c, _args(file=str(f), model="U"))
    assert not c.calls


def test_table_fqn_reads_bucket_backend_path():
    def resp(body):
        r = MagicMock()
        r.read.return_value = json.dumps(body).encode()
        r.__enter__ = lambda self: self
        r.__exit__ = lambda *a: None
        return r
    table = {"name": "DIM", "bucket": {"backend": "snowflake", "backendPath": ["KEBOOLA_7", "out.c-shared"]}}
    with patch("urllib.request.urlopen", return_value=resp(table)) as urlopen:
        assert ms.Client("t", "connection.keboola.com").table_fqn("out.c-shared.DIM") == '"KEBOOLA_7"."out.c-shared"."DIM"'
    assert urlopen.call_args[0][0].full_url == "https://connection.keboola.com/v2/storage/tables/out.c-shared.DIM"
    for body in ([], {"name": "DIM", "bucket": None}, {"name": "DIM", "bucket": {"backend": "snowflake"}}):
        with patch("urllib.request.urlopen", return_value=resp(body)):
            assert ms.Client("t", "connection.keboola.com").table_fqn("x.y.DIM") is None
    # A missing table is "no location", so with_fqns can list every one; other errors stay errors.
    for code, missing in ((404, True), (500, False)):
        err = urllib.error.HTTPError("u", code, "x", email.message.Message(), io.BytesIO(b""))
        with patch("urllib.request.urlopen", side_effect=err):
            if missing:
                assert ms.Client("t", "connection.keboola.com").table_fqn("x.y.GONE") is None
            else:
                with pytest.raises(ms.MetastoreError):
                    ms.Client("t", "connection.keboola.com").table_fqn("x.y.GONE")


# ---- bundle (kbagent import file) and powerbi-to-sl directories --------------

def _pbi_dir(tmp_path):
    out = tmp_path / "out"
    for sub in ("semantic-dataset", "semantic-metric", "semantic-glossary"):
        (out / sub).mkdir(parents=True)
    (out / "semantic-model.json").write_text(json.dumps({"name": "pbi", "description": "d",
                                                         "sql_dialect": "Snowflake", "tags": ["x"]}))
    (out / "semantic-dataset" / "fact.json").write_text(json.dumps(
        {"modelUUID": "local", "name": "rev", "tableId": "out.c-g.FACT", "fqn": '"out.c-g.FACT"',
         "fields": [{"name": "AMOUNT", "type": "decimal"}]}))
    (out / "semantic-metric" / "revenue.json").write_text(json.dumps(
        {"modelUUID": "local", "name": "Revenue", "dataset": "out.c-g.FACT", "sql": 'SUM("FACT"."AMOUNT")'}))
    (out / "semantic-glossary" / "arr.json").write_text(json.dumps({"term": "ARR", "definition": "x"}))
    return out


def test_load_model_reads_powerbi_directory(tmp_path):
    model = ms.load_model(str(_pbi_dir(tmp_path)))
    assert model["name"] == "pbi" and model["constraints"] == [] and model["relationships"] == []
    assert "modelUUID" not in model["datasets"][0] and model["glossary"][0]["term"] == "ARR"


def test_bundle_writes_import_file_with_sql_path_fqn(tmp_path, capsys):
    schemas = tmp_path / "schemas.json"
    schemas.write_text(json.dumps({"out.c-g.FACT": {"columns": ["AMOUNT"],
                                                    "sql_path": '"KEBOOLA_7"."out.c-g"."FACT"'}}))
    out = tmp_path / "import.json"
    assert ms.main(["bundle", "--file", str(_pbi_dir(tmp_path)), "--schemas", str(schemas), "--out", str(out)]) == 0
    snap = json.loads(out.read_text())
    assert snap["model"] == {"name": "pbi", "description": "d", "sql_dialect": "Snowflake"}
    assert snap["datasets"][0]["attributes"]["fqn"] == '"KEBOOLA_7"."out.c-g"."FACT"'
    assert snap["metrics"][0]["attributes"]["name"] == "Revenue"
    assert snap["glossary"] == [{"attributes": {"term": "ARR", "definition": "x"}}]
    assert json.loads(capsys.readouterr().out)["counts"]["glossary"] == 1
    # The directory declares Snowflake; BigQuery tables are a mismatch.
    bq = tmp_path / "bq.json"
    bq.write_text(json.dumps({"out.c-g.FACT": {"sql_path": "`out_c_g`.`FACT`"}}))
    assert ms.main(["bundle", "--file", str(out.parent / "out"), "--schemas", str(bq), "--out", str(out)]) == 1


@pytest.mark.parametrize("schemas", [{}, {"out.c-g.FACT": {"sql_path": None}}, {"out.c-g.FACT": "x"}, [],
                                     {"out.c-g.FACT": {"sql_path": ["A", "B"]}}, {"out.c-g.FACT": {"sql_path": 1}}])
def test_bundle_refuses_table_without_sql_path(tmp_path, capsys, schemas):
    f = tmp_path / "schemas.json"
    f.write_text(json.dumps(schemas))
    out = tmp_path / "import.json"
    assert ms.main(["bundle", "--file", str(_pbi_dir(tmp_path)), "--schemas", str(f), "--out", str(out)]) == 1
    assert "error:" in capsys.readouterr().err and not out.exists()


@pytest.mark.parametrize("model", [[], {"metrics": "x"}, {"metrics": [1]},
                                   {"datasets": [{"name": "d", "tableId": ["out.c-g.FACT"]}]},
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
    result = json.loads(capsys.readouterr().out)
    assert result["schema_checks"] is False and "not found" in result["warnings"][0]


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


def test_schemas_reads_table_ids_from_model(tmp_path, monkeypatch, capsys):
    seen = {}
    def fake(project, tids):
        seen[project] = tids
        return {t: {"sql_path": "x"} for t in tids if t != "in.c-x.GONE"}
    monkeypatch.setattr(ms, "kbagent_table_schemas", fake)
    out = tmp_path / "s.json"
    argv = ["schemas", "in.c-x.GONE", "--file", str(_pbi_dir(tmp_path)), "--project", "p", "--out", str(out)]
    assert ms.main(argv) == 0
    assert seen["p"] == ["in.c-x.GONE", "out.c-g.FACT"]
    assert json.loads(capsys.readouterr().out)["missing"] == ["in.c-x.GONE"]
    assert ms.main(["schemas", "--project", "p"]) == 1


def test_load_model_reads_real_migrator_output(tmp_path, monkeypatch):
    """The directory layout bundle/push read is what powerbi-to-sl's migrator writes."""
    import importlib.util
    root = ms.Path(__file__).resolve().parents[2] / "powerbi-to-sl"
    spec = importlib.util.spec_from_file_location("pbi_migrate", root / "scripts" / "migrate.py")
    migrate = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "pbi_migrate", migrate)  # dataclasses look the module up
    spec.loader.exec_module(migrate)
    out = tmp_path / "out"
    assert migrate.main(["--input", str(root / "fixtures" / "synthetic"), "--input-format", "per-table-json",
                         "--bucket-prefix", "in.c-pbi", "--model-name", "m", "--output", str(out)]) == 0
    model = ms.load_model(str(out))
    assert model["name"] == "m" and model["sql_dialect"] == "Snowflake"
    assert ms.dataset_table_ids(model) == {"in.c-pbi.sales", "in.c-pbi.products"}
    assert model["metrics"] and model["relationships"]
    assert not any("modelUUID" in i for key in ms.MODEL_KEYS.values() for i in model[key])
