# SQL quality review checklist

**Applies when**: Always (any SQL transformation).

**Scope**: SQL correctness, safety and maintainability in transformation code. Query cost belongs to `performance`.

**Backend**: the checks hold for any backend; the syntax that differs (safe casts, quoting, case) is in [backends.md](backends.md), keyed on the transformation's backend.

**Evidence**: Local: transformation `*.sql` and their `config.json` mappings. Live: not needed.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here.

## SQL Quality Checklist

### Critical Issues
- **SELECT ***: Flag every instance. Must explicitly list needed columns to prevent schema change issues
- **Hardcoded FQN**: Flag `"database"."schema"."table"` patterns (breaks portability across projects)
- **Hardcoded project IDs**: Flag `KBC_*_XXXX` or project-specific patterns
- **Cartesian joins**: Missing or incomplete ON clause in JOINs

### High Issues
- **Hardcoded business values**: Years, IDs, rates, date ranges that should come from a config or mapping table, or a Keboola variable
- **Missing NULL handling**: Division without NULLIF, string ops without COALESCE
- **Unsafe type casting**: a cast that fails on bad source data instead of the backend's safe cast
- **Duplicate code**: Same logic repeated across multiple transformations (should use shared codes)
- **DISTINCT hiding a bad join**: DISTINCT added to remove rows a join duplicated

### Medium Issues
- **Identifier case and quoting**: names that only resolve because of the backend's case rules, or would break on another backend
- **Code blocks over 500 lines**: Should be split into logical steps
- **Dead code**: Commented-out SQL blocks, unused CTEs
- **Missing comments**: Complex business logic without explanation
- **Inconsistent column naming**: Mixed patterns (camelCase vs snake_case, inconsistent prefixes)

### Low Issues
- **Keyword casing**: inconsistent within the project
- **Overly nested CASE statements**: 3+ levels deep
- **Unused columns**: Selected but never used downstream

## Example

```sql
-- GOOD: explicit columns, NULL handling, safe division, values from a config table
SELECT
    t.id,
    COALESCE(t.amount, 0) AS amount,
    t.amount / NULLIF(t.quantity, 0) AS unit_price
FROM "transactions" t
CROSS JOIN "config" cfg
WHERE t.created_at >= cfg.reporting_start;

-- BAD: SELECT *, division by zero possible, hardcoded date
SELECT *, amount / quantity AS unit_price
FROM transactions
WHERE created_at >= '2024-01-01';
```
