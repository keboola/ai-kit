# SQL quality review checklist

**Applies when**: Always (any SQL transformation).

**Scope**: SQL correctness, safety and maintainability in transformation code. Query cost belongs to `performance`.

**Backend**: the rules below are written for Snowflake. For DuckDB transformations use the dialect notes in the `duckdb-transformation` skill (case sensitivity, `TRY_CAST`, quoting) instead.

**Evidence**: Local: transformation `*.sql` and their `config.json` mappings. Live: not needed.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading and flow parallelism: performance; credentials and PII: security) is reported there, not here.

## SQL Quality Checklist

### Critical Issues
- **SELECT ***: Flag every instance. Must explicitly list needed columns to prevent schema change issues
- **Hardcoded FQN**: Flag `"database"."schema"."table"` patterns (breaks portability across projects)
- **Hardcoded project IDs**: Flag `KBC_*_XXXX` or project-specific patterns
- **Cartesian joins**: Missing ON clause in JOINs
- **Missing input/output mappings**: SQL references tables not in mappings

### High Issues
- **Hardcoded business values**: Years, vendor IDs, rates, date ranges that should be in mapping tables or variables
- **Missing NULL handling**: Division without NULLIF, string ops without COALESCE
- **Unsafe type casting**: CAST instead of TRY_CAST, `::DATE` instead of TRY_TO_DATE
- **Duplicate code**: Same logic repeated across multiple transformations (should use shared codes)
- **Missing primary keys**: Output tables without defined PKs

### Medium Issues
- **SQL keyword casing**: Keywords should be UPPERCASE (SELECT, FROM, WHERE, JOIN, etc.)
- **Table name quoting**: Snowflake requires double-quoted table names for case sensitivity
- **Code blocks over 500 lines**: Should be split into logical steps
- **Dead code**: Commented-out SQL blocks, unused CTEs
- **Missing comments**: Complex business logic without explanation
- **Inconsistent column naming**: Mixed patterns (camelCase vs snake_case, inconsistent prefixes)

### Low Issues
- **Overly nested CASE statements**: 3+ levels deep
- **Non-optimized window functions**: Repeated PARTITION BY that could be consolidated
- **Inconsistent comment style**: Mixed formats within same file
- **Unused columns**: Selected but never used downstream

## SQL Standards Reference

```sql
-- GOOD: Explicit columns, uppercase keywords, proper NULL handling, double-quoted table names
SELECT
    t.id,
    t.name,
    COALESCE(t.amount, 0) AS amount,
    TRY_TO_DATE(t.date_string, 'YYYY-MM-DD') AS parsed_date
FROM "transactions" t
LEFT JOIN "customers" c ON t.customer_id = c.id
WHERE t.status = 'active'
  AND t.created_at >= '2024-01-01';

-- BAD: SELECT *, lowercase keywords, no NULL handling, unquoted table names
select * from transactions t
left join customers c on t.customer_id = c.id
where t.status = 'active';
```

## Mapping Table Pattern (flag when missing)

```sql
-- GOOD: Read from mapping table
SELECT je.*, cfg.fiscal_year_start
FROM "journal_entries" je
CROSS JOIN "DC_CONFIG" cfg
WHERE je.posting_date >= cfg.fiscal_year_start;

-- BAD: Hardcoded values
SELECT je.*, '2024-01-01' AS fiscal_year_start
FROM "journal_entries" je
WHERE je.posting_date >= '2024-01-01';
```

## Error Handling Standards

```sql
-- GOOD
COALESCE(amount, 0)
NULLIF(divisor, 0)  -- Prevent division by zero
TRY_CAST(value AS NUMBER(18,2))
TRY_TO_DATE(date_string)

-- BAD
CAST(amount AS NUMBER)  -- Fails on bad data
date_string::DATE       -- Fails on bad format
amount / quantity       -- Division by zero possible
```
