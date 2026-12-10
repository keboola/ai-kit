# Data quality review checklist

**Applies when**: Live data is available. Without it, skip this dimension.

**Scope**: The stored data itself: NULL rates, duplicates, freshness, type issues, referential integrity, row-count anomalies.

**Evidence**: Live: `get_tables` (row counts, PKs, last import), `query_data`.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here.

## Query rules

- Read-only: never modify data.
- `LIMIT` every query; get the fully qualified name from `get_tables` first.
- Write the SQL for the project's storage backend ([backends.md](backends.md)): quoting, safe casts and date functions differ.

## Checks

### 1. NULLs
For key tables, the NULL share of primary keys (should be 0), foreign keys (high = broken relationships) and business-critical columns (amounts, dates, statuses):
```sql
SELECT COUNT(*) AS total_rows,
       COUNT("col") AS non_null,
       100.0 * (COUNT(*) - COUNT("col")) / NULLIF(COUNT(*), 0) AS null_pct
FROM <table>
```

### 2. Duplicates
For tables with a primary key:
```sql
SELECT "pk", COUNT(*) AS cnt FROM <table> GROUP BY "pk" HAVING COUNT(*) > 1 LIMIT 10
```

### 3. Freshness
- Last import of each table against how often its source should refresh
- Latest value of the main date column: stale data that still imports
- Tables in one pipeline with incompatible freshness (facts from today joined to a mapping or dimension table from months ago: stale dimensions applied to new rows fail silently)

### 4. Referential integrity
Fact rows whose foreign key has no match in the dimension:
```sql
SELECT COUNT(*) AS orphans
FROM <fact> f LEFT JOIN <dim> d ON f."dim_id" = d."id"
WHERE d."id" IS NULL
```

### 5. Values and types
- Unexpected values in categorical and status columns (`GROUP BY` with counts)
- Numbers or dates stored as strings; declared type vs actual content

### 6. Row counts
- Empty tables, and tables with far fewer rows than their sources suggest
- Sudden drops or jumps between imports
