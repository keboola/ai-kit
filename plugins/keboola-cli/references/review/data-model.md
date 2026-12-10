# Data model architecture review checklist

**Applies when**: Always.

**Scope**: Bucket and table structure, naming, layering and dimensional design; propose renames and restructuring as a Current -> Proposed table.

**Evidence**: Local: transformation SQL and mappings. Live (if available): `get_buckets`, `get_tables` (columns, PKs), `query_data` to check grain.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading and flow parallelism: performance; credentials and PII: security) is reported there, not here.

## Analysis Checklist

### 1. Bucket Structure
- **Naming convention**: `in.c-<source-system>` for inputs, `out.c-<purpose>` for outputs
- **Logical organization**: Buckets group related data by domain or layer
- **Anti-patterns**:
  - Random IDs: `in.c-123456789`
  - Generic names: `in.c-data`, `out.c-output`
  - Client-specific: `in.c-acme-corp` (not portable for templates)
  - Missing descriptions

### 2. Table Naming
- **Prefix convention**:
  - `FT_` = Fact table (transactional data)
  - `DIM_` = Dimension table
  - `TD_` / `DD_` = Time/Date dimension
  - `DC_` = Data catalog / Master data / Mapping table
  - `STG_` = Staging table (intermediate)
  - `RAW_` = Raw extracted data
  - `RPT_` = Report-ready table
- **Anti-patterns**:
  - No prefix: `customers`, `orders`
  - Mixed case: `CustomerOrders`
  - Unclear abbreviations: `ft_je` instead of `FT_JOURNAL_ENTRIES`
  - Spaces or special chars

### 3. Column Naming
- **Standards**:
  - Primary keys: `<table>_id` or `id` (be consistent)
  - Foreign keys: `<referenced_table>_id`
  - Dates: `<event>_date` or `<event>_at` (pick one pattern)
  - Booleans: `is_<condition>` or `has_<condition>`
  - Amounts: `<type>_amount`
- **Anti-patterns**:
  - Inconsistent ID naming across tables
  - Mixed date conventions
  - Reserved words as column names
  - Unclear abbreviations

### 4. Dimensional Model Assessment
- **Fact tables**:
  - Clearly defined grain (what does one row represent?)
  - Numeric measures (amounts, counts, quantities)
  - Foreign keys to dimensions
  - Degenerate dimensions where appropriate
  - Additive vs semi-additive vs non-additive measures identified
- **Dimension tables**:
  - Business key + surrogate key
  - Descriptive attributes
  - SCD handling (Type 1/2/3) where needed
  - Hierarchies properly modeled
- **Star/snowflake schema**:
  - Clean separation of facts and dimensions
  - No fact-to-fact joins required
  - Conformed dimensions shared across facts
- **Missing elements**:
  - Missing dimensions (time, geography, currency, etc.)
  - Missing facts for business processes
  - Missing bridge/junction tables for M:N relationships

### 5. Layered Architecture
- **Expected layers**:
  - **Raw/Landing**: Extracted data as-is from sources
  - **Staging**: Cleaned, typed, deduplicated
  - **Core/Integration**: Business entities, conformed dimensions
  - **Mart/App**: Purpose-built for specific consumers (dashboards, APIs)
- **Assessment**:
  - Are layers clearly separated in buckets?
  - Is there a clean progression from raw to mart?
  - Are there transformations that skip layers?

### 6. Data Type Consistency

| Data Type | Standard | Anti-pattern |
|-----------|----------|--------------|
| IDs | VARCHAR or INTEGER (pick one) | Mixed types |
| Amounts | NUMBER(18,2) or DECIMAL | VARCHAR for numbers |
| Dates | DATE | VARCHAR with date strings |
| Timestamps | TIMESTAMP_NTZ or TIMESTAMP_TZ | VARCHAR |
| Booleans | BOOLEAN or INTEGER (0/1) | VARCHAR ('Y'/'N') |

## Proposed Redesign Template

The findings should include a concrete redesign proposal:

```markdown
## Proposed Redesign

### Recommended Bucket Structure
| Current Bucket | Proposed Bucket | Rationale |
|---------------|-----------------|-----------|
| in.c-old-name | in.c-new-name | reason |

### Recommended Table Naming
| Current Table | Proposed Table | Layer | Rationale |
|--------------|---------------|-------|-----------|
| old_table | FT_NEW_TABLE | mart | reason |

### Missing Elements
- DIM_CURRENCY - needed for multi-currency reporting
- ...

### Data Model Diagram (text-based)
[Source] --> [Staging] --> [Core] --> [Mart]
                                  --> [App]
```
