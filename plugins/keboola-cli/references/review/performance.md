# Performance review checklist

**Applies when**: Always for SQL and flow structure; the job-history part needs live data.

**Scope**: Runtime and cost: slow or failing jobs, expensive SQL, missing incremental loads, flow parallelism, backend sizing. Style and correctness of SQL belong to `sql-quality`.

**Backend**: clustering, partitioning and sizing differ per backend; use [backends.md](backends.md) for the transformation's backend.

**Evidence**: Local: SQL, flow configs, mappings. Live (if available): `get_jobs` sorted by duration and filtered by error, `get_tables` for row counts.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here.

## Performance Checklist

### 1. Job history (live)
- Slowest jobs, and jobs whose duration varies a lot or keeps growing
- Components with the highest failure rate; group failures by cause (timeout, out of memory, SQL error, source unavailable, permissions) and note cascades
- Pipelines that haven't run recently, or run more often than their sources change
- Concurrent runs competing for the same backend

### 2. Expensive SQL
- Missing filters on large tables; filters applied after an aggregation instead of before
- Joins that multiply rows (missing predicates, many-to-many)
- The same large table read or windowed repeatedly where one pass would do
- Functions or casts on join and filter columns that defeat clustering or partition pruning
- `ORDER BY` without a reason on large intermediate tables
- Backend-specific items from [backends.md](backends.md) (clustering, partitioning, deduplication)

### 3. Incremental loading
For every transformation, extractor and writer on a large or growing table:
- Full load where an incremental one would do (input mapping "data changed in last", `_timestamp`, source-side incremental fetch, CDC)
- Incremental output without a primary key (duplicates every run)
- Writers doing a full replace when only deltas changed

Hints: tables over 100K rows without incremental loading are High, over 1M Critical.

### 4. Flow parallelism
- Tasks in sequential phases with no data dependency between them
- Independent extractors not grouped into one phase
- Writers sharing a phase with transformations they don't depend on
- "Continue on failure" missing on non-critical tasks that block the rest

### 5. Backend sizing
- Transformations on a backend size that doesn't match their data volume (see [backends.md](backends.md))
- Staging or temporary tables that persist and are re-processed every run

### 6. Resource waste
- Test or debug configurations left in flows
- Configurations doing the same work twice
- Extractors pulling tables or columns nothing downstream uses
