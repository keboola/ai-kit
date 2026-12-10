# Data flow review checklist

## Goal

Map how data moves through the project (extractors -> transformations -> writers/apps) and find breaks in that chain. The map also goes into the final report, so the other findings can be read against it.

## Where to look

1. **Project context**: `get_project_info`
2. **All configs**: `get_configs` with empty filters, or the local `.keboola/manifest.json` and config directories
3. **Flows**: `get_flows`, or the local orchestrator/flow configs
4. **Transformation mappings**: read each transformation's `config.json` to trace input/output tables
5. **Build lineage**: source -> staging -> core -> mart -> consumption

## Dependency checks

- Circular dependencies between transformations
- Orphaned tables (produced but never consumed)
- Missing dependencies (consumed, but no config produces them)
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
