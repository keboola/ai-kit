# Financial logic review checklist

**Applies when**: The project computes financial outputs (P&L, balance sheet, KPIs, budget vs. actuals, GL/COA mapping).

**Scope**: Whether the financial calculations are correct and complete.

**Evidence**: Local: SQL of the financial transformations. Live (if available): `query_data` to reconcile outputs (trial balance = 0, P&L totals vs. GL, mapped total vs. raw GL).

**Severity and overlap**: the severity labels below are hints; `/kbc-review`'s scale decides, and a check another dimension owns (see the ownership list in `/kbc-review`) is reported there, not here.

## Checklist

### Statements
- **P&L**: revenue (net vs. gross), COGS, gross profit, opex categories, EBITDA, EBIT and net income cascade correctly
- **Balance sheet**: assets = liabilities + equity per period; current vs. non-current; modeled as a snapshot, not a flow; retained earnings tied to net income
- **Journal entries**: debit = credit per transaction; accruals, deferrals and reclassifications handled

### Conventions
- **Signs**: debits and credits handled one way throughout (Critical when revenue or expenses flip sign)
- **Periods**: monthly/quarterly/annual roll-ups; YTD resets at the fiscal year start, which isn't always January; partial periods in comparisons
- **Flows vs. stocks**: period measures and point-in-time balances not mixed

### Chart of accounts
- Every GL account maps to a reporting line; nothing falls into "other" or "unclassified" by accident
- Hierarchy nested correctly; historical data under old account codes still maps
- Mapped total = raw GL total (no rows lost in the mapping)

### Multi-entity and currency
- Intercompany transactions eliminated in consolidated views (Critical when missing)
- Rate type fits the measure: closing rate for balance sheet, average for P&L; one base currency assumption made explicit
- Entity hierarchy drives roll-ups; minority interest where it applies
- Entities with different fiscal year starts or overlapping account numbers

### KPIs and budgets
- Margins, growth rates and per-unit metrics use the right denominator
- Budget and actuals on the same grain; variance direction consistent, favorable/unfavorable inverted for expenses
- Budget versions (original, revised, forecast) kept apart
- Cash-flow metrics when present: free cash flow = operating cash flow − capex; DSO, DPO and DIO use receivables over revenue and payables or inventory over COGS
- SaaS metrics when present: MRR excludes one-time fees, ARR = MRR × 12, NRR/GRR and churn formulas, LTV and CAC inputs

### Close and budget cycle (live)
- Month-end close status tracked, so provisional numbers aren't reported as final
- Budget data for the current fiscal year
- Freshness across actuals, COA mappings and exchange rates is checked by `data-quality`

## ERP sources

The source ERP decides where the structures above come from:

| ERP | GL | Segmentation |
|-----|----|--------------|
| NetSuite | `transaction` + `transactionLine` | subsidiary, department, class, location |
| SAP | BKPF (header) + BSEG (lines); COA in SKA1/SKAT | company code, cost center (CSKS), profit center (CEPC) |
| Oracle | segmented account flexfield; primary/secondary ledgers; subledger accounting feeds GL | segments |
| Dynamics 365 | main accounts + financial dimensions; budget register | dimensions; fiscal calendar per legal entity |
| QuickBooks / Xero | simple COA by account type | class/location; usually one company per file |

Check that the ERP's segments survive into the reporting model and that fiscal periods are translated, not assumed.

## Finance template example

When `template-readiness` reviews a finance project, these are its usual parameters and tables:

- **Client values**: entities and subsidiaries, COA codes and hierarchy, fiscal year start, base currency and rate types, business units, intercompany account codes
- **Tables**: a global config table, entity/business-unit mapping, COA mapping, metric definitions, fiscal calendar, exchange rates
- **Structure**: initiation (creates mapping tables, sets variables) -> ERP-specific staging -> generic core (COA mapping, consolidation) -> financial mart driven by the metric definitions -> optional client reports
- **Blockers**: COA mapping that fits one client's accounts, hardcoded entity or subsidiary codes, single-currency logic, elimination rules naming specific intercompany accounts, staging that only reads one ERP

## Validation queries

They assume the output stores a gross-profit line and a liabilities-and-equity side, with amounts signed the same way; adjust signs to the project's convention first.

```sql
-- Gross profit cascades
SELECT * FROM (
  SELECT period,
         SUM(CASE WHEN line_type = 'REVENUE' THEN amount ELSE 0 END)
       - SUM(CASE WHEN line_type = 'COGS' THEN amount ELSE 0 END)
       - SUM(CASE WHEN line_type = 'GROSS_PROFIT' THEN amount ELSE 0 END) AS difference
  FROM <pnl> GROUP BY period
) WHERE ABS(difference) > 0.01 LIMIT 100;

-- Balance sheet balances
SELECT * FROM (
  SELECT period,
         SUM(CASE WHEN side = 'ASSETS' THEN amount ELSE 0 END)
       - SUM(CASE WHEN side = 'LIABILITIES_EQUITY' THEN amount ELSE 0 END) AS difference
  FROM <balance_sheet> GROUP BY period
) WHERE ABS(difference) > 0.01 LIMIT 100;
```
