# Test design methodology

Source: `src/autotest_architect/test_design/`. Test cases are derived from evidence. Nothing is executed.

## Techniques
- **Equivalence partitioning**: a valid representative, invalid partitions (wrong format, non-numeric, malicious-looking text).
- **Boundary-value analysis**: at and just beyond each evidenced limit (max length, min length, min/max value).
- **Pairwise combinations**: for each form of up to six fields, a greedy covering array of valid and invalid values.
- **State transitions**: each evidenced transition gets a positive and a negative test.
- **Risk-based priority**: authentication and authorisation are Critical; state-changing API calls and constraint
  tests are High; boundaries and format checks Medium; navigation and accessibility Low.

## Coverage by source
| Evidence | Tests generated |
|---|---|
| Screen | Loads and shows its data (names the data calls, or says only rendering is checked); navigation; actions |
| Component with props | One test per prop: a value prop is shown, `children` is rendered, an `onX` handler is called once; styling props (style, className) are skipped |
| Endpoint | Valid request; invalid payload (mutating); unauthenticated request refused (login needed), accepted (public), or a clarification when no rule is found; one role-denied request for a user who has none of the allowed roles |
| Call to a service outside the repository | One request test: what the app sends. The response is never tested |
| Field | Valid value; mandatory-blank; partitions; boundaries; injection text. A controller's inputs are "the request it receives", not a form |
| Form combination | Pairwise rows across the form's fields |
| Entity | Primary-key duplicate; NOT NULL per column; UNIQUE per column; foreign-key integrity |
| Business rule | The rule's own text, broken and met |
| Workflow | Lifecycle through states; each transition; refused transition |
| Client call site | The screen shows data from the endpoint; a failure is shown to the user |

## Expected results
Derived from the evidence and specific: they name the endpoint, table, column, form or rule they check. Where the
source does not state the behaviour, the result says so ("Requires clarification: ... is not evidenced in the source")
and the case is listed in the Coverage Gaps sheet. No expectation is invented. Very short or widely repeated wording
is reported by the quality check.
- Sign-in steps follow the endpoint's rule: no sign-in for public endpoints, a user with the allowed role, or any
  signed-in user. A `denyAll()` endpoint expects 403 for everyone. It gets only refusal tests (401 without a token, 403
  for every signed-in user): no success, invalid-payload or role tests, because no call to it can succeed.
- A screen behind a route guard gets a test that a visitor who is not signed in cannot open it.

## Synthetic data
Test data is always synthetic: `qa.user@example.com`, placeholder text, and generated lengths. No real data is used.

## IDs
All test cases are on one sheet (5 Test Cases). Module-scoped tests use the module code (EMP-001). API, DB, E2E, INT,
AUTH and SEC families are numbered across the whole workbook. Duplicate scenarios are prevented and re-checked.
