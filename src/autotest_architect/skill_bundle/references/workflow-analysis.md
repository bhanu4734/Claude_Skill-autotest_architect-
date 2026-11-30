# Workflow analysis

Source: `src/autotest_architect/discovery/workflow_analysis.py`

## Where states come from
- A list named like status, state, stage, phase, lifecycle, workflow or approval, whose items are all constant names
  (`PENDING`, `APPROVED`) or all PascalCase names (`Draft`, `InReview`, as C# and TypeScript write them): enums in
  Python, Java, Kotlin, C# and TypeScript, and constant objects or arrays.
- Any other list only when at least 60% of its items are well-known states (PENDING, DRAFT, SHIPPED, and so on).
- SQL `CHECK (status IN (...))` on a status-like column. These are confirmed states.

A list with more than twelve items, or one whose items are not states (table column definitions, style maps such as
`label, color, bg`, option lists), is never treated as a workflow. The same states of the same subject found in several
places (a backend enum, its frontend copy `STATUS_OPTIONS`, a database constraint) are reported once, under the backend
enum's name. The subject comes from the name (`OrderStatus` -> order, `orders.payment_status` -> payment) or, for a bare
`Status`, from the file's area. Two subjects with the same states (`OrderStatus` and `PaymentStatus`, both
PENDING/PAID/CANCELLED) stay two workflows.

## Transitions
Endpoints whose last path segment is a lifecycle verb (`approve`, `reject`, `submit`, `cancel`, `complete`, `close`,
`activate`, `publish`, `archive`, `ship`, `refund`, `pay`, and similar) become transitions. The target state is matched
by name only when exactly one state fits (`approve` -> `APPROVED`); otherwise it is reported as not evidenced.

## What a workflow gives the test plan
- One lifecycle test that walks the evidenced states.
- For each transition: a positive test and a negative test (refused from a state that does not permit it).
- A workflow with states but no transitions gets the lifecycle test only, and the gap is reported.

## Known limits
Permitted source states are not inferred. They must come from the owning team.
