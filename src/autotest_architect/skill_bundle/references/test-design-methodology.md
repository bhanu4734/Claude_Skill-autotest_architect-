# Test design methodology

Source: `src/autotest_architect/test_design/`. Test cases are derived from evidence. Nothing is executed.

## Techniques
- **Equivalence partitioning**: a valid representative, invalid partitions (wrong format, non-numeric, malicious-looking text).
- **Boundary-value analysis**: at and just beyond each evidenced limit (max length, min length, min/max value).
- **Pairwise combinations**: for each form of up to six fields, a greedy covering array of valid and invalid values
  keeps every pair of fields covered without exhaustive combinations.
- **State transitions**: each evidenced transition gets a positive and a negative test.
- **Risk-based priority**: authentication and authorisation are Critical; state-changing API calls and constraint
  tests are High; boundaries and format checks Medium; navigation and accessibility Low.

## Coverage by source
| Evidence | Tests generated |
|---|---|
| Screen | Loads and shows its data; navigation link; actions (create, update, delete, approve) |
| Endpoint | Valid request; invalid payload (mutating); unauthenticated request (or a clarification when auth is not evidenced); role-denied request |
| Field | Valid value (frontend forms); mandatory-blank (required); partitions; boundaries; injection text (frontend text) |
| Form combination | Pairwise rows across the form's fields |
| Entity | Primary-key duplicate; NOT NULL per column; UNIQUE per column; foreign-key integrity |
| Business rule | Rule violation (exceptions) or rule behaviour (service logic) |
| Workflow | Lifecycle through states; each transition; refused transition |
| External call | Integration with the external service |
| Client call site | Screen shows data from the endpoint; failure is shown to the user |

## Expected results
Derived from the evidence. Where the source does not state the behaviour, the expected result says so:
"Requires clarification: the expected response for an unauthenticated request is not evidenced in the source."
The case is then listed in the Coverage Gaps sheet with an open question. No expectation is invented.

## Synthetic data
Test data is always synthetic: `qa.user@example.com`, placeholder text, and generated lengths. Injection text is a
fixed sample used to check safe handling. No real data is written anywhere.

## IDs
Module-scoped tests use the module code (EMP-001). API, DB, E2E, INT, AUTH and SEC families are numbered across
the whole workbook so they are unique. Duplicate scenarios are prevented during generation and re-checked afterwards.
