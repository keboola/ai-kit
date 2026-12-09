---
name: duckdb-transformation
description: >
  Expert knowledge for writing, optimizing, and migrating DuckDB transformations in Keboola.
  Covers SQL dialect, block orchestration, dynamic backends, Parquet format, case sensitivity,
  Snowflake-to-DuckDB migration, type casting patterns, and best practices.
  Use when the user is writing DuckDB SQL, migrating from Snowflake, debugging DuckDB transformations,
  or needs guidance on DuckDB-specific syntax and configuration in Keboola.
version: 1.0.0
---

# DuckDB Transformation Knowledge

Provide expertise on writing, configuring, and optimizing DuckDB transformations in Keboola Connection.

## Overview

DuckDB (`keboola.duckdb-transformation`) is an in-process analytical database (OLAP) with columnar storage,
designed for fast SQL analytics. It is a cost-effective alternative to Snowflake for small-to-medium datasets.

**Key advantages:**
- In-process execution (no external database server)
- Columnar storage optimized for analytical queries
- Block-based orchestration with automatic dependency analysis
- Parallel execution of independent scripts
- Rich SQL dialect with modern quality-of-life extensions

DuckDB is OLAP: it suits batch `SELECT`-heavy transformations, not frequent row-level `INSERT`/`UPDATE`.

## Configuration

### Component ID

`keboola.duckdb-transformation`

### Configuration Structure

```json
{
  "parameters": {
    "blocks": [
      {
        "name": "Block Name",
        "codes": [
          {
            "name": "Script Name",
            "script": [
              "CREATE TABLE \"output\" AS",
              "SELECT * FROM \"input_table\";"
            ]
          }
        ]
      }
    ],
    "threads": 4,
    "max_memory_mb": 2048,
    "image_tag": "parquet",
    "dtypes_infer": false
  },
  "storage": {
    "input": {
      "tables": [
        {
          "source": "in.c-bucket.table",
          "destination": "input_table"
        }
      ]
    },
    "output": {
      "tables": [
        {
          "source": "output",
          "destination": "out.c-bucket.result"
        }
      ]
    }
  }
}
```

### Settings

- **Timeout** --- maximum execution time (default: 1 hour)
- **Backend size** --- memory allocation (see Dynamic Backends)
- **DuckDB version** --- `latest` (default) or pinned (e.g., `1.5.2`, `1.4.4`)
- **Automatic data types** --- auto-assign types to output tables
- **Use parquet for input tables** --- Parquet instead of CSV (recommended for >1 GB)
- **Infer input table data types** --- infer types from input tables (useful for non-typed Storage)
- **Debug mode** --- enable debug logging

## Block-Based Orchestration

- **Blocks** execute **sequentially** (one after another)
- **Scripts** within a block execute **in parallel** (when no dependencies)
- Uses [SQLGlot](https://github.com/tobymao/sqlglot) for automatic SQL analysis
- Builds a **DAG** (Directed Acyclic Graph) of dependencies
- Execution order is automatically optimized

## Dynamic Backends

| Backend Size | Memory | Recommended For |
|---|---|---|
| **XSmall** | 8 GB | Small datasets, testing |
| **Small** *(default)* | 16 GB | Most use cases |
| **Medium** | 32 GB | Large datasets (5 GB+) |
| **Large** | 113.6 GB | Very large datasets (10 GB+) |

Start with Small, scale up as needed. The Large backend's 113.6 GB of memory is the ceiling; data that doesn't
fit with on-disk spilling belongs on Snowflake. Dynamic backends are **not available** on Free/Pay As You Go plans.

DuckDB automatically detects available CPU and memory. Manual override via `threads` and `max_memory_mb` parameters.

## Parquet Format

Enable Parquet for significantly better performance with large datasets:
- Faster processing than CSV
- Lower memory usage
- Columnar storage optimized for analytics

**Recommendation:** Always use Parquet for datasets > 1 GB.

Configuration: set `"image_tag": "parquet"` or toggle **Use parquet for input tables** in UI.

## Infer Input Table Data Types

Keboola Storage tables can be non-typed (all columns as `VARCHAR`). When enabled, DuckDB infers
actual types (`INTEGER`, `FLOAT`, `DATE`, etc.) so aggregate functions and type-specific operations
work without manual casting.

Without inference: `SUM("amount")` fails because `amount` is `VARCHAR`.
With inference: `SUM("amount")` works because DuckDB detects it as numeric.

## Sync Actions

Four debugging actions available without running the full transformation:

1. **`syntax_check`** --- validate SQL syntax without execution
2. **`lineage_visualization`** --- markdown diagram of data dependencies
3. **`execution_plan_visualization`** --- planned execution order with blocks and batches
4. **`expected_input_tables`** --- list of expected input tables based on SQL analysis

## SQL Writing Rules

### Semicolons Between Statements

Each SQL statement **MUST be terminated with a semicolon** (`;`). Multiple statements in a single
script must be properly separated:

```sql
-- Correct: each statement ends with a semicolon
CREATE TABLE "output_a" AS SELECT * FROM "input_a";

CREATE TABLE "output_b" AS SELECT * FROM "input_b";
```

Missing semicolons cause syntax errors.

### Case of Identifiers

DuckDB identifiers (table and column names) are **case-insensitive, also when quoted**, and
**case-preserving**: `"MyTable"`, `MyTable` and `mytable` are the same table, and `SELECT amount`
finds a column created as `"Amount"`. The name keeps the case it was created with, and that is the
case written to the output CSV and to Storage. See DuckDB's
[Rules for Case-Sensitivity](https://duckdb.org/docs/stable/sql/dialect/keywords_and_identifiers).

Consequences:
- Two names that differ only in case (`"Id"` and `"ID"`) are the same identifier: a table definition
  with both fails, and `CREATE TABLE ... AS SELECT` renames the second one (`ID_1`).
- Map keys are the exception: `MAP` keys are case-sensitive (`STRUCT` keys are not).

### Type Casting Patterns

For non-typed Storage tables, use safe casting patterns:

```sql
-- Safe: handles empty strings without errors
TRY_CAST(NULLIF("column", '') AS DATE)
TRY_CAST(NULLIF("column", '') AS DOUBLE)
TRY_CAST(NULLIF("column", '') AS INT)

-- Shorthand type cast
"column"::BOOLEAN
"column"::INTEGER

-- Regular cast
CAST("column" AS DECIMAL)
```

**Pattern:** `TRY_CAST(NULLIF("col", '') AS TYPE)` --- converts empty strings to `NULL` before
casting, avoiding errors on empty values.

### Memory Management for Large Datasets

For datasets > 10 GB, configure on-disk processing:

```sql
PRAGMA memory_limit='8GB';
PRAGMA temp_directory='/tmp/duckdb_temp';
PRAGMA threads=4;
PRAGMA enable_object_cache;
```

## Snowflake to DuckDB Migration

### Data Type Mapping

| Snowflake | DuckDB | Notes |
|---|---|---|
| `VARIANT` | `JSON` or `VARCHAR` | Semi-structured data |
| `ARRAY` | `LIST` | Native arrays |
| `OBJECT` | `STRUCT` or `JSON` | Nested objects |
| `INTEGER` | `INTEGER` | Same |
| `VARCHAR` | `VARCHAR` | Same |
| `TIMESTAMP` | `TIMESTAMP` | Same |

### SQL Function Differences

| Category | Snowflake | DuckDB |
|---|---|---|
| Null handling | `NVL(a, b)` | `COALESCE(a, b)` |
| Conditionals | `IFF(cond, a, b)` | `CASE WHEN cond THEN a ELSE b END` |
| Date add | `DATEADD(day, 7, date)` | `date + INTERVAL '7 days'` |
| Date diff | `DATEDIFF(day, d1, d2)` | `date_diff('day', d1, d2)` |
| String agg | `LISTAGG(...) WITHIN GROUP (ORDER BY ...)` | `STRING_AGG(...)` |
| Transient tables | `CREATE TRANSIENT TABLE` | Not supported (use regular or TEMP) |

### Case Migration

Snowflake folds unquoted identifiers to **UPPERCASE** and treats quoted ones as case-sensitive;
DuckDB keeps the case as written and matches case-insensitively. So migrated SQL usually still
*resolves*, but its **output names change**:

- `SELECT amount AS revenue` produces column `REVENUE` in Snowflake and `revenue` in DuckDB;
  unquoted `CREATE TABLE MyOut` produces `MYOUT` vs `MyOut`. Check that output column names
  still match the existing destination tables and whatever reads them downstream.
- Snowflake SQL that relies on `"Id"` and `"ID"` being different columns breaks: in DuckDB they collide.

`QUALIFY` works in DuckDB as in Snowflake; no rewrite needed.

### Temporary Table Differences

- **Snowflake:** Temp tables can be in any schema
- **DuckDB:** Temp tables ALWAYS in `temp.main` schema (cannot specify another)
- **Both:** Auto-drop after session end
- **DuckDB name collision:** Temp table has priority over regular table with same name.
  Access regular table via `memory.main.table_name`

### Automatic Migration

**Transformation Migration Component** (`keboola.app-transformation-migration`):
- Experimental component that automates Snowflake → DuckDB migration
- Handles SQL dialect translation via SQLGlot
- Preserves input/output table mappings and runtime settings
- If translation fails for a code block, original SQL is preserved as comments

Review and test the migrated SQL before using it in production. The usual breakages are case of
output names, unsupported Snowflake-specific functions, data types, and column aliases in GROUP BY.

## Examples

- `references/crm-example.md` --- a CRM (HubSpot) transformation with the safe casting pattern.

## Reference Links

- [DuckDB Official](https://duckdb.org/)
- [SQLGlot](https://github.com/tobymao/sqlglot) --- SQL transpilation
- [DuckDB Snowflake Extension](https://duckdb.org/community_extensions/extensions/snowflake) --- for local development
- [Component README](https://github.com/keboola/component-duckdb-transformation/blob/main/README.md)
- [Migration Component README](https://github.com/keboola/component-transformation-migration/blob/main/README.md)
- [Keboola DuckDB Documentation](https://help.keboola.com/transformations/duckdb/)
