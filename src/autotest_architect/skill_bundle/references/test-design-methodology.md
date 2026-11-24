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
| Component with props | One test per prop: the value passed in is the value shown |
| Endpoint | Valid request; invalid payload (mutating); unauthenticated request (or a clarification when auth is not evidenced); role-denied request |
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

## Synthetic data
Test data is always synthetic: `qa.user@example.com`, placeholder text, and generated lengths. No real data is used.

## IDs
All test cases are on one sheet (5 Test Cases). Module-scoped tests use the module code (EMP-001). API, DB, E2E, INT,
AUTH and SEC families are numbered across the whole workbook. Duplicate scenarios are prevented and re-checked.
