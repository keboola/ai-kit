#!/usr/bin/env python3
"""Producer/consumer map of a pulled Keboola project, for /kbc-review.

Usage: python3 lineage.py [project-dir]

Reads `.keboola/manifest.json` and every config.json it lists, and prints a short
Markdown report of the cross-config checks that are hard to do by reading configs
one at a time:

- tables written by more than one config (or config row)
- extractor buckets that another config also writes into
- other configs writing into `in.c-` buckets
- tables read by a config that no config in the pull produces, grouped by bucket
- produced tables no config reads, counted per bucket
- writer rows with incremental load and no primary key, and uncommon column types

Only local files are read; Storage itself is not consulted, so "no producer" can
also mean a Data Stream, a manual upload, a linked bucket or a write done in SQL.
The component type comes from the CLI's default folder layout
(`extractor/`, `writer/`, `transformation/`, ...). Standard library only.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

LIST_LIMIT = 40
SAMPLE = 3
# Common scalar types across Keboola writer backends; anything else is listed for the
# reviewer to check against the destination, not reported as invalid.
COMMON_TYPES = {
    "string", "varchar", "nvarchar", "char", "nchar", "text", "ntext",
    "int", "integer", "bigint", "smallint", "tinyint", "number", "numeric",
    "decimal", "float", "double", "real", "bit", "boolean", "bool",
    "date", "datetime", "datetime2", "time", "timestamp", "timestamp_ntz",
    "timestamp_ltz", "timestamp_tz", "ignore", "",
}


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def as_list(value) -> list:
    return value if isinstance(value, list) else []


def is_table_id(value) -> bool:
    return isinstance(value, str) and value.startswith(("in.c-", "out.c-")) and value.count(".") >= 2


def bucket_of(table_id: str) -> str:
    return table_id.rsplit(".", 1)[0]


def explicit_bucket(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    return value if value.startswith(("in.c-", "out.c-")) else f"in.c-{value}"


def names(items, sample: int | None = None) -> str:
    items = sorted(items)
    shown = items if sample is None else items[:sample]
    text = ", ".join(f"`{i}`" for i in shown)
    return text + (f" +{len(items) - len(shown)} more" if len(items) > len(shown) else "")


def section(title: str, lines: list[str], note: str | None = None) -> list[str]:
    if len(lines) > LIST_LIMIT:
        lines = lines[:LIST_LIMIT] + [f"- ... and {len(lines) - LIST_LIMIT} more"]
    return [f"## {title}", *([note] if note else []), *(lines or ["None."]), ""]


def main() -> int:
    project = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    manifest = load_json(project / ".keboola" / "manifest.json")
    if not isinstance(manifest, dict):
        print(f"No readable .keboola/manifest.json in {project}", file=sys.stderr)
        return 1

    branches = [b for b in as_list(manifest.get("branches")) if isinstance(b, dict) and isinstance(b.get("path"), str)]
    # Map one branch only: a dev-branch copy of a config would look like a second producer.
    branch = next((b for b in branches if b["path"] == "main"), branches[0] if branches else {"id": None, "path": ""})

    table_producers: dict[str, set[str]] = defaultdict(set)
    table_consumers: dict[str, set[str]] = defaultdict(set)
    bucket_writers: dict[str, set[str]] = defaultdict(set)  # bucket -> configs writing into it
    # Bucket an extractor fills with tables it doesn't name (its outputBucket, else its default
    # bucket) -> that extractor. A default bucket stays with its own extractor even when another
    # one names it as outputBucket, so defaults are kept apart and win on merge.
    default_owner: dict[str, str] = {}
    explicit_owner: dict[str, str] = {}
    explicit_namers: dict[str, set[str]] = defaultdict(set)  # extractors sharing an outputBucket on purpose
    in_bucket_writes: dict[str, set[str]] = defaultdict(set)  # non-extractor config -> in.c- buckets
    writer_notes: list[str] = []
    no_pk_rows: dict[str, int] = defaultdict(int)  # writer config -> rows without a primary key
    kinds: set[str] = set()
    units_read = 0

    for cfg in as_list(manifest.get("configurations")):
        if not isinstance(cfg, dict) or (branches and str(cfg.get("branchId")) != str(branch.get("id"))):
            continue
        component = str(cfg.get("componentId", ""))
        config_id = str(cfg.get("id", ""))
        cfg_path = str(cfg.get("path", ""))
        base = project / branch["path"] / cfg_path
        kind = cfg_path.split("/", 1)[0]
        kinds.add(kind)
        label = cfg_path or f"{component}/{config_id}"

        units = [(label, base / "config.json", False)]
        for row in as_list(cfg.get("rows")):
            if isinstance(row, dict) and isinstance(row.get("path"), str) and row["path"]:
                units.append((f"{label}/{row['path']}", base / row["path"] / "config.json", True))

        for unit_label, path, is_row in units:
            data = load_json(path)
            if not isinstance(data, dict):
                continue
            units_read += 1
            storage = as_dict(data.get("storage"))
            params = as_dict(data.get("parameters"))

            for t in as_list(as_dict(storage.get("input")).get("tables")):
                if is_table_id(as_dict(t).get("source")):
                    table_consumers[t["source"]].add(unit_label)
            if kind == "writer" and is_table_id(params.get("tableId")):
                table_consumers[params["tableId"]].add(unit_label)

            produced = {
                t["destination"] for t in as_list(as_dict(storage.get("output")).get("tables"))
                if is_table_id(as_dict(t).get("destination"))
            }
            if kind == "extractor" and is_table_id(params.get("outputTable")):
                produced.add(params["outputTable"])
            for table in produced:
                table_producers[table].add(unit_label)
                bucket_writers[bucket_of(table)].add(label)
                if kind != "extractor" and table.startswith("in.c-"):
                    in_bucket_writes[label].add(bucket_of(table))

            if kind == "extractor" and not is_row:
                # Tables without an explicit destination land in the configured bucket,
                # or in the default bucket in.c-<component-id with dashes>-<config-id>.
                default = f"in.c-{component.replace('.', '-')}-{config_id}"
                bucket = explicit_bucket(as_dict(params.get("config")).get("outputBucket")) or explicit_bucket(
                    params.get("outputBucket")
                )
                bucket_writers[bucket or default].add(label)
                if bucket and bucket != default:
                    explicit_owner.setdefault(bucket, label)
                    explicit_namers[bucket].add(label)
                else:
                    default_owner[default] = label

            if kind == "writer" and is_row:
                pk = params.get("primaryKey")
                has_pk = bool(pk) and isinstance(pk, (str, list))
                items = [i for i in as_list(params.get("items")) if isinstance(i, dict)]
                types = {i["type"] for i in items if isinstance(i.get("type"), str)}
                odd = sorted(t for t in types if t.lower() not in COMMON_TYPES)
                notes = [f"uncommon column types for `{component}`: {', '.join(odd)}"] if odd else []
                if not has_pk and params.get("incremental"):
                    notes.insert(0, "incremental load with no primary key")
                elif not has_pk and items:
                    if notes:
                        notes.append("no primary key")
                    else:
                        no_pk_rows[label] += 1
                if notes:
                    writer_notes.append(f"- `{unit_label}`: {'; '.join(notes)}")

    bucket_owner = {**explicit_owner, **default_owner}
    out = ["# Producer/consumer map (local files)", "",
           f"Branch `{branch['path'] or '?'}`; configs and rows read: {units_read}."]
    if branches and branch["path"] != "main":
        out.append("Warning: no branch has the path `main`; mapped the first branch in the manifest, which may be a dev branch.")
    if not kinds & {"extractor", "writer", "transformation"}:
        out.append("Warning: no config sits under extractor/, writer/ or transformation/; "
                   "the project may use custom folder naming, so this map is incomplete.")
    out.append("")

    out += section("Tables with more than one producer", [
        f"- `{t}`: {names(ps)}" for t, ps in sorted(table_producers.items()) if len(ps) > 1
    ])

    shared = {}
    for bucket, owner in bucket_owner.items():
        # Extractors that all name the same outputBucket share it by design; a clash between their
        # tables shows up under "more than one producer". Writes into another extractor's default
        # bucket, or by a non-extractor, are reported here.
        by_design = explicit_namers[bucket] if bucket not in default_owner else set()
        others = bucket_writers.get(bucket, set()) - {owner} - by_design
        if others:
            shared[bucket] = others
    out += section("Extractor buckets written by another config", [
        f"- `{b}` belongs to `{bucket_owner[b]}`, also written by {names(o)}" for b, o in sorted(shared.items())
    ])

    in_writes = []
    for config, buckets in sorted(in_bucket_writes.items()):
        rest = buckets - shared.keys()
        if rest:
            in_writes.append(f"- `{config}` writes into {names(rest)}")
    out += section("Other configs writing into `in.c-` buckets", in_writes)

    missing: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for table, consumers in table_consumers.items():
        # Extractors can write tables they don't name in config, so only their buckets are checked as a whole.
        if table not in table_producers and bucket_of(table) not in bucket_owner:
            missing[bucket_of(table)][table.rsplit(".", 1)[1]] |= consumers
    missing_lines = []
    for bucket, tables in sorted(missing.items()):
        consumers = set().union(*tables.values())
        missing_lines.append(
            f"- `{bucket}` ({names(tables, SAMPLE)}): read by {len(consumers)} config(s), e.g. {names(consumers, SAMPLE)}"
        )
    out += section(
        "Tables read, but no config in the pull produces them (by bucket)", missing_lines,
        "(Could also be a Data Stream, manual upload, linked bucket or SQL write; check Storage.)",
    )

    unread: dict[str, int] = defaultdict(int)
    for table in table_producers:
        if table not in table_consumers:
            unread[bucket_of(table)] += 1
    out += section(
        f"Produced tables no config reads: {sum(unread.values())} in {len(unread)} bucket(s)",
        [f"- `{b}`: {n}" for b, n in sorted(unread.items(), key=lambda kv: (-kv[1], kv[0]))],
        "(Final outputs read by BI tools or data apps land here too.)",
    )

    writer_lines = writer_notes + [
        f"- `{c}`: {n} row(s) without a primary key" for c, n in sorted(no_pk_rows.items())
    ]
    out += section("Writer rows to check", writer_lines)
    print("\n".join(out).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
