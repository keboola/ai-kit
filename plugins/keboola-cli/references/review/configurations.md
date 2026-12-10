# Configurations review checklist

**Applies when**: Always.

**Scope**: Extractor, writer, transformation-mapping, flow and app configurations: completeness, mappings, primary keys, descriptions.

**Evidence**: Local: `config.json` / `meta.json` per component, flow configs. Live (if available): `get_configs`, `get_tables` for mapped tables.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading, flow parallelism and job history: performance; flow order and orphaned tables: data-flow; credentials and PII: security) is reported there, not here.

## Configuration Checklist

### Extractors and writers
- **Completeness**: required fields present
- **Overlapping rows**: several config rows extracting or writing the same data
- **Writer mappings**: source tables exist and are referenced correctly
- **Data types**: explicit column types, not auto-detection

### Transformation mappings
- **Input mappings**: every table the code reads has an input mapping
- **Output mappings**: every output table the code creates is mapped, with the columns it actually produces
- **Primary keys**: every output table has one
- **Hardcoded project references**: project or stack ids in mappings

### Flows
- **Disabled tasks**: flag them and look for an explanation
- **Orphan configs**: configurations not in any flow and not run on their own
- **Error handling**: continue-on-failure set deliberately
- **Notifications**: error notifications configured
- **Schedule**: set, and at a sensible time

### Apps
- **Config validity**: required parameters present

### Descriptions
- **meta.json**: every configuration has a meaningful name and description (missing ones are Medium)
