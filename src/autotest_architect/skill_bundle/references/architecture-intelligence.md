# Architecture intelligence

Sources: `src/autotest_architect/architecture/architecture_engine.py`, `flows.py`, `diagram_generator.py`

## Components
Built from evidence only:
- **Frontend app**: the detected frontend framework, or "Frontend application" (Inferred) when only screens are seen.
- **Backend service**: the detected backend framework with "API", or "Backend API" (Inferred).
- **Database**: each database technology in configuration or manifests (Confirmed), or one inferred from entities alone (Inferred).
- **External service**: each outside host the code calls, with its file reference. Only the request is described.
- **Infrastructure**: non-database compose services and Dockerfiles (Confirmed).
- **Module**: one per discovered business area.

## Flows
One flow per endpoint: page, API call, endpoint, controller method, service method, repository method, table. Each
step keeps its file and line. A step that cannot be resolved stops the flow there, and the flow says where it stopped
("Ends at a service", "no calling page was found").

## Relationships
- Frontend to backend: Confirmed when client call sites exist; otherwise Inferred.
- Backend to database: Confirmed when entities are defined; otherwise Inferred.
- Module to module: Confirmed from cross-module imports and foreign keys.

## Pictures produced (`<output>/technical/diagrams/`)
| File | Content |
|---|---|
| `system_architecture.png` | Frontend, backend and database as three boxes with real counts (screens, form fields, endpoints, business areas, tables); outside services below when the code calls any |
| `table_access.png` | A matrix: which business area reads or writes which table. Each cell gives the number of request paths and R, W, R/W, or ? |
| `module_dependencies.png` | A matrix: which area uses which. Drawn only when at least one area uses another |
| `data_flow.png` | A shaded table: screens, endpoints and tables per business area |
| `modules/<ID>_<Area>.png` | One picture per area: one row per request path, its steps in columns from page to table, and the tables it reads or writes. Pictures from an earlier run are removed first |
| `*.mmd` | Mermaid sources for system architecture, module dependencies, data flow, API communication, and deployment when present |

Matrices and tables are used where a graph would cross its own lines. Pictures are rendered in Python with matplotlib.

## Reads and writes
R and W come from the repository method names in each request path, counted per table: a path that reads users and
writes notifications is R for users and W for notifications. `save`, `insert`, `update`, `delete` and similar are
writes; `find`, `get`, `select`, `count` and similar are reads. A method whose name says neither (`process()`) is
not guessed: the cell shows `?`, or `R?` when reads are mixed with an unclear method.

## Rules
Never invent a component, API or connection. If a layer has no evidence it is absent, not guessed.
