# Sample architecture analysis

Generated from the `fullstack_express_react` fixture with the sample diagram `tests/fixtures/diagrams/fullstack_existing.mmd`.

## Components (repository evidence)
| ID | Component | Type | Layer | Confidence |
|---|---|---|---|---|
| ARC-001 | React | Frontend app | Frontend | Confirmed |
| ARC-002 | Express API | Backend service | Backend | Confirmed |
| ARC-003 | PostgreSQL | Database | Database | Confirmed |

## Relationships
| ID | From | To | Relationship | Confidence |
|---|---|---|---|---|
| REL-001 | React | Express API | HTTP API calls (4 call sites) | Confirmed |
| REL-002 | Express API | PostgreSQL | persists data (ORM / SQL) | Confirmed |

## Comparison with the supplied diagram
| Category | Item | Detail | Confidence |
|---|---|---|---|
| Unverified component | Legacy PHP portal | Shown in the diagram but not verified in the repository. It may be an external service or a separately managed repository. | Unverified |
| Potentially outdated | Legacy PHP portal | Label suggests the element may be outdated; confirm with the owning team. | Unverified |
| Unverified component | Redis cache | Shown in the diagram but not verified in the repository. It may be an external service or a separately managed repository. | Unverified |
| Unverified component | Stripe | Shown in the diagram but not verified in the repository. It may be an external service or a separately managed repository. | Unverified |
| Consistent relationship | React Frontend -> Express API | Relationship is supported by repository evidence (HTTPS). | Confirmed |
| Consistent relationship | Express API -> PostgreSQL | Relationship is supported by repository evidence (no label). | Confirmed |
| Unverified relationship | Express API -> Redis cache | Relationship label '(none)' involves an element the repository does not confirm. | Unverified |
| Unverified relationship | Express API -> Stripe | Relationship label '(none)' involves an element the repository does not confirm. | Unverified |
| Unverified relationship | React Frontend -> Legacy PHP portal | Relationship label '(none)' involves an element the repository does not confirm. | Unverified |

Diagrams produced: api_communication.mmd, data_flow.mmd, data_flow.png, module_dependencies.mmd, module_dependencies.png, system_architecture.mmd, system_architecture.png
