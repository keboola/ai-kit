# Configurations review checklist

## Goal

Review the configurations in the project (extractors, writers, transformations, flows, apps) and produce a findings report with severity ratings and fix recommendations.

## Where to look

1. **Get project context**: Call `get_project_info` to understand the project
2. **List all configs**: Call `get_configs` with empty filters to get all components
3. **Review extractors**: Get full config details, check parameters, incremental settings
4. **Review writers**: Check table mappings, write modes, data types
5. **Review transformation mappings**: Check input/output mappings for all transformations
6. **Review flows**: Call `get_flows` to get orchestration details, check task ordering
7. **Review jobs**: Call `get_jobs` to check recent execution history, failure patterns
8. **Cross-reference locally**: Read local config.json/meta.json files for additional context

## Configuration Checklist

### Extractors
- **Config completeness**: All required fields present
- **Incremental settings**: Appropriate for the data source
- **Credentials**: Should use `#encrypted#` placeholders, never hardcoded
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

## Standards Reference

### Extraction Best Practices
- Use technical user credentials (not personal accounts)
- Implement incremental fetching for large datasets
- Parallelize configurations for better runtime
- Don't extract unnecessary data

### Flow Best Practices
- Group parallel tasks in single phases
- Enable "Continue on Failure" for non-critical tasks
- Set up error notifications using group emails
- Schedule during off-peak times
- Use triggers for Storage table update automation

### Writer Best Practices
- Verify technical accounts have write permissions
- Implement incremental writes for changed data only
- Understand recovery impact on external destinations
