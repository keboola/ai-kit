# SQL quality review checklist

**Applies when**: Always (any SQL transformation).

**Scope**: SQL correctness, safety and maintainability in transformation code. Query cost belongs to `performance`.

**Backend**: the checks hold for any backend; the syntax that differs (safe casts, quoting, case) is in [backends.md](backends.md), keyed on the transformation's backend.

**Evidence**: Local: transformation `*.sql` and their `config.json` mappings. Live: not needed.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides, and a check another dimension owns (see the ownership list in `/kbc-review`) is reported there, not here.

## SQL Quality Checklist

### Critical Issues
- **SELECT ***: Flag every instance. Must explicitly list needed columns to prevent schema change issues
- **Hardcoded fully qualified names or project ids**: table names that include the project's database, schema or dataset (shapes in [backends.md](backends.md)); they break when the project is copied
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

### Low Issues
- **Keyword casing**: inconsistent within the project
- **Overly nested CASE statements**: 3+ levels deep
- **Unused columns**: Selected but never used downstream
