# Component Debugging Guide

Complete guide for debugging Keboola components using available tools and services.

## Overview

When components fail or behave unexpectedly, use these debugging approaches:
1. **Keboola MCP Server** - Query jobs, configurations, and output data
2. **Datadog** - Search and analyze component logs
3. **Local Testing** - Run components locally for rapid iteration

## Keboola MCP Server Debugging

The Keboola MCP server inspects jobs, configurations and data directly.

| Tool | Purpose |
|------|---------|
| `get_jobs` | List jobs (filter by `status`, `component_id`, `config_id`), or get full details for `job_ids=[...]`; `include_logs=True` adds the job's log events |
| `get_configs` | Full configuration for `configs=[{"component_id": ..., "configuration_id": ...}]` |
| `query_data` | Query output tables to verify results |
| `run_job` | Start a new job — writes to the destination, so only after the user agrees |

### Debugging Workflow

1. **Find the failing job** — `get_jobs` with `status="error"` and the `component_id` (and `config_id` if known).
2. **Read the job** — `get_jobs` with `job_ids=["<id>"]` and `include_logs=True` (add `log_event_types=["error"]` to cut noise). Look at the error message, exit code, input parameters, timeouts and resource limits.
3. **Check the configuration** — `get_configs` for that component and configuration: required parameters, credentials, input/output mappings.
4. **Fix the issue** — change the code or configuration, push, and wait for the new image to deploy (up to 5 minutes).
5. **Re-run and verify** — offer to re-run the job; call `run_job` only after the user agrees, because it writes to Storage or the external system. Then check the new job with `get_jobs` (`job_ids=[...]`) and the output with `query_data`.

SQL dialect notes for `query_data`:
- Snowflake: double quotes for identifiers `"column_name"`
- BigQuery: backticks for identifiers `` `column_name` ``
- Always use fully qualified table names

### Common Issues and Solutions

| Issue | Diagnosis | Solution |
|-------|-----------|----------|
| Exit code 1 | User/configuration error | Check parameters, credentials, input data |
| Exit code 2 | System/application error | Check logs for stack trace, fix code bug |
| Missing output | No manifest written | Ensure `write_manifest()` is called |
| Wrong data | Logic error | Query output tables, debug transformation logic |
| Timeout | Long running operation | Optimize code or increase timeout setting |
| Memory error | Large data processing | Use generators, process in chunks |

## Datadog Debugging

Datadog provides centralized logging for all Keboola components across all environments. Use it to search logs across component runs, filter by component ID, job ID, or project, and analyze error patterns and trends.

### Keboola Log Tags

Keboola logs use these primary tags for filtering:

| Tag | Description | Example |
|-----|-------------|---------|
| `componentid` | Component identifier | `componentid:keboola.python-transformation-v2` |
| `configid` | Configuration ID | `configid:65904349` |
| `projectid` | Keboola project ID | `projectid:14370` |
| `pod_name` | Job pod name (contains job ID) | `pod_name:job-150303519` |
| `env` | Keboola stack/environment | `env:com-keboola-azure-north-europe` |
| `service` | Service name | `service:job-queue-runner` |
| `status` | Log level | `status:error`, `status:info` |

The `@component` attribute in log messages also contains the component ID and can be used for filtering.

### Common Environments (env tag)

| Environment | Description |
|-------------|-------------|
| `kbc-us-east-1` | AWS US East (connection.keboola.com) |
| `com-keboola-azure-north-europe` | Azure North Europe |
| `cloud-<customer>-<region>` | GCP dedicated stack (single tenant) |

### Log Search Queries

Filter logs using Datadog query syntax. Tags use the format `tag:value`, while attributes use `@attribute:value`.

**Find all logs for a component:**
```
componentid:keboola.python-transformation-v2
```

**Find error logs for a component:**
```
componentid:keboola.ex-db-mssql status:error
```

**Find logs for a specific job (by pod name):**
```
pod_name:job-150303519
```

**Find logs for a specific project:**
```
projectid:14370
```

**Combine multiple filters:**
```
componentid:keboola.python-transformation-v2 projectid:6625 status:error
```

**Filter by environment:**
```
componentid:keboola.ex-db-mssql env:kbc-us-east-1
```

**Use wildcards for component families:**
```
componentid:keboola.ex-*
```

### Datadog API Access

For programmatic access, Datadog requires two authentication headers:

| Header | Purpose |
|--------|---------|
| `DD-API-KEY` | Identifies the organization |
| `DD-APPLICATION-KEY` | Identifies the user/application with specific permissions |

**API Endpoints by Region:**

| Region | API Endpoint | Web UI |
|--------|--------------|--------|
| EU | `https://api.datadoghq.eu` | `https://app.datadoghq.eu` |
| US1 | `https://api.datadoghq.com` | `https://app.datadoghq.com` |

Keboola uses the EU region (`api.datadoghq.eu`).

### Curl Examples

**Search logs for a component (last hour):**
```bash
curl -s -X POST "https://api.datadoghq.eu/api/v2/logs/events/search" \
  -H "Content-Type: application/json" \
  -H "DD-API-KEY: ${DD_API_KEY}" \
  -H "DD-APPLICATION-KEY: ${DD_APP_KEY}" \
  -d '{
    "filter": {
      "query": "componentid:keboola.python-transformation-v2",
      "from": "now-1h",
      "to": "now"
    },
    "page": {
      "limit": 10
    }
  }'
```

**Search error logs for a specific project:**
```bash
curl -s -X POST "https://api.datadoghq.eu/api/v2/logs/events/search" \
  -H "Content-Type: application/json" \
  -H "DD-API-KEY: ${DD_API_KEY}" \
  -H "DD-APPLICATION-KEY: ${DD_APP_KEY}" \
  -d '{
    "filter": {
      "query": "projectid:14370 status:error",
      "from": "now-24h",
      "to": "now"
    },
    "page": {
      "limit": 50
    }
  }'
```

**Search logs for a specific job:**
```bash
curl -s -X POST "https://api.datadoghq.eu/api/v2/logs/events/search" \
  -H "Content-Type: application/json" \
  -H "DD-API-KEY: ${DD_API_KEY}" \
  -H "DD-APPLICATION-KEY: ${DD_APP_KEY}" \
  -d '{
    "filter": {
      "query": "pod_name:job-150303519",
      "from": "now-24h",
      "to": "now"
    },
    "page": {
      "limit": 100
    }
  }'
```

### API Response Structure

The Logs API returns a JSON response with this structure:

```json
{
  "data": [
    {
      "id": "log-id",
      "type": "log",
      "attributes": {
        "service": "job-queue-runner",
        "host": "hostname",
        "message": "Log message content",
        "status": "info",
        "timestamp": "2025-01-15T10:43:09.353Z",
        "tags": ["componentid:keboola.python-transformation-v2", "projectid:6625", ...],
        "attributes": {
          "component": "keboola.python-transformation-v2",
          "runId": "1280579774",
          "level_name": "INFO"
        }
      }
    }
  ],
  "meta": {
    "page": { "after": "cursor-for-pagination" }
  }
}
```

### Debugging Workflow with Datadog

1. **Get the job ID** from Keboola UI or MCP server (`get_jobs`)

2. **Search logs by job** using the pod_name tag:
   ```
   pod_name:job-<job-id>
   ```

3. **Filter for errors** if needed:
   ```
   pod_name:job-<job-id> status:error
   ```

4. **Analyze the timeline** - logs are timestamped, so you can trace the execution flow

5. **Check for patterns** across multiple jobs:
   ```
   componentid:<component-id> status:error
   ```

## Local Testing

For rapid iteration, test components locally before deployment.

### Basic Local Run

Always sync dependencies before running the component locally:

```bash
# Sync dependencies first
uv sync

# Run component with data directory (one-liner)
KBC_DATADIR=data uv run src/component.py
```

This approach ensures dependencies are up-to-date and uses the project's virtual environment correctly. The one-liner format with inline environment variable is preferred as it works regardless of shell session persistence.

### With Docker

```bash
# Build image
docker build -t my-component .

# Run with data directory mounted
docker run -v $(pwd)/data:/data my-component
```

### Creating Test Data

Set up the `data/` directory structure:

```
data/
├── config.json          # Component configuration
├── in/
│   ├── tables/          # Input CSV files
│   └── files/           # Input files
└── out/
    ├── tables/          # Output will appear here
    └── files/           # Output files will appear here
```

Example `data/config.json`:
```json
{
  "parameters": {
    "api_key": "test-key",
    "endpoint": "https://api.example.com"
  }
}
```

### Debugging Tips

1. **Add logging**: Use `logging.debug()` for detailed output during development
2. **Check exit codes**: Exit 1 = user error, Exit 2 = system error
3. **Inspect manifests**: Verify output table manifests are created correctly
4. **Test incrementally**: Test each component method separately

## Related Guides

- [Telemetry Debugging Guide](telemetry-debugging.md) - Query telemetry data for support ticket investigation
- [Architecture Guide](../../develop-component/references/architecture.md) - Component structure and error handling
- [Code Quality Guide](../../develop-component/references/code-quality.md) - Logging and debugging best practices
- [Developer Portal Guide](../../develop-component/references/developer-portal.md) - Registration and deployment
