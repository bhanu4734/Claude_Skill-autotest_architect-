# Workflow analysis

Source: `src/autotest_architect/discovery/workflow_analysis.py`

## Where states come from
- Enums named like status, state, stage, phase, lifecycle, workflow or approval, with at least two members:
  Python `Enum`, Java/Kotlin `enum`, C# `enum`, TypeScript `enum`.
- Constant objects or arrays of uppercase states that include at least two well-known states (PENDING, APPROVED,
  DRAFT, SHIPPED, and so on).
- SQL `CHECK (status IN (...))` on a status-like column. These are confirmed states.

## Transitions
Endpoints whose last path segment is a lifecycle verb (`approve`, `reject`, `submit`, `cancel`, `complete`,
`close`, `activate`, `publish`, `archive`, `ship`, `refund`, and similar) become transitions.
The target state is matched by name only when exactly one state fits (`approve` -> `APPROVED`).
Otherwise the target is reported as **not evidenced**, and the workbook asks for the lifecycle to be confirmed.

## What a workflow gives the test plan
- One lifecycle test that walks the evidenced states.
- For each transition: a positive test (moves to the target state) and a negative test (refused from a state that
  does not permit it).
- A workflow with states but no transitions gets the lifecycle test only, and the gap is reported.

## Known limits
- Permitted source states are not inferred. They must come from the owning team, so negative transition tests
  describe a state that does not permit the transition, without naming it.
