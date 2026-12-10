# Data quality review checklist

**Applies when**: Live data is available. Without it, skip this dimension.

**Scope**: The stored data itself: NULL rates, duplicates, freshness, type issues, referential integrity, row-count anomalies.

**Evidence**: Live: `get_tables` (row counts, PKs, last import), `query_data`, `get_jobs`.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading and flow parallelism: performance; credentials and PII: security) is reported there, not here.

## Data Quality Checks

### 1. NULL Analysis
For key tables, run queries like:
```sql
SELECT
    COUNT(*) AS total_rows,
    COUNT("column_name") AS non_null_count,
    ROUND(100.0 * (COUNT(*) - COUNT("column_name")) / NULLIF(COUNT(*), 0), 2) AS null_pct
FROM "database"."schema"."table"
LIMIT 1
```
Focus on:
- Primary key columns (should be 0% NULL)
- Foreign key columns (high NULL = broken relationships)
- Critical business columns (amounts, dates, statuses)

### 2. Duplicate Detection
For tables with defined primary keys:
```sql
SELECT "pk_column", COUNT(*) AS cnt
FROM "database"."schema"."table"
GROUP BY "pk_column"
HAVING COUNT(*) > 1
LIMIT 10
```

### 3. Data Freshness (common implementation pitfall)

Source ERP systems update at varying frequencies. This is one of the most common issues in financial implementations.

- Compare table last-updated timestamps against expected refresh frequency
- Check if date columns have recent data or are stale
```sql
SELECT
    MIN("date_column") AS earliest,
    MAX("date_column") AS latest,
    DATEDIFF('day', MAX("date_column"), CURRENT_DATE()) AS days_since_latest
FROM "database"."schema"."table"
LIMIT 1
```

**Expected refresh patterns by source type**:
- ERP GL data (NetSuite, SAP, Oracle, D365): daily or near real-time
- Budget/forecast data: weekly to monthly (often only after budget cycles)
- CRM data (Salesforce): daily
- Mapping/dimension tables (COA, entities): infrequent but critical when stale
- Exchange rates: daily (stale rates = wrong currency conversion)

**Key freshness checks**:
- Are dimension tables (COA mapping, entity hierarchy) current? Stale dimensions applied to new transactions cause silent errors
- Is budget data from the current fiscal year or still showing last year's budget?
- Do all source tables in a pipeline have compatible freshness? (e.g., actuals from today but COA from 6 months ago)
- Month-end close: is data provisional or final? Flag if close status is not tracked

### 4. Referential Integrity
Check foreign key relationships between fact and dimension tables:
```sql
SELECT COUNT(*) AS orphan_count
FROM "fact_table" f
LEFT JOIN "dim_table" d ON f."dim_id" = d."id"
WHERE d."id" IS NULL
LIMIT 1
```

### 5. Value Distribution
For categorical/status columns, check for unexpected values:
```sql
SELECT "status_column", COUNT(*) AS cnt
FROM "database"."schema"."table"
GROUP BY "status_column"
ORDER BY cnt DESC
LIMIT 20
```

### 6. Data Type Consistency
- Compare declared column types (from `get_tables`) against actual data patterns
- Check for numeric data stored as VARCHAR
- Check for date strings that should be DATE type

### 7. Row Count Anomalies
- Tables with 0 rows (empty)
- Tables with very few rows (< 10) that seem like they should have more
- Unusually large tables that might need partitioning or incremental loading

### 8. Job Execution History
Using `get_jobs`:
- Recent failures and their frequency
- Long-running jobs that might need optimization
- Jobs that haven't run recently (stale pipelines)

## Query rules

- Always use `LIMIT` in queries to avoid pulling too much data
- Use `get_tables` with `table_ids` to get the fully qualified database name before querying
- Check the SQL dialect from `get_project_info` (Snowflake vs BigQuery) and adjust syntax
- Use TRY_CAST for safe type conversions in queries
- Do not modify any data - this is read-only analysis
