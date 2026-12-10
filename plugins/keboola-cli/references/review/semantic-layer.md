# Semantic layer review checklist

**Applies when**: The project defines its metrics somewhere: a Keboola semantic model, or a metric/glossary table, definition files, or a BI or app layer that holds metric formulas.

**Scope**: Whether every metric the outputs compute is defined, every defined metric is computed, and the two agree.

**Evidence**: Find the definitions in this order and use the first source that has them:
1. **Keboola semantic layer** (live): `search_semantic_context` to find models, then `get_semantic_context` for metrics, datasets, relationships, glossary terms and constraints. Each dataset carries its `tableId`; each metric carries its SQL. `validate_semantic_query` flags transformation SQL whose joins or aggregates contradict the model.
2. **A metric table** in Storage (live): `search` and `get_tables` to find it, `query_data` to read it.
3. **Files in the project** (local): definition files, metric formulas in app code, documented metrics in descriptions.

If none exists, skip the dimension and say so; a project that would need one gets a single finding, not one per metric.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here.

## Checks

### 1. Definitions vs. code
- Every defined metric: is it computed somewhere, and does that SQL match the definition's formula? A contradiction is Critical.
- Every metric computed in transformation SQL: is it defined? Undefined metrics on reported outputs are High.
- Datasets that point at tables or columns that no longer exist (compare `tableId` with `get_tables`).
- Joins in the code that the model's relationships don't define.

### 2. Definition quality
Each metric has a business name, a plain-language description, a formula, a unit, an aggregation and a grain. Missing formula, aggregation or grain is High; missing description or unit is Medium.

### 3. Consistency
- Same name, different formula; same formula under several names; duplicates
- Definitions that are stale (the code changed, the definition didn't) or deprecated but still used
- Metrics outside any group or model

### 4. Generation readiness
For template projects (`template-readiness` uses this result): could a new metric be added by defining it, without editing SQL? It needs the formula in a machine-readable form, source tables and columns, the output target, and metric-to-metric dependencies.
