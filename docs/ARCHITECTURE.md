# AutoTest Architect – Architecture and Implementation Plan (Phase 1)

## Goal
A reusable, Python-implemented Claude Code Skill (`/autotest-architect`) that analyses the
currently opened application repository read-only and writes one consolidated Excel QA report
plus supporting JSON/Mermaid/log artefacts into `<project>/AutoTest_Report/`.

## Two artefacts, kept separate
| Artefact | Location after install | Purpose |
|---|---|---|
| Python package `autotest_architect` | `pip install -e .` (or `pip install .`) | All executable logic |
| Claude Code skill folder `autotest-architect` | `~/.claude/skills/autotest-architect/` (personal) or `.claude/skills/autotest-architect/` (project) | `SKILL.md` entry point + `references/` instructions that call the package |

The development repository is **not** the installed skill. `install.py` copies the skill folder
into the Claude skills directory. Skill invocation is `/autotest-architect` (the folder name / `name:`
frontmatter).

## Engines (logical modules → Python packages)
1. Repository discovery – `discovery/repository_discovery.py`: languages, manifests, frameworks, entry points, env var names (never values), CI/deployment files, secret-like settings (masked).
2. Frontend discovery – `discovery/frontend_discovery.py`: routes, navigation, forms, input fields + constraints, buttons, client API calls, imports.
3. Backend discovery – `discovery/backend_discovery.py`: endpoints (Flask, FastAPI, Django, Express, NestJS, Spring, ASP.NET), auth, roles, DTO validations, services, business-rule candidates, external integrations.
4. Database discovery – `discovery/database_discovery.py`: SQL DDL, SQLAlchemy, Django models, Prisma, JPA, EF Core, Mongoose.
5. Workflow analysis – `discovery/workflow_analysis.py`: state enums, status CHECK constraints, lifecycle transitions.
6. Module mapping – `discovery/module_mapper.py`: assigns each evidence item to a module/submodule via resource chains.
7. Module builder – `discovery/module_builder.py`: builds features, fields, APIs, entities, rules, workflows per module (sequential).
8. Architecture intelligence – `architecture/`: component/relationship model, Mermaid generation, PNG rendering (matplotlib), existing-diagram parsing and comparison.
9. Documentation – `documentation/module_documentation.py`: 20-field evidence-based module explanations (only when requested).
10. Test design – `test_design/`: category-based test generation using equivalence partitioning, boundary values, decision/state transitions.
11. Coverage validation – `coverage/coverage_validator.py`: statuses, metrics, duplicates, missing information.
12. Reporting – `reporting/`: 8-sheet openpyxl workbook, embedded images, validator.

Central orchestrator: `orchestrator.py`. Shared state: `knowledge_base.py`. Resumability: `progress_manager.py`
(`progress_manifest.json` with per-file SHA-256 hashes per module).

## Key design decisions
- **Evidence first.** Engines emit `Evidence` records (file, line, resource chain, data, confidence). Nothing is created without evidence; uncertain items are marked `Inferred`, unknowns are marked `Not evidenced`.
- **Standard library parsing where possible.** Python uses `ast`; other languages use disciplined regex/line parsers. Unsupported languages are reported as limitations, never silently skipped.
- **Module = resource chain.** Module key comes from the first meaningful resource token (route segment, controller/entity name, container directory). Submodule = second token. Generic tokens (api, v1, components, services…) are filtered.
- **Read-only.** Target files are only read. Output goes to `AutoTest_Report/`, which is excluded from discovery.
- **No secret values.** Credential-like settings are reported by file and key name with the value masked; `.env` files are parsed for key names only.
- **Deterministic core.** Test cases and explanations are generated from structured evidence with templates. The Claude session running the skill can review and enrich the output, but the core never invents behaviour.
- **Diagram rendering in Python.** Mermaid source is written as maintainable `.mmd` artefacts. PNG renders use matplotlib, so no Node/mermaid-cli is required.
- **Resumability.** A module is reused from the previous inventory only when it was `Completed` and none of its contributing files changed (SHA-256 match).

## Dependencies
Runtime: `openpyxl`, `PyYAML`, `matplotlib` (brings Pillow). Dev: `pytest`.
`pandas` was deliberately not added: the workbook and metrics are simple enough for the standard library and openpyxl.

## Phase plan
| Phase | Scope | Exit check |
|---|---|---|
| 1 | Architecture, package layout, data models, plan (this file) | Models import; layout matches spec |
| 2 | Repository/frontend/backend/database/workflow discovery, mapping, sequential processing, progress manifest | Discovery unit tests on fixtures |
| 3 | Architecture engine, Mermaid + PNG, existing-diagram comparison, module explanations | Architecture/doc tests |
| 4 | Test generation, traceability, coverage metrics, duplicate detection | Test-design/coverage tests |
| 5 | 8-sheet Excel, embedded images, validator | Excel tests, reopen + validate |
| 6 | Multi-stack validation (CRUD Flask, React+Express+Postgres, Spring+Angular, ERP-style Django), read-only hash check, resume check, recall vs. reference inventory; SKILL.md, README, install script | Recorded results in docs/VALIDATION.md |

## Known limitations (stated up front)
- Regex/AST heuristics, not full compilers or type checkers. Expected status codes, roles and business rules are only reported when they appear in source.
- Go, Ruby, PHP, Rust, Dart and Swift files are detected and reported as unanalysed.
- Module boundaries follow naming conventions. Monorepos with unusual layouts may produce merged or split modules; the Discovery Log shows the evidence behind each module.
- Recall is measured against hand-written reference inventories for the validation fixtures only. It is not a claim about every application.
