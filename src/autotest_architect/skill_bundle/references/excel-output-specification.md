# Excel output specification

Source: `src/autotest_architect/reporting/excel_generator.py`. File: `AutoTest_Architect_QA_Report.xlsx` in the output folder.

The workbook is the primary deliverable for testing. If it cannot be written, the run fails and says why. It is never
replaced by CSV or another format. If the file is open in Excel, the run stops and asks the user to close it.

| # | Worksheet | Contents |
|---|---|---|
| 1 | Summary | Dashboard: number tiles, "Read first" notes, design coverage with data bars, a native chart of test cases by category, key numbers, links to every sheet |
| 2 | Modules & Fields | Section A: one row per module (status, layers, counts). Section B: every form field with its constraints |
| 3 | Flows & Architecture | Section A: one flow per endpoint, from page to table. Then relationships, module dependencies, comparison with a supplied diagram, and the embedded pictures |
| 4 | Components | Every class, page, endpoint, table and outside service, each with a summary from the code |
| 5 | Test Cases | Every test case in one table; filter by Test Category, Priority or Module |
| 6 | Coverage Gaps | Gaps with reason and action; quality checks; open questions |
| 7 | Explanations | Section A: one row per module with its purpose, screens, every endpoint in plain language, tables, rules and gaps. Section B: the detailed explanation of each module and submodule. When explanations were not requested, the sheet says so |
| 8 | Discovery Log | Run details, detected technology, masked secrets, limitations, files inspected |

## Test Cases sheet
Eighteen columns: Test Case ID, Module, Submodule, Feature ID, Feature Name, Test Scenario, Preconditions, Test Data,
Detailed Steps, Expected Result, Test Category, Priority, Severity, Source Reference, Related API, Business Rule,
Automation Feasibility, Execution Status (always "Not Executed"). The Module cell links to the module's row.

## Formatting
A dark title banner on every sheet, blue section headings, a dark header row with banded rows, coloured tabs, set
column widths, landscape printing fitted to the page width. Header row frozen and filters on each main table, wrapped
text, status colours (always next to the status text) for status, priority, severity and completeness, and internal
links (summary index, module cells, endpoint names in Components to their flow).

## Validation
After writing, the file is reopened and checked: the eight sheets in order, the test header, unique test IDs, every
test case's feature exists, mandatory values, frozen header, link targets, embedded pictures, the number of
explanation rows (Section B), cell limits and leftover placeholder text. A failed check is reported with its exact
text and the CLI exits with code 1.
