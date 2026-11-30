# Coverage validation

Source: `src/autotest_architect/coverage/coverage_validator.py`

## Statuses
- **Covered**: the item has the tests its kind needs (for example, an endpoint has a positive test and a negative or auth test;
  a `denyAll()` endpoint, which no call can pass, needs its 401 and 403 refusal tests).
- **Partially Covered**: some needed tests exist, not all.
- **Not Tested**: no test maps to the item.
- **Requires Clarification**: the expected behaviour is not evidenced (unauthenticated endpoints, unknown lifecycle states).
- **Not Applicable**: the reason is recorded (no constraints to test, hidden field).

A business area with no endpoint, screen or table is not listed as a module. It appears as one limitation line
("Not listed as modules"), so the module list only holds areas that can be tested.

## Metrics
Each dimension reports covered over applicable items. When nothing applies, the metric shows "not applicable" instead of 0%.
- Modules analysed, and modules fully analysed (Completed)
- Features with tests
- Form fields with validation tests
- Endpoints with tests
- Business rules with tests
- Workflows with tests
- Tables with constraint tests

## Design versus execution
Coverage describes test design only. The number of executed tests is always zero from this tool.

## Quality checks (Coverage Gaps sheet)
- Test case IDs are unique across the workbook.
- Duplicate scenarios (same module, feature, category, scenario and source) are prevented and re-checked.
- Mandatory fields are populated in every test case.
- Source references point at files that exist in the project.
- Expected results are specific: a result under five words, or wording shared by more than three different features,
  is reported for review.

## Discovery completeness
Not claimed. The metrics measure what was discovered. The limitations list what the analysis could not see.
