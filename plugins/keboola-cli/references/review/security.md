# Security review checklist

## Goal

Identify every security risk, PII exposure, credential leak, access pattern issue, and data privacy violation in the project. Produce a security report with severity classifications and mandatory remediation steps.

## Where to look

1. **Get project context**: Call `get_project_info` to understand backend, region, and project metadata
2. **Full config scan**: Call `get_configs` with empty filters to retrieve ALL component configurations
3. **Credential audit**: For every extractor, writer, and application config, inspect parameters for credential handling
4. **SQL scan**: Read every SQL file and grep for security anti-patterns
5. **Live data sampling**: Use `query_data` to sample tables for PII columns
6. **Job log review**: Call `get_jobs` to check if error messages expose sensitive information
7. **Flow review**: Check orchestration configs for security-relevant settings

## Security Checklist

### 1. Credential Management (CRITICAL)

Scan the configurations for:

**Hardcoded credentials** -- must NEVER appear in config:
- Passwords in plain text
- API keys / tokens
- OAuth secrets
- Database connection strings with credentials
- SSH private keys
- Service account JSON keys

**Expected pattern**: All secrets must use Keboola's `#encrypted#` or `KBC::Encrypted` wrapper:
```json
{
  "password": "KBC::ProjectSecure::encrypted_value",
  "#token": "KBC::Encrypted::..."
}
```

**Check for**:
- Parameters named `password`, `token`, `secret`, `key`, `apiKey`, `api_key`, `credential`, `auth` that don't use encryption
- Base64-encoded strings that might be credentials
- Connection strings with embedded passwords: `user:pass@host`
- AWS access keys pattern: `AKIA[0-9A-Z]{16}`
- Generic API key patterns: long hex/base64 strings in config values

**ERP-specific credential patterns** (common in financial projects):
- NetSuite: `account_id`, `consumer_key`, `consumer_secret`, `token_id`, `token_secret` for TBA auth
- SAP: RFC connection credentials, BAPI auth, OData client_id/client_secret
- Oracle: wallet files, JDBC connection strings with TNS entries
- Dynamics 365: Azure AD `tenant_id`, `client_id`, `client_secret` for OAuth
- QuickBooks/Xero: OAuth refresh tokens, realm IDs

### 2. PII Exposure in SQL and Data (CRITICAL)

**Hardcoded PII in SQL**:
- Email addresses in WHERE clauses, CASE statements, or comments
- Phone numbers
- Names of real people
- IP addresses
- Physical addresses
- Social security / tax ID numbers
- Credit card numbers

**Grep patterns to search** (in all SQL files):
```
@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}     # email addresses
\b\d{3}[-.]?\d{3}[-.]?\d{4}\b     # phone numbers
\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b  # IP addresses
\b\d{3}-\d{2}-\d{4}\b              # SSN pattern
\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b  # credit card
```

**PII in live data** -- sample key tables:
- Look for columns named: `email`, `phone`, `name`, `first_name`, `last_name`, `address`, `ssn`, `tax_id`, `dob`, `date_of_birth`, `ip_address`
- Check if PII columns are masked/hashed in downstream tables
- Verify PII doesn't leak from staging to reporting layers

### 3. Access Control and Permissions (HIGH)

**Extractor credentials**:
- Are technical user accounts used (not personal accounts)?
- Are credentials scoped to minimum required permissions?
- Are OAuth tokens using appropriate scopes?

**Writer permissions**:
- Does the destination account have write-only access (not admin)?
- Are write targets scoped to specific schemas/tables?

**Data Gateway / External access**:
- Are external endpoints properly authenticated?
- Are CORS / IP restrictions in place?

### 4. Data Exposure Vectors (HIGH)

**Writer destinations**:
- What data is written externally? Does it contain PII?
- Is the external destination secured (encrypted in transit/at rest)?
- Are there any public-facing writers (Sheets, S3 public buckets)?

**Data Apps**:
- Authentication enabled (OIDC, password, etc.)?
- Do dashboards expose PII without access controls?
- Are Streamlit secrets properly handled (not in code)?
- Check for hardcoded connection strings in app code

**Shared code / Variables**:
- Do shared codes or variables contain secrets?
- Are variable values encrypted where needed?

### 5. SQL Injection and Code Injection (HIGH)

**Dynamic SQL**:
- String concatenation building SQL queries (injection risk)
- Unsanitized variable interpolation in SQL
- EXECUTE IMMEDIATE with user-controllable input

**Keboola variables**:
- Are `{{ }}` variables properly escaped?
- Could variable values contain SQL injection payloads?

### 6. Data Retention and Cleanup (MEDIUM)

- Are there tables with PII that should have retention policies?
- Are temporary/staging tables cleaned up or do they persist with sensitive data?
- Are deleted records properly handled (soft delete vs hard delete)?
- Is there audit logging for data access?

### 7. Configuration Exposure (MEDIUM)

- Are there configs with `description` or `meta.json` containing sensitive information?
- Do error messages in job logs expose connection details or data samples?
- Are there debugging configs left enabled that log sensitive data?

### 8. Network and Infrastructure (MEDIUM)

- Database extractors: Is SSH tunneling used for private databases?
- IP whitelisting: Are source systems restricted to Keboola IPs?
- API extractors: Are endpoints using HTTPS (not HTTP)?
- Are there hardcoded internal hostnames or IPs?

### 9. Compliance Indicators (MEDIUM)

- **GDPR**: Is there evidence of data subject access/deletion capabilities?
- **Data classification**: Are tables/columns classified by sensitivity?
- **Audit trail**: Is data lineage traceable for compliance?
- **Cross-border**: Does data flow across regions? (check project region vs source locations)

### 10. Secrets in Version Control (HIGH)

If the project is synced via `kbc pull` to git:
- Check `.gitignore` for `.env`, `.env.local`, credentials files
- Check if `config.json` files contain encrypted values that could be decrypted
- Verify `.env.local` (contains Storage API token) is gitignored

## Severity Classification

### Critical (must fix before deployment)
- Hardcoded credentials in any config
- PII in SQL code (emails, names, phone numbers)
- Unencrypted secrets in parameters
- Public-facing data apps without authentication
- SQL injection vectors

### High (fix within 1 sprint)
- PII flowing to external destinations without masking
- Personal accounts used for extractors (not technical users)
- Missing `.gitignore` for sensitive files
- Data apps exposing PII without access controls
- Overly permissive writer permissions

### Medium (fix within 1 month)
- Missing data retention policies for PII tables
- No data classification on sensitive columns
- Debug configs left enabled
- HTTP endpoints (not HTTPS)
- Missing audit trail

### Low (track and address)
- Missing descriptions on security-relevant configs
- Inconsistent encryption patterns
- Minor compliance documentation gaps

## Redaction

The review report is committed to the project's `docs/`, so anything quoted in it is effectively published.

- Do not copy credential values into the report. Name the component, config and parameter, and say what kind of secret it is.
- Do not copy PII samples. Describe the column and the pattern (for example "plain-text email addresses in `customers.email`").
- Put a confirmed credential leak at the top of the report: it needs rotating, not only removing.
