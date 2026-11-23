# Coverage validation

Source: `src/autotest_architect/coverage/coverage_validator.py`

## Statuses
- **Covered**: the item has the tests its kind needs (for example, an endpoint has a positive test and a negative or auth test).
- **Partially Covered**: some needed tests exist, not all.
- **Not Tested**: no test maps to the item.
- **Blocked**: the item cannot be analysed (for example, a module with no discoverable features).
- **Requires Clarification**: the expected behaviour is not evidenced (unauthenticated endpoints, unknown lifecycle states).
- **Not Applicable**: the reason is recorded (no constraints to test, hidden field).

## Metrics
Each dimension reports covered over applicable items. When nothing applies, the metric shows N/A instead of 0%.
- Module discovery (analysed) and modules fully analysed (Completed)
- Feature-to-test mapping
- Field validation
- API coverage
- Business rule coverage
- Workflow coverage
- Database constraint coverage

## Design versus execution
The workbook states the number of test cases **designed** and the number **executed**. The second is always zero from this
tool. Coverage describes design only.

## Quality checks (Coverage Gaps sheet)
- Test case IDs are unique across all test worksheets.
- Duplicate scenarios (same module, feature, category, scenario and source) are prevented and re-checked.
- Mandatory fields are populated in every test case.
- Source references point at files that exist in the project.

## Discovery completeness
Not claimed. The metrics measure what was discovered. The Discovery Log lists limitations and the modules that were not fully analysed.
