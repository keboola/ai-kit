# Data flow review checklist

**Applies when**: Always.

**Scope**: How data moves from extractors through transformations to writers and apps, and where that chain breaks. The map goes into the final report.

**Evidence**: Local: the producer/consumer map from `/kbc-review`'s inventory step (`scripts/lineage.py`), `.keboola/manifest.json`, flow configs. Live (if available): `get_flows`, `get_configs`, `get_tables` to confirm that a table with no producing config exists in Storage.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides, and a check another dimension owns (see the ownership list in `/kbc-review`) is reported there, not here.

## Dependency checks

- Circular dependencies between transformations
- Orphaned tables (produced but never consumed)
- Missing dependencies (consumed, but no config produces them)
- Transformations or apps writing into an `in.c-` bucket that no extractor owns, which other configs treat as raw source data (writes into an extractor's bucket belong to `configurations`)
- Flow order that does not match the data dependencies (for example a transformation scheduled before the extractor it reads from)

## Data flow map format

```markdown
## Data Lineage

### Source Layer
[Extractor] --> [Landing Bucket/Tables]

### Transformation Layer
[Input Tables] --> [Transformation Name] --> [Output Tables]

### Consumption Layer
[Output Tables] --> [Writer/App/Dashboard]

### Dependency Chain
1. Extractor A -> Tables X, Y
2. Transformation 001 (reads X, Y) -> Tables P, Q
3. Transformation 002 (reads P, Q) -> Tables M, N
4. Writer (reads M, N) -> External DB
```
