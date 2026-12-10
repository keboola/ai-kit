# Semantic layer review checklist

## Goal

1. Verify that the semantic layer (DC_METRIC, metric_group tables) is complete and correct
2. Cross-reference metric definitions against actual transformation SQL
3. Identify metrics computed in SQL but missing from the semantic layer
4. Identify metrics defined in the semantic layer but not computed anywhere
5. Assess readiness for metric-driven transformation generation (future goal: define custom metrics in the glossary and auto-generate transformations)

## Context

The semantic layer is the business glossary where all metrics, KPIs, and calculated measures are defined. For future implementations, the vision is that client-specific custom metrics could be described purely in this semantic layer (DC_METRIC, metric_group), and transformations would be auto-generated from those definitions.

This review validates the current state and assesses how close the project is to that vision.

## Where to look

1. **Get project context**: Call `get_project_info`
2. **Find semantic tables**: Use `search` with patterns like `DC_METRIC`, `metric`, `glossary`, `metric_group` to locate all semantic layer tables
3. **Get table details**: Call `get_tables` with the found table IDs to get columns, types, and PKs
4. **Query metric definitions**: Use `query_data` to read all metric definitions from DC_METRIC and metric_group tables
5. **Read transformation SQL**: Read all SQL files locally to find every calculated metric/KPI
6. **Cross-reference**: Match metric definitions against actual computations
7. **Assess completeness**: Identify gaps in both directions

## Semantic Layer Checks

### 1. Metric Definition Completeness
For each metric in DC_METRIC / metric_group:
- **Name**: Clear, business-friendly name?
- **Description**: Explains what the metric measures in plain language?
- **Formula/Calculation**: SQL formula or business rule documented?
- **Unit**: Currency, percentage, count, ratio, etc.?
- **Aggregation type**: SUM, AVG, COUNT, MIN, MAX, WEIGHTED_AVG?
- **Grain**: At what level is this metric calculated? (monthly, daily, per-entity, etc.)
- **Source tables**: Which tables feed into this metric?
- **Owner/Domain**: Which business area owns this metric?

### 2. Cross-Reference: Definitions vs Actual SQL
For each metric defined in the semantic layer:
- Is it actually computed in a transformation? Where?
- Does the SQL implementation match the documented formula?
- Are there discrepancies between definition and implementation?

For each metric computed in transformation SQL:
- Is it defined in DC_METRIC / metric_group?
- If not, flag as "undocumented metric"

### 3. Metric Groups / Hierarchy
- Are metrics properly grouped (Revenue metrics, Cost metrics, Profitability, etc.)?
- Is the hierarchy consistent and complete?
- Are there orphan metrics not in any group?
- Are group names business-friendly?

### 4. Metric Consistency
- Same metric calculated differently in different places?
- Naming conflicts (same name, different formula)?
- Duplicate metric definitions?
- Deprecated metrics still defined but no longer computed?

### 5. Readiness for Metric-Driven Generation
Assess whether the semantic layer is structured enough to auto-generate transformations:
- **Formula field**: Is the SQL formula stored in a queryable format?
- **Input mapping**: Are source tables/columns referenced?
- **Output mapping**: Is the target table/column defined?
- **Dependencies**: Are metric-to-metric dependencies captured?
- **Parameters**: Are configurable values (thresholds, filters) parameterized?
- **Completeness**: What percentage of actual metrics are in the glossary?

### 6. Common Semantic Layer Issues

#### Critical
- Metrics computed in SQL but completely missing from glossary
- Metric definition contradicts actual SQL implementation
- Same metric name used for different calculations

#### High
- Missing formula/calculation description
- Incomplete metric groups (some metrics ungrouped)
- Missing aggregation type or grain definition
- Stale definitions (metric was changed in SQL but glossary not updated)

#### Medium
- Missing descriptions or unclear naming
- Inconsistent naming patterns across metrics
- Missing unit or domain information
- Metrics defined but never used in any output/dashboard

#### Low
- Minor description improvements
- Sorting/ordering of metric groups
- Missing owner/steward information

## Validation Queries

```sql
-- List all metrics
SELECT * FROM "DC_METRIC" ORDER BY "metric_group", "metric_name" LIMIT 200

-- List metric groups
SELECT * FROM "metric_group" ORDER BY "group_name" LIMIT 50

-- Check for duplicate metric names
SELECT "metric_name", COUNT(*) AS cnt
FROM "DC_METRIC"
GROUP BY "metric_name"
HAVING COUNT(*) > 1
LIMIT 20

-- Check for metrics without descriptions
SELECT "metric_name", "description"
FROM "DC_METRIC"
WHERE "description" IS NULL OR TRIM("description") = ''
LIMIT 50
```
