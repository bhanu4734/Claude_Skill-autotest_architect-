# Excel output specification

Source: `src/autotest_architect/reporting/`. File: `AutoTest_Architect_QA_Report.xlsx` in the output folder.

The workbook is the primary deliverable. If it cannot be written, the run fails and says why. It is never replaced
by CSV or another format.

| # | Worksheet | Contents |
|---|---|---|
| 00 | Summary | Project, stack, inventory counts, test distribution, progress, coverage metrics, design versus execution, open issues, links to every sheet |
| 01 | Module Inventory | Modules with IDs, layers, counts, status, limitations, explanation status |
| 02 | Feature Inventory | Features; then sections B to E: API endpoints, database entities, business rules, workflows |
| 03 | Field Inventory | Frontend and backend fields with constraints and coverage |
| 04 | Functional Tests | Functional, UI, accessibility and field-validation cases |
| 05 | Negative Tests | Negative and mandatory-field cases |
| 06 | Boundary Tests | Boundary-value cases |
| 07 | API Tests | API valid, invalid-payload cases |
| 08 | Database Tests | Constraint cases |
| 09 | Integration Tests | Client-to-API and external-service cases |
| 10 | E2E Tests | Lifecycle and transition cases |
| 11 | Security Tests | Authentication, authorisation and injection cases |
| 12 | Traceability | Feature to tests; test to linked features, APIs, fields, rules, workflows, entities and integrations |
| 13 | Coverage Gaps | Gaps with reason and action; quality checks; open questions; discovery completeness |
| 14 | Discovery Log | Run details, module processing, detected stack, masked secrets, limitations, files inspected |
| 15 | Architecture | Existing diagram (embedded when PNG/JPG), components, relationships, module dependencies, comparison findings, generated diagrams (embedded), Mermaid sources |
| 16 | Module Explanations | Module and submodule explanations, one row each, or a "not requested" marker per module |

## Test sheets (04 to 11)
Eighteen columns: Test Case ID, Module, Submodule, Feature ID, Feature Name, Test Scenario, Preconditions, Test Data,
Detailed Steps, Expected Result, Test Category, Priority, Severity, Source Reference, Related API, Business Rule,
Automation Feasibility, Execution Status (always "Not Executed").

## Formatting
Header row frozen, filters on the primary table, wrapped text, status colours for coverage, priority, severity and
confidence, and internal hyperlinks (module and feature cells, the summary index, and traceability links).

## Validation
After writing, the file is reopened and checked: exactly 17 worksheets in order, test headers, unique IDs, mandatory
values, frozen headers, link targets, traceability references, embedded images, explanation row count, and cell limits.
A failed check is reported with its exact text and the CLI exits with code 1.
