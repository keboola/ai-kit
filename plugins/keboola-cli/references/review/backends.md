# Backend notes

Not a dimension. The checklists are written for any SQL backend; this file holds what differs per backend. Use the column for the backend each transformation runs on, which its component id gives: `keboola.snowflake-transformation`, `keboola.google-bigquery-transformation`, `keboola.duckdb-transformation`. For live queries (`query_data`), use the project's storage backend from `get_project_info`. Don't apply one backend's column to another backend's SQL. For a backend not listed here, apply the checks with that backend's own syntax and say in the report that no backend notes existed.

| | Snowflake | BigQuery | DuckDB |
|---|---|---|---|
| Identifiers | Unquoted names fold to UPPERCASE; quoted names are case-sensitive, so Keboola tables and columns are normally double-quoted | Backticks; table names are case-sensitive, column names are not | Case-insensitive even when quoted, case-preserving; two names that differ only in case collide |
| Fully qualified table name | `"<project database>"."in.c-bucket"."table"` | `` `gcp-project.in_c_bucket.table` `` (dataset = bucket with `.`/`-` replaced) | Tables are local to the transformation; no project prefix |
| Safe cast | `TRY_CAST` (string input only), `TRY_TO_DATE`, `TRY_TO_NUMBER`; `CAST` and `::` fail on bad data | `SAFE_CAST`, `SAFE.PARSE_DATE` | `TRY_CAST(NULLIF(col, '') AS type)` |
| Deduplication | `QUALIFY ROW_NUMBER() OVER (...) = 1` | `QUALIFY` | `QUALIFY` |
| Date difference | `DATEDIFF('day', start, end)` | `DATE_DIFF(end, start, DAY)` | `date_diff('day', start, end)` |
| Large tables | `CLUSTER BY` on large tables filtered selectively; extract `VARIANT` paths instead of `FLATTEN` over whole documents | Partition and cluster large tables and filter on the partition column; cost is bytes scanned, so `SELECT *` costs money | Everything runs in the transformation's memory; data near the backend's memory limit fails or spills |
| Sizing | Transformation backend size (warehouse): small jobs on large sizes waste credits, large jobs on small sizes run long | No size to tune; watch bytes scanned per job | Backend size sets memory; start with the default and raise it only for jobs that run out |

DuckDB transformations: also check against the `duckdb-transformation` skill (block orchestration, Parquet input, case rules, Snowflake migration leftovers such as `IFF` or uppercase output names).
