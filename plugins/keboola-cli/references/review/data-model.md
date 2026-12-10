# Data model architecture review checklist

**Applies when**: Always.

**Scope**: Bucket and table structure, naming, layering and dimensional design; propose renames and restructuring as a Current -> Proposed table.

**Evidence**: Local: transformation SQL and mappings. Live (if available): `get_buckets`, `get_tables` (columns, PKs), `query_data` to check grain.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here.

Judge the project against its own conventions first: consistency matters more than any particular style. Propose a convention only where there is none.

## Analysis Checklist

### 1. Buckets
- Named by source system (`in.c-<source>`) and purpose (`out.c-<purpose>`), not random ids (`in.c-123456789`) or generic names (`out.c-output`)
- Grouped by domain or layer, with descriptions

### 2. Tables and columns
- One table-name convention (for example `FT_` facts, `DIM_` dimensions, `STG_` staging), applied everywhere
- Consistent key names (`<table>_id`), date names (`_date` vs `_at`), booleans (`is_` / `has_`)
- No reserved words, spaces, unclear abbreviations or mixed case styles

### 3. Dimensional model
- **Facts**: a stated grain (what one row is), numeric measures, keys to dimensions; additive vs semi-additive measures known
- **Dimensions**: business key, descriptive attributes, history handling (SCD type) where values change, hierarchies modeled
- **Schema**: no fact-to-fact joins; dimensions shared across facts; bridge tables for many-to-many
- **Gaps**: missing dimensions (time, currency, geography) or facts for a business process the outputs report on

### 4. Layers
- Raw (as extracted) -> staging (cleaned, typed, deduplicated) -> core (business entities) -> mart (built for one consumer)
- Layers visible in buckets; transformations that skip a layer or read from a later one

### 5. Types
- The same kind of value has the same type everywhere (ids, amounts as decimals, dates as dates, timestamps with a deliberate time-zone choice, booleans)
- No numbers or dates stored as strings

## Redesign proposal

Put a concrete proposal in the report's dimension notes:

```markdown
### Buckets
| Current | Proposed | Rationale |
|---------|----------|-----------|

### Tables
| Current | Proposed | Layer | Rationale |
|---------|----------|-------|-----------|

### Missing elements
- DIM_CURRENCY: needed for multi-currency reporting

### Layers
[Source] --> [Staging] --> [Core] --> [Mart]
```
