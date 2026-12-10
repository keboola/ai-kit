# Data quality review checklist

## Goal

Go through the actual storage (buckets, tables, data) in the live Keboola project and produce a data quality report covering NULL rates, duplicates, stale data, type issues, referential integrity, and storage utilization.

## Where to look

1. **Get project context**: Call `get_project_info` to understand the project (SQL dialect, backend)
2. **List all buckets**: Call `get_buckets` to get full storage inventory
3. **List all tables**: For each bucket, call `get_tables` with `bucket_ids` to get table metadata (columns, types, row counts, primary keys)
4. **Identify key tables**: Focus on fact tables, dimension tables, and output tables
5. **Run quality checks**: Use `query_data` to run SQL queries against the live data
6. **Check job history**: Call `get_jobs` to assess data freshness and failure patterns

## Data Quality Checks

### 1. Storage Overview
For each bucket and table, collect:
- Row count
- Column count
- Primary key definition
- Last update timestamp
- Data size (if available)

### 2. NULL Analysis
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

### 3. Duplicate Detection
For tables with defined primary keys:
```sql
SELECT "pk_column", COUNT(*) AS cnt
FROM "database"."schema"."table"
GROUP BY "pk_column"
HAVING COUNT(*) > 1
LIMIT 10
```

### 4. Data Freshness (common implementation pitfall)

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

### 5. Referential Integrity
Check foreign key relationships between fact and dimension tables:
```sql
SELECT COUNT(*) AS orphan_count
FROM "fact_table" f
LEFT JOIN "dim_table" d ON f."dim_id" = d."id"
WHERE d."id" IS NULL
LIMIT 1
```

### 6. Value Distribution
For categorical/status columns, check for unexpected values:
```sql
SELECT "status_column", COUNT(*) AS cnt
FROM "database"."schema"."table"
GROUP BY "status_column"
ORDER BY cnt DESC
LIMIT 20
```

### 7. Data Type Consistency
- Compare declared column types (from `get_tables`) against actual data patterns
- Check for numeric data stored as VARCHAR
- Check for date strings that should be DATE type

### 8. Row Count Anomalies
- Tables with 0 rows (empty)
- Tables with very few rows (< 10) that seem like they should have more
- Unusually large tables that might need partitioning or incremental loading

### 9. Job Execution History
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
