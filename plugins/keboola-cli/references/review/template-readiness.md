# Template readiness review checklist

**Applies when**: The user asks for it, or the project is meant to be reused across clients.

**Scope**: Decide whether this project can serve as a template that generates new projects for other clients, and what has to change first. A project is template-ready when:
1. A new client project can be scaffolded from it without hand edits
2. Client-specific values are parameterized (COA mappings, entity structures, metrics)
3. Generic financial logic is reusable across all clients
4. Custom metrics can be added through the semantic layer without touching transformations

Answer:
1. What percentage of the project is generic vs client-specific?
2. What exactly needs to be parameterized?
3. What are the template variables needed?
4. What's the recommended template structure?
5. What blocks automated generation today?

**Evidence**: Local: all SQL and `config.json`. Live (if available): `query_data` on mapping and metric tables.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading and flow parallelism: performance; credentials and PII: security) is reported there, not here.

## Template Readiness Framework

### 1. Client-Specific Value Inventory
Scan the SQL files and configs for values that change per client:

**Hardcoded business values** (must become template variables):
- Company/entity names and IDs
- COA (Chart of Accounts) account numbers and hierarchies
- Fiscal year start month (not always January)
- Currency codes
- Business unit structures
- Vendor/customer ID lists
- Date ranges and reporting periods
- Tax rates, labor rates, exchange rates
- Metric definitions and KPI formulas
- Email addresses (for notifications)
- External system connection details

**Grep patterns for detection**:
```
WHERE.*=\s*'[A-Z].*'          # hardcoded string filters
WHERE.*IN\s*\(.*\)             # hardcoded IN lists
BETWEEN\s*'\d{4}               # hardcoded date ranges
=\s*\d+\.\d+                   # hardcoded decimal values (rates)
'KBC_                          # project-specific IDs
vendor_id|entity_id|unit_id    # followed by hardcoded values
```

**For each hardcoded value found**:
- What is it? (account code, entity name, rate, etc.)
- Where is it? (file:line)
- How many times does it appear?
- What should it become? (variable, mapping table, config parameter)

### 2. Component Classification
Classify every component as:

| Classification | Meaning | Template Action |
|---------------|---------|-----------------|
| **Generic** | Same for all clients | Include as-is in template |
| **Parameterizable** | Same structure, different values | Template variable |
| **Client-specific** | Unique to this client, may not apply | Optional module |
| **Reference-only** | Used for this client's data, not generic | Exclude from template |

**By component type**:

**Extractors**:
- Source system types -> Generic structure, parameterizable credentials
- Supported ERPs: NetSuite, SAP (S/4HANA, BW), Oracle (Fusion, EBS), Microsoft Dynamics 365, QuickBooks, Xero
- Each ERP has different table structures, COA formats, and entity models
- Template must support ERP-agnostic staging layer with ERP-specific extractors as modules
- Specific SOQL queries or extraction configs -> May be client-specific
- API endpoints -> Parameterizable

**Transformations**:
- Staging/cleaning logic -> Usually generic (same patterns)
- Business logic (COA mapping, consolidation) -> Parameterizable via mapping tables
- KPI calculations -> Should be driven by semantic layer (DC_METRIC)
- Client-specific reports -> Optional modules

**Writers**:
- Destination configs -> Fully parameterizable
- Table mappings -> Should match output of generic transformations

**Flows**:
- Orchestration structure -> Generic if components are generic
- Scheduling -> Parameterizable

### 3. Mapping Table Completeness
For the project to be templatizable, client-specific values MUST be in mapping tables, not hardcoded in SQL.

**Check for existing mapping tables**:
- `DC_CONFIG` or similar global config table
- `DC_BUSINESS_UNIT` or entity mapping
- `DC_ACCOUNT_MAPPING` or COA mapping
- `DC_METRIC` / metric_group for KPI definitions
- `DC_CALENDAR` for fiscal calendar
- `DC_EXCHANGE_RATE` for currency conversion

**For each mapping table, assess**:
- Does it exist?
- Is it actually used by transformations (or do they hardcode instead)?
- Is it complete (covers all client-specific values)?
- Can it be populated from a simple input (CSV, form)?

**Gap analysis**: What mapping tables are MISSING that need to exist?

### 4. Transformation Layer Analysis
For each transformation, determine:

```markdown
| Transformation | Layer | Generic? | Parameterizable? | Blocking Issues |
|---------------|-------|----------|------------------|-----------------|
| initiation | Init | Yes | N/A | None |
| 001-journal-entries | Staging | Mostly | Account codes hardcoded | 3 hardcoded values |
| 002-financial-intel | Core | Partially | Entity IDs, date ranges | 12 hardcoded values |
```

**Ideal template structure**:
```
00-initiation/          # Generic: creates mapping tables, sets variables
01-staging/             # Generic: cleans and types raw data
02-core/                # Parameterizable: uses mapping tables for business logic
03-mart-financial/      # Parameterizable: P&L, BS, KPIs driven by DC_METRIC
04-mart-reporting/      # Optional: client-specific report tables
05-ads/                 # Optional: application-specific data stores
```

### 5. Variable and Parameter Inventory
List every template variable needed:

```markdown
| Variable | Type | Example Value | Used In | Source |
|----------|------|--------------|---------|--------|
| FISCAL_YEAR_START | DATE | 2024-01-01 | 3 transformations | Client input |
| BASE_CURRENCY | STRING | USD | 5 transformations | Client input |
| COA_MAPPING | TABLE | DC_ACCOUNT_MAPPING | 4 transformations | Client CSV upload |
| ENTITY_STRUCTURE | TABLE | DC_BUSINESS_UNIT | 6 transformations | Client input |
```

### 6. Semantic Layer Readiness for Generation

Can a new metric be added by defining it, without editing SQL? Use the `semantic-layer` checklist's "Readiness for Metric-Driven Generation" result for this row of the score.

### 7. Template Readiness Score
Calculate an overall score:

| Dimension | Weight | Score (0-100) | Details |
|-----------|--------|--------------|---------|
| Hardcoded values eliminated | 25% | X | Y values still hardcoded out of Z total |
| Mapping tables complete | 20% | X | Y tables exist out of Z needed |
| Components classified | 15% | X | Y% generic, Z% parameterizable |
| Semantic layer ready | 20% | X | Y% metrics defined, Z% auto-generable |
| Variable inventory complete | 10% | X | Y variables identified |
| Documentation | 10% | X | Description coverage |

**Overall Template Readiness: X/100**

Thresholds:
- 80-100: Ready to templatize
- 60-79: Close, specific gaps to fill
- 40-59: Significant work needed
- 0-39: Major restructuring required

### 8. Multi-ERP and Multi-Entity Support Assessment

**ERP compatibility**:
- Does the template assume a single ERP source, or is it ERP-agnostic?
- Is there an abstraction layer between ERP-specific extraction and generic financial logic?
- Can the staging layer handle different ERP table structures (NetSuite transactions vs SAP BKPF/BSEG vs Oracle GL)?

**Multi-entity complexity**:
- Does the template handle intercompany eliminations?
- Is currency consolidation parameterized (base currency, rate types)?
- Can entity hierarchies be defined via mapping tables (not hardcoded)?
- Are fiscal year start dates parameterizable per entity?
- Is minority interest calculation supported?

**Common pitfalls to flag**:
- COA mapping that only works for one client's account structure
- Hardcoded entity IDs or subsidiary codes
- Currency conversion logic that assumes a single base currency
- Elimination rules that reference specific intercompany account codes

### 9. Blockers for Automated Generation

List everything that MUST be fixed before the project can be templatized:

```markdown
Report each blocker as a finding: P0 (cannot templatize) is Critical or High, P1 (works but fragile) is Medium, P2 is Low.

### P0 Blockers (Cannot templatize without fixing)
1. [Blocker description] - Location - Effort estimate

### P1 Blockers (Template works but is fragile)
1. [Blocker description] - Location - Effort estimate

### P2 Nice-to-have (Improves template quality)
1. [Improvement description] - Location - Effort estimate
```
