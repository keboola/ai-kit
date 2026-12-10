# Security review checklist

**Applies when**: Always.

**Scope**: Credentials, PII, access, data exposure, injection and compliance gaps.

**Evidence**: Local: every `config.json`, SQL file, app code, `.gitignore`, `.env*`. Live (if available): `query_data` to spot PII columns (describe, don't copy), `get_jobs` for leaking error messages.

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides. A check that another dimension owns (SQL patterns: sql-quality; mappings and primary keys: configurations; incremental loading and flow parallelism: performance; credentials and PII: security) is reported there, not here.

## Security Checklist

### 1. Credential Management
Scan the configurations for:

**Hardcoded credentials** -- must NEVER appear in config:
- Passwords in plain text
- API keys / tokens
- OAuth secrets
- Database connection strings with credentials
- SSH private keys
- Service account JSON keys

**Expected pattern**: Keboola encrypts only keys prefixed with `#`. A secret under a plain key is stored in clear text, whatever its value looks like:
```json
{
  "#password": "KBC::ProjectSecure::encrypted_value",
  "#token": "KBC::ProjectSecure::..."
}
```

**Check for**:
- Parameters named `password`, `token`, `secret`, `key`, `apiKey`, `api_key`, `credential`, `auth` without the `#` prefix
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

### 2. PII Exposure in SQL and Data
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

### 3. Access Control and Permissions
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

### 4. Data Exposure Vectors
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

### 5. SQL Injection and Code Injection
**Dynamic SQL**:
- String concatenation building SQL queries (injection risk)
- Unsanitized variable interpolation in SQL
- EXECUTE IMMEDIATE with user-controllable input

**Keboola variables**:
- Are `{{ }}` variables properly escaped?
- Could variable values contain SQL injection payloads?

### 6. Data Retention and Cleanup
- Are there tables with PII that should have retention policies?
- Are temporary/staging tables cleaned up or do they persist with sensitive data?
- Are deleted records properly handled (soft delete vs hard delete)?
- Is there audit logging for data access?

### 7. Configuration Exposure
- Are there configs with `description` or `meta.json` containing sensitive information?
- Do error messages in job logs expose connection details or data samples?
- Are there debugging configs left enabled that log sensitive data?

### 8. Network and Infrastructure
- Database extractors: Is SSH tunneling used for private databases?
- IP whitelisting: Are source systems restricted to Keboola IPs?
- API extractors: Are endpoints using HTTPS (not HTTP)?
- Are there hardcoded internal hostnames or IPs?

### 9. Compliance Indicators
- **GDPR**: Is there evidence of data subject access/deletion capabilities?
- **Data classification**: Are tables/columns classified by sensitivity?
- **Audit trail**: Is data lineage traceable for compliance?
- **Cross-border**: Does data flow across regions? (check project region vs source locations)

### 10. Secrets in Version Control
If the project is synced via `kbc pull` to git:
- Check `.gitignore` for `.env`, `.env.local`, credentials files
- Check if `config.json` files contain encrypted values that could be decrypted
- Verify `.env.local` (contains Storage API token) is gitignored

## Severity examples

### Critical
- Hardcoded credentials in any config
- PII in SQL code (emails, names, phone numbers)
- Unencrypted secrets in parameters
- Public-facing data apps without authentication
- SQL injection vectors

### High
- PII flowing to external destinations without masking
- Personal accounts used for extractors (not technical users)
- Missing `.gitignore` for sensitive files
- Data apps exposing PII without access controls
- Overly permissive writer permissions

### Medium
- Missing data retention policies for PII tables
- No data classification on sensitive columns
- Debug configs left enabled
- HTTP endpoints (not HTTPS)
- Missing audit trail

### Low
- Missing descriptions on security-relevant configs
- Inconsistent encryption patterns
- Minor compliance documentation gaps

