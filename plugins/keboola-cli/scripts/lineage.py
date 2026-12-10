#!/usr/bin/env python3
"""Producer/consumer map of a pulled Keboola project, for /kbc-review.

Usage: python3 lineage.py [project-dir]

Reads `.keboola/manifest.json` and every config.json it lists, and prints a short
Markdown report of the cross-config checks that are hard to do by reading configs
one at a time:

- tables written by more than one config (or config row)
- extractor buckets that another config also writes into
- non-extractor configs that write into an `in.c-` bucket
- tables read by a config that no config in the pull produces
- tables produced but never read by another config
- writer rows with incremental load and no primary key, and column types to check

Only local files are read; Storage itself is not consulted, so "no producer" can
also mean a Data Stream, a manual upload, a linked bucket or a write done in SQL.
Standard library only.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

LIST_LIMIT = 40
SCALAR_TYPES = {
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


def bucket_of(table_id: str) -> str:
    return table_id.rsplit(".", 1)[0] if table_id.count(".") >= 2 else table_id


def is_table_id(value) -> bool:
    return isinstance(value, str) and value.startswith(("in.c-", "out.c-")) and value.count(".") >= 2


def explicit_bucket(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if value.startswith(("in.c-", "out.c-")):
        return value
    return f"in.c-{value}"


def limited(items: list[str]) -> list[str]:
    if len(items) <= LIST_LIMIT:
        return items
    return items[:LIST_LIMIT] + [f"- ... and {len(items) - LIST_LIMIT} more"]


def main() -> int:
    project = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    manifest = load_json(project / ".keboola" / "manifest.json")
    if not isinstance(manifest, dict):
        print(f"No readable .keboola/manifest.json in {project}", file=sys.stderr)
        return 1

    branch_paths = {b.get("id"): b.get("path", "") for b in as_list(manifest.get("branches")) if isinstance(b, dict)}

    table_producers: dict[str, set[str]] = defaultdict(set)
    table_consumers: dict[str, set[str]] = defaultdict(set)
    default_owner: dict[str, str] = {}  # extractor's default bucket -> extractor config
    explicit_owner: dict[str, str] = {}  # bucket an extractor names itself -> extractor config
    bucket_writers: dict[str, set[str]] = defaultdict(set)  # bucket -> every config writing into it
    in_bucket_writes: dict[str, set[str]] = defaultdict(set)
    writer_rows: list[str] = []
    configs_read = 0

    for cfg in as_list(manifest.get("configurations")):
        if not isinstance(cfg, dict):
            continue
        component = str(cfg.get("componentId", ""))
        config_id = str(cfg.get("id", ""))
        cfg_path = str(cfg.get("path", ""))
        base = project / branch_paths.get(cfg.get("branchId"), "") / cfg_path
        kind = cfg_path.split("/", 1)[0]
        label = cfg_path or f"{component}/{config_id}"

        units = [(label, base / "config.json")]
        for row in as_list(cfg.get("rows")):
            if isinstance(row, dict) and row.get("path"):
                units.append((f"{label}/{row['path']}", base / row["path"] / "config.json"))

        for unit_label, path in units:
            data = load_json(path)
            if not isinstance(data, dict):
                continue
            configs_read += 1
            storage = as_dict(data.get("storage"))
            params = as_dict(data.get("parameters"))

            for t in as_list(as_dict(storage.get("input")).get("tables")):
                if is_table_id(as_dict(t).get("source")):
                    table_consumers[t["source"]].add(unit_label)
            if kind == "writer" and is_table_id(params.get("tableId")):
                table_consumers[params["tableId"]].add(unit_label)

            produced: set[str] = set()
            for t in as_list(as_dict(storage.get("output")).get("tables")):
                if is_table_id(as_dict(t).get("destination")):
                    produced.add(t["destination"])
            if kind == "extractor" and is_table_id(params.get("outputTable")):
                produced.add(params["outputTable"])
            for table in produced:
                table_producers[table].add(unit_label)
                bucket_writers[bucket_of(table)].add(label)
                if kind != "extractor" and table.startswith("in.c-"):
                    in_bucket_writes[label].add(bucket_of(table))

            if kind == "extractor" and unit_label == label:
                generic = as_dict(params.get("config"))
                bucket = explicit_bucket(generic.get("outputBucket")) or explicit_bucket(params.get("outputBucket"))
                default = f"in.c-{component.replace('.', '-')}-{config_id}"
                bucket_writers[bucket or default].add(label)
                default_owner[default] = label
                if bucket and bucket != default:
                    explicit_owner.setdefault(bucket, label)

            if kind == "writer" and unit_label != label:
                items = [i for i in as_list(params.get("items")) if isinstance(i, dict)]
                pk = params.get("primaryKey")
                pk = [pk] if isinstance(pk, str) and pk else as_list(pk)
                notes = []
                if params.get("incremental") and not pk:
                    notes.append("incremental load with no primary key")
                types = {i["type"] for i in items if isinstance(i.get("type"), str)}
                odd = sorted(t for t in types if t.lower() not in SCALAR_TYPES)
                if odd:
                    notes.append(f"column types to check against the destination: {', '.join(odd)}")
                if items and not pk:
                    notes.append("no primary key")
                if notes:
                    writer_rows.append(f"- `{unit_label}`: {'; '.join(notes)}")

    out = ["# Lineage map (local files)", "", f"Configs and rows read: {configs_read}.", ""]

    multi = [
        f"- `{t}`: " + ", ".join(f"`{p}`" for p in sorted(ps))
        for t, ps in sorted(table_producers.items()) if len(ps) > 1
    ]
    out += ["## Tables with more than one producer", *(limited(multi) or ["None."]), ""]

    bucket_owner = {**explicit_owner, **default_owner}
    shared = []
    for bucket, owner in sorted(bucket_owner.items()):
        others = sorted(w for w in bucket_writers.get(bucket, set()) if w != owner)
        if others:
            shared.append(f"- `{bucket}` belongs to `{owner}`, also written by " + ", ".join(f"`{o}`" for o in others))
    out += ["## Extractor buckets written by another config", *(limited(shared) or ["None."]), ""]

    in_writes = [
        f"- `{c}` writes into " + ", ".join(f"`{b}`" for b in sorted(bs)) for c, bs in sorted(in_bucket_writes.items())
    ]
    out += ["## Non-extractor configs writing into `in.c-` buckets", *(limited(in_writes) or ["None."]), ""]

    produced_buckets = set(bucket_writers)
    missing = [
        f"- `{t}` read by " + ", ".join(f"`{c}`" for c in sorted(cs))
        for t, cs in sorted(table_consumers.items())
        if t not in table_producers and bucket_of(t) not in produced_buckets
    ]
    out += [
        "## Read, but no config in the pull produces them",
        "(Could also be a Data Stream, manual upload, linked bucket or SQL write; check Storage.)",
        *(limited(missing) or ["None."]),
        "",
    ]

    unread = [f"- `{t}`" for t in sorted(table_producers) if t not in table_consumers]
    out += [
        f"## Produced, but not read by any config ({len(unread)})",
        "(Final outputs read by BI tools or data apps land here too.)",
        *(limited(unread) or ["None."]),
        "",
    ]

    out += ["## Writer rows to check", *(limited(writer_rows) or ["None."])]
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
