# Template readiness review checklist

**Applies when**: The user asks for it, or the project is meant to be reused for other clients or projects.

**Scope**: Whether a new project can be created from this one by supplying values instead of editing code, and what has to change first. Answer: what share is generic vs client-specific, what has to be parameterized, which variables the template needs, and what blocks it today. For a domain-specific template, also use that domain's example (for finance: the "Finance template example" in `financial-logic`).

**Evidence**: Local: all SQL and `config.json`. Live (if available): `query_data` on config and mapping tables.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here. Hardcoded values are findings in `sql-quality`; here they are counted toward the score and the variable inventory, not reported again.

## 1. Client-specific values

Find values that change per client: entity and company names or ids, codes and hierarchies (accounts, products, regions), currencies, calendars and periods, rates and thresholds, id lists in filters, email addresses, connection details, bucket names that name a client.

```
WHERE.*=\s*'[A-Z].*'      # string filters
WHERE.*IN\s*\(.*\)        # IN lists
BETWEEN\s*'\d{4}          # date ranges
=\s*\d+\.\d+              # rates
```

For each: what it is, where (file:line), how often, and what it should become: a Keboola variable, a config row, a mapping or config table, or a shared code parameter.

## 2. Component classification

| Class | Meaning | In the template |
|-------|---------|-----------------|
| Generic | Same for every client | As-is |
| Parameterizable | Same structure, other values | With variables |
| Client-specific | Only this client needs it | Optional module |
| Reference-only | Tied to this client's data | Left out |

Typical: staging and cleaning are generic; business logic is parameterizable through mapping tables; extractor and writer credentials and endpoints are parameterizable; schedules are parameterizable; client reports are optional modules.

## 3. Config and mapping tables

Client values belong in tables or variables the code reads, not in the code. For each such table: does it exist, do the transformations actually read it, does it cover every client value, and can a new client fill it from a simple input (CSV, form)? List the tables that are missing.

## 4. Variable inventory

| Variable | Type | Example | Used in | Supplied by |
|----------|------|---------|---------|-------------|

## 5. Score

| Area | Weight | Score 0-100 |
|------|--------|-------------|
| Hardcoded values eliminated | 25% | |
| Config and mapping tables complete | 20% | |
| Components classified | 15% | |
| Metrics definable without SQL (`semantic-layer`, generation readiness) | 20% | |
| Variable inventory complete | 10% | |
| Descriptions | 10% | |

80-100 ready; 60-79 specific gaps; 40-59 significant work; below 40 restructuring needed. The score goes into the report's dimension notes.

## 6. Blockers

Report each blocker as a finding: cannot templatize without fixing it is Critical or High; works but fragile is Medium; improves quality is Low.
