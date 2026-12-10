# Configurations review checklist

**Applies when**: Always.

**Scope**: Extractor, writer, transformation-mapping, flow and app configurations: completeness, mappings, ordering, descriptions.

**Evidence**: Local: `config.json` / `meta.json` per component, flow configs. Live (if available): `get_jobs` for failure patterns.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading and flow parallelism: performance; credentials and PII: security) is reported there, not here.

## Configuration Checklist

### Extractors
- **Config completeness**: All required fields present
- **Incremental settings**: Appropriate for the data source
- **Credentials**: secret parameters use `#`-prefixed keys (details in `security`)
- **Naming**: Follows project conventions
- **Duplicate rows**: Multiple config rows extracting overlapping data

### Writers
- **Table mappings**: Source tables exist and are correctly referenced
- **Write mode**: Append vs replace appropriate for use case
- **Incremental loading**: Should be enabled where possible
- **Data type handling**: Explicit types defined, not relying on auto-detection

### Transformation Mappings (config.json)
- **Input mappings**: Every table referenced in SQL has a corresponding input mapping
- **Output mappings**: SELECT columns match output table schema
- **Primary keys**: Every output table must have primary key(s) defined
- **Hardcoded FQNs**: No fully-qualified table names in mappings
- **Hardcoded project IDs**: No project-specific references
- **Incremental loading**: Configured where appropriate with proper PKs
- **Column listing**: Explicit columns in output mappings (not relying on auto-detection)

### Flows / Orchestrations
- **Task ordering**: Dependencies respected (extract before transform before load)
- **Disabled tasks**: Flag with warning and check for explanation
- **Orphan configs**: Configurations not included in any flow
- **Parallel opportunities**: Tasks that could run in parallel but are sequential
- **Error handling**: Continue-on-failure settings appropriate
- **Notifications**: Error notifications configured
- **Schedule**: Appropriate timing (off-peak for shared environments)

### Applications & Data Apps
- **Config validity**: Required parameters present
- **Secrets handling**: No hardcoded connection strings or credentials
- **Naming**: Follows project conventions

### Component Descriptions
- **meta.json**: Every component should have a meaningful name and description
- **Missing descriptions**: Flag as medium severity

