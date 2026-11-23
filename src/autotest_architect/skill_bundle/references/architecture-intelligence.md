# Architecture intelligence

Sources: `src/autotest_architect/architecture/architecture_engine.py`, `diagram_generator.py`

## Components
Built from evidence only:
- **Frontend app**: the detected frontend framework, or "Frontend application" (Inferred) when only screens are seen.
- **Backend service**: the detected backend framework with "API", or "Backend API" (Inferred).
- **Database**: each database technology in configuration or manifests (Confirmed), or a database inferred from entities alone (Inferred).
- **External service**: each external integration with its file reference (Confirmed).
- **Infrastructure**: non-database compose services and Dockerfiles (Confirmed).
- **Module**: one per discovered module, used for the module dependency view.

## Relationships
- Frontend to backend: Confirmed when client call sites exist; otherwise Inferred and labelled as such.
- Backend to database: Confirmed when entities are defined; otherwise Inferred (dependency evidence only).
- Backend to external: Confirmed, with the call site.
- Module to module: Confirmed from cross-module imports and foreign keys.

## Diagrams produced
| File | Content |
|---|---|
| `system_architecture.mmd` / `.png` | Components by layer and their relationships |
| `module_dependencies.mmd` / `.png` | Module dependency graph |
| `data_flow.mmd` / `.png` | Per module: screens, API endpoints and entities |
| `api_communication.mmd` | Client call sites to endpoints |
| `deployment.mmd` | Only when compose or deployment files exist |

Mermaid is the maintained source. PNGs are rendered in Python with matplotlib, so no Node tooling is needed.
Solid arrows are Confirmed; dashed arrows are Inferred or Unverified. Components marked "(inferred)" are labelled in the picture.

## Rules
Never invent a component, API or connection. If a layer has no evidence it is absent, not guessed.
