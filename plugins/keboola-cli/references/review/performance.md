# Performance review checklist

## Goal

1. Analyze job execution history to identify slow, failing, and inefficient components
2. Review SQL for performance anti-patterns
3. Assess incremental loading coverage
4. Evaluate flow parallelization opportunities
5. Review backend sizing and resource utilization
6. Produce a prioritized optimization roadmap

## Where to look

1. **Get project context**: Call `get_project_info` for backend type, region, project scale
2. **Job history analysis**: Call `get_jobs` with various filters:
   - All jobs sorted by duration (longest first): `sort_by="durationSeconds"`, `sort_order="desc"`
   - Failed jobs: `status="error"`
   - Recent jobs: default sort to see current patterns
3. **Get detailed job info**: For the slowest/failing jobs, call `get_jobs` with specific `job_ids` to get full details
4. **Component analysis**: Call `get_configs` to understand all components and their settings
5. **Table analysis**: Call `get_tables` to check row counts, data sizes
6. **Flow analysis**: Call `get_flows` to understand orchestration structure and parallelism
7. **SQL review**: Read all transformation SQL for performance anti-patterns

## Performance Checklist

### 1. Job Execution Analysis (CRITICAL)

**Duration analysis**:
- Identify the TOP 10 slowest jobs by duration
- Calculate average/P90/P99 durations per component
- Identify jobs with high variance (sometimes fast, sometimes slow)
- Flag any job taking more than 30 minutes
- Flag any job taking more than 10x the average for its type

**Failure analysis**:
- Identify components with highest failure rates
- Categorize failures: timeout, OOM, SQL error, source unavailable, permission denied
- Check for cascading failures (one failure triggering others)
- Calculate MTTR (mean time to recovery) for critical pipelines

**Execution patterns**:
- How often does the full pipeline run?
- Are there unnecessary runs (daily when weekly would suffice)?
- Are there concurrent runs competing for resources?
- Time-of-day patterns: do jobs run during peak/off-peak?

### 2. SQL Performance Anti-patterns (CRITICAL)

**Query structure**:
- `SELECT *` instead of explicit columns (forces full table scan)
- Missing WHERE clauses on large tables
- Cartesian products (missing or incorrect JOIN conditions)
- Correlated subqueries that could be JOINs or CTEs
- DISTINCT used to mask duplicate join issues
- ORDER BY without LIMIT on large result sets

**Join optimization**:
- Join order: largest table first or smallest?
- Missing join predicates causing data explosion
- Multiple joins to same table that could be consolidated
- LEFT JOINs where INNER JOIN would suffice (fewer rows to process)

**Aggregation**:
- GROUP BY on high-cardinality columns
- Multiple aggregations that could be combined
- HAVING vs WHERE misuse (filter before aggregation where possible)

**Window functions**:
- Repeated PARTITION BY clauses that process same data multiple times
- ROW_NUMBER() for deduplication on large tables (consider QUALIFY)
- Missing QUALIFY clause (Snowflake-specific optimization)

**Data type issues**:
- Implicit type conversions in JOIN/WHERE conditions
- String comparison on numeric columns
- CAST in WHERE/JOIN clauses (prevents index/clustering use)

**Snowflake-specific**:
- Missing CLUSTER BY on large tables with selective queries
- Unnecessary FLATTEN operations
- COPY INTO vs INSERT INTO for large loads
- VARIANT column querying without proper path extraction

### 3. Incremental Loading Assessment (HIGH)

For EVERY transformation and writer:
- **Current state**: Full load or incremental?
- **Should be incremental?**: Based on table size and update frequency
- **Primary key defined?**: Required for incremental loading
- **"Data Changed in Last" filter**: Used in input mappings?
- **_timestamp column**: Leveraged for change detection?

**Scoring**:
- Tables > 100K rows without incremental loading = HIGH priority
- Tables > 1M rows without incremental loading = CRITICAL priority
- Writers doing full replace on large tables = HIGH priority

### 4. Flow Parallelization (HIGH)

**Current orchestration**:
- How many phases? How many tasks per phase?
- Which tasks run sequentially that could run in parallel?
- Are independent extractors grouped for parallel execution?
- Are independent transformations in separate phases for parallelism?

**Dependency analysis**:
- Map actual data dependencies between tasks
- Identify tasks in sequential phases that have no data dependency
- Calculate potential time savings from parallelization

**Optimization opportunities**:
- Group independent extractors into single phase (parallel)
- Split transformation phases by dependency chain
- Move writers to separate phase from transformations
- Enable "Continue on Failure" for non-critical tasks

### 5. Backend Sizing (MEDIUM)

**Transformation sizing**:
- Are transformations using appropriate Snowflake warehouse size (XS/S/M/L)?
- Are there small transformations on large warehouses (waste)?
- Are there large transformations on small warehouses (slow)?
- Auto-suspend and auto-resume settings appropriate?

**Data volume assessment**:
- Total data volume across all buckets
- Growth rate (compare table sizes over time if possible)
- Largest tables and their access patterns
- Temporary/staging tables that persist unnecessarily

### 6. Extractor Efficiency (MEDIUM)

- Are extractors using incremental fetch where available?
- Are extractors pulling unnecessary columns/tables?
- Are API extractors paginating efficiently?
- Are database extractors using change detection (CDC, timestamp)?
- Could multiple small extractor configs be consolidated?

### 7. Writer Efficiency (MEDIUM)

- Write mode: incremental vs full replace
- Are writers pushing full tables when only deltas changed?
- Are there redundant writers (same data to same destination)?
- Batch size and concurrency settings optimized?

### 8. Resource Waste (LOW)

- Disabled components still consuming config storage
- Test/debug transformations left enabled
- Duplicate configurations doing the same work
- Abandoned tables in storage (no reader, no writer)
- Shared code that's defined but never used

## Optimization Impact Scoring

For each recommendation, estimate:
- **Time saved**: Minutes/hours per pipeline run
- **Cost saved**: Reduced compute/storage
- **Effort required**: Hours to implement
- **Risk**: Low/Medium/High (chance of breaking something)

Priority = (Time saved * Frequency) / (Effort * Risk)

## Validation Queries

```sql
-- Check table sizes for incremental loading priority
SELECT
    COUNT(*) AS row_count
FROM "database"."schema"."large_table"
LIMIT 1

-- Check for expensive operations in query profile
-- (Can only assess from SQL patterns, not actual EXPLAIN plans)
```
