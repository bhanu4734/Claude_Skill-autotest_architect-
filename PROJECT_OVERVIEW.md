# AutoTest Architect: Project Overview

AutoTest Architect is a reusable Claude Code skill (`/autotest-architect`) backed by a Python engine. Open an
application repository in Claude Code, run the skill, and it produces one Excel workbook that describes the
application and designs its tests.

The engine reads the source code, works out what the application contains, and writes the QA workbook from that
evidence. It is read-only: it never modifies the application and never executes the tests it designs.

This document describes the whole project: what it does, how it is built, how to install and use it, what it
produces, how it was validated, and what it does not do. Read `docs/VALIDATION.md` before relying on any accuracy figure.

---

## 1. Capabilities

| # | Capability | What it gives you |
|---|---|---|
| 1 | Discovery and analysis | Modules and submodules, screens, forms and fields with constraints, API endpoints, authentication and roles, database entities and keys, business rules, workflows and lifecycle states, external integrations, configuration and masked secrets |
| 2 | Architecture | Component and relationship model from evidence; Mermaid sources and PNG diagrams; comparison with a supplied diagram |
| 3 | Module explanations (optional) | Twenty evidence-based parts for every module and submodule, generated only when requested |
| 4 | Test design and coverage | Feature-level test cases with traceability, coverage statuses and metrics, gap list, duplicate and quality checks |

Everything lands in one consolidated workbook, `AutoTest_Architect_QA_Report.xlsx`, with 8 worksheets.

---

## 2. Supported technology

| Layer | Analysed |
|---|---|
| Frontend | React (JSX/TSX), Angular (TypeScript and templates), Vue single-file components, plain HTML and JavaScript |
| Backend | Python (Flask, FastAPI, Django, Django REST Framework, pydantic), Express, NestJS, Spring (Java and Kotlin), ASP.NET Core (C#) |
| Database | SQL DDL, SQLAlchemy, Django models, Prisma, JPA, Entity Framework Core, Mongoose |
| Detected, not analysed | Go, Ruby, PHP, Rust, Dart, Swift (reported as limitations; server layers in Go, Ruby, PHP and Rust mark their modules Partially Analysed) |

Parsing uses Python's `ast` module for Python and disciplined regular expressions for other languages. Every
discovered item records the file and line it came from.

---

## 3. How it works: the pipeline

The orchestrator runs nine stages. Each stage is a checkpoint in `progress_manifest.json`.

| Stage | Purpose |
|---|---|
| 1. Repository discovery | Inventory files, detect languages and frameworks, parse manifests and compose files, find entry points and CI/deployment files, record environment variable names and masked secrets |
| 2. Evidence collection | Run the frontend, backend, database and workflow engines; each emits `Evidence` records (kind, file, line, resource chain, data, confidence) |
| 3. Module catalogue | Map evidence to modules and submodules through resource chains; assign stable IDs (`MOD-001`...) |
| 4. Module processing | Process modules one at a time; build features, fields, APIs, entities, rules and workflows per module; reuse completed modules whose files are unchanged |
| 5. Architecture | Build components and relationships; write Mermaid sources and PNG renders; compare with a supplied diagram if one was given |
| 6. Documentation | Build module and submodule explanations (only if requested) |
| 7. Test design | Generate test cases and traceability links |
| 8. Coverage | Assign coverage statuses, compute metrics, run quality checks, list gaps |
| 9. Reporting | Write the 8-sheet workbook, reopen it, validate it |

The shared state is a `KnowledgeBase`, saved as `discovery_inventory.json`. All outputs are built from this one
inventory, so the architecture, explanations, tests and workbook stay consistent with each other.

### Key design rules
- **Evidence first.** Nothing is created without a source reference. Uncertain items are marked Inferred;
  missing ones are marked "Not evidenced".
- **Module = resource chain.** The first meaningful resource token (route segment, controller, entity, package folder)
  names the module; the second names the submodule. Generic tokens such as `api`, `v1`, `components`, `services`
  and `dto` never become module names.
- **Anchors.** A module exists only if it has an anchor (route, navigation, endpoint, entity, service or workflow).
  Form fields and buttons alone never create a module.
- **Status is honest.** A module is Completed only when every project layer that exists has evidence for it.
  Otherwise it is Partially Analysed or Blocked, with the reason recorded.
- **Read-only.** Target files are only read. The output folder is excluded from analysis.
- **No secret values.** Credential-like settings are reported with the value masked. `.env` files give variable names only.
- **Deterministic core.** Test cases and explanations come from templates over evidence. The Claude session running the
  skill can review them, but the engine never invents behaviour.
- **Resumable.** A module is reused from the previous run only when its status is Completed and the SHA-256 of every
  contributing file is unchanged.

---

## 4. Repository layout

```
autotest-architect/
├── README.md                       user guide: install, use, outputs, safety, limitations
├── PROJECT_OVERVIEW.md             this document
├── LICENSE                         MIT
├── CONTRIBUTING.md                 ground rules and how to add language support
├── CHANGELOG.md                    release history (1.0.0)
├── pyproject.toml                  package metadata; console script `autotest-architect`
├── requirements.txt                runtime and test dependencies
├── install.py                      copies the skill folder into a Claude skills location
├── .gitignore
│
├── src/autotest_architect/         the Python engine
│   ├── __main__.py, cli.py         command-line entry point (`python -m autotest_architect`)
│   ├── orchestrator.py             runs the nine stages; the only place stages are sequenced
│   ├── config.py                   run configuration, excluded directories, output paths
│   ├── logger.py                   file log (logs/analysis.log) and console warnings
│   ├── progress_manager.py         progress_manifest.json: module status, file hashes, checkpoints
│   ├── knowledge_base.py           shared inventory; save and load of discovery_inventory.json
│   ├── models/                     dataclasses: Module, Feature, FormField, Workflow, BusinessRule,
│   │                               ApiEndpoint, DatabaseEntity, TestCase, ArchComponent, ArchRelation
│   ├── discovery/
│   │   ├── common.py               Evidence record, resource-chain helpers, generic-token list
│   │   ├── repository_discovery.py inventory, languages, frameworks, configuration, secrets
│   │   ├── frontend_discovery.py   routes, navigation, forms, fields, buttons, API calls, imports
│   │   ├── backend_discovery.py    endpoints, auth and roles, DTO constraints, services, rules, integrations
│   │   ├── database_discovery.py   SQL, SQLAlchemy, Django, Prisma, JPA, EF Core, Mongoose entities
│   │   ├── workflow_analysis.py    state enums, CHECK constraints, lifecycle transitions
│   │   ├── module_mapper.py        evidence to module catalogue and stable IDs
│   │   └── module_builder.py       per-module records and status (sequential processing)
│   ├── architecture/
│   │   ├── architecture_engine.py  components and relationships with confidence
│   │   ├── diagram_generator.py    Mermaid sources and matplotlib PNG renders
│   │   ├── diagram_parser.py       reads Mermaid, PlantUML, DOT, SVG; manual reading for images
│   │   └── diagram_comparator.py   findings: missing, unverified, inconsistent, outdated
│   ├── documentation/
│   │   └── module_documentation.py twenty-part module and submodule explanations
│   ├── test_design/
│   │   ├── test_design_methods.py  partitions, boundaries, pairwise rows, transitions
│   │   └── test_case_generator.py  test cases, IDs, traceability links, sheet routing
│   ├── coverage/
│   │   └── coverage_validator.py   statuses, metrics, quality checks, gaps, design vs execution
│   └── reporting/
│       ├── excel_generator.py      the 8-worksheet workbook
│       ├── worksheet_builder.py    styling, freeze panes, filters, hyperlinks, conditional formatting
│       ├── diagram_embedder.py     embeds PNG and JPEG images
│       └── workbook_validator.py   reopens and checks the saved workbook
│
├── src/autotest_architect/skill_bundle/   the Claude Code skill, bundled in the package
│   ├── SKILL.md                    entry point: setup questions, run command, reporting rules
│   └── references/                 eleven documents explaining each engine and output
│
├── tests/
│   ├── conftest.py                 sys.path setup and path normalisation helper
│   ├── test_discovery.py           discovery quality, read-only, secrets, resume
│   ├── test_architecture.py        architecture, diagrams, comparison, documentation
│   ├── test_test_design.py         test generation, coverage, traceability
│   ├── test_excel.py               workbook structure, images, links, validation
│   ├── test_heldout.py             regression guard on the held-out results
│   ├── reference_inventory.py      hand-written reference inventories (REFERENCE, HELD_OUT)
│   ├── validate_heldout.py         scores the tool against the reference inventories
│   ├── make_examples.py            regenerates examples/ and templates/ from real runs
│   ├── run_pipeline.py             developer helper for one full run
│   ├── fixtures/                   standard sample applications and difficult/ cases (see section 9)
│   ├── reference_difficult.py      reference inventories for the difficult cases
│   └── test_difficult.py           difficult-case, empty-project, oversized-file and failure-isolation tests
│
├── docs/
│   ├── ARCHITECTURE.md             design, engines, decisions, phase plan
│   └── VALIDATION.md               methodology, results, defects found, limitations
│
├── examples/                       sample outputs from real runs (analysis, explanation, architecture)
└── templates/                      architecture diagram template; sample workbook
```

---

## 5. Installation

Two things are installed separately.

**The Python package** (once):

```
python -m pip install -e <path-to-autotest-architect>
```

Requires Python 3.10 or newer. Runtime dependencies: `openpyxl` and `matplotlib`.

**The Claude Code skill** (once):

```
python install.py                                           # personal: ~/.claude/skills/autotest-architect
python install.py --scope project --project path/to/app     # only for one project
python install.py --dry-run                                 # show what would be copied
```

Claude Code reads skills from `<skills folder>/<name>/SKILL.md`. The folder name is the command name, so the skill is
invoked as `/autotest-architect`. Check it with `/skills` in Claude Code.

---

## 6. Usage

### Through Claude Code
Open the application in Claude Code and run `/autotest-architect`. The skill:

1. Asks whether an existing architecture diagram exists. If yes, it takes the path. Text-based diagrams are parsed
   directly; for an image, Claude views it and writes the components it can see to
   `architecture/existing_diagram_manual.json`.
2. Asks whether detailed module explanations are wanted.
3. Runs the engine.
4. Reports: workbook path, stack, module statuses and reasons, design coverage (labelled as design only),
   comparison findings, limitations and open questions.

### From a terminal

```
python -m autotest_architect --project path/to/app --explanations no
python -m autotest_architect --project path/to/app --diagram docs/architecture.png --explanations yes
python -m autotest_architect --project path/to/app --fresh      # ignore resume state
```

Exit codes: `0` workbook written and validated; `1` workbook failed validation (issues are printed); `2` invalid arguments.

---

## 7. Outputs

```
<project>/AutoTest_Report/
├── AutoTest_Architect_QA_Report.xlsx   the deliverable
├── progress_manifest.json              module status, file hashes, checkpoints
├── discovery_inventory.json            every discovered item with its evidence reference
├── architecture/
│   ├── system_architecture.mmd / .png
│   ├── module_dependencies.mmd / .png
│   ├── data_flow.mmd / .png
│   ├── api_communication.mmd
│   ├── deployment.mmd                  only when deployment files exist
│   └── existing_diagram_manual.json    only when the user supplied an image and Claude recorded it
└── logs/analysis.log
```

### The workbook (8 worksheets)

| # | Worksheet | Contents |
|---|---|---|
| 1 | Summary | How to use the workbook, key numbers, coverage of the test design, links to every sheet |
| 2 | Modules & Fields | Every module with its status, then every form field with its validation rules |
| 3 | Flows & Architecture | One exact flow per endpoint (page to table), module dependencies, comparison with a supplied diagram, diagrams |
| 4 | Components | Every class, page, endpoint, table and external service, with a summary from the code |
| 5 | Test Cases | Every test case (18 columns), filterable by Test Category, Priority or Module |
| 6 | Coverage Gaps | Gaps with reasons and actions, quality checks, open questions |
| 7 | Explanations | Module explanations, only when requested for the run |
| 8 | Discovery Log | Run details, detected technology, masked secrets, limitations, files inspected |

## 8. Test design

| Technique | Where it is applied |
|---|---|
| Equivalence partitioning | Field values: valid, wrong format, non-numeric, malicious-looking text |
| Boundary-value analysis | Max and min length, min and max value; at and just beyond each limit |
| Pairwise combinations | Greedy covering array over the fields of each form (up to six fields) |
| State-transition testing | Each evidenced transition: positive and refused-from-wrong-state |
| Risk-based priority | Authentication and authorisation Critical; state-changing API and constraints High; formats Medium; navigation Low |

Expected results are derived from evidence. Where the source does not state the behaviour, the expected result says
"Requires clarification" and an open question is recorded. The engine does not invent expectations.

---

## 9. Validation

### Test suite
`python -m pytest` runs **140 tests**, all passing at the time of writing. They cover discovery quality, read-only
safety, secret masking, resume behaviour, architecture outputs, comparison categories, test-design properties,
traceability, workbook structure and validator sensitivity, and held-out regression thresholds.

### Fixtures
Sixteen sample applications live under `tests/fixtures/`: eight standard cases (below) and eight difficult cases in
`tests/fixtures/difficult/` (`docs_only`, `encoding_and_syntax`, `blueprint_factory`, `monorepo_dist_noise`,
`express_nested_routers`, `vue_lazy_routes`, `spring_multiline`, `secrets_and_binaries`), with references in
`tests/reference_difficult.py`. Their results are in `docs/VALIDATION.md`.

Standard cases:

| Fixture | Stack | Role |
|---|---|---|
| `crud_flask` | Flask, SQLAlchemy, pydantic | Development |
| `fullstack_express_react` | Express, React, PostgreSQL | Development |
| `spring_angular` | Spring Boot, Angular, JPA | Development |
| `erp_django` | Django, DRF | Development |
| `heldout/nest_vue_mongo` | NestJS, Vue, MongoDB | Held-out |
| `heldout/aspnet_sqlserver` | ASP.NET Core, EF Core, SQL Server | Held-out |
| `heldout/go_react_unsupported` | Go (unsupported), React | Held-out |
| `heldout/erp_flask_large` | Flask blueprints, SQLAlchemy, pydantic | Held-out |

Reference inventories in `tests/reference_inventory.py` were written by reading each source. The development
set was used while building the engine, so its results are a development measure only.

### Held-out results
The held-out references were written before the tool was run on those applications. The first run exposed 12
defects, which were fixed. The post-fix numbers are **no longer held out**, because the same applications were used
to tune the fixes. They are regression guards, not a fresh accuracy measure.

| Measure | Result after fixes (recall / precision) |
|---|---|
| Modules | 1.00 / 1.00 on all held-out applications with module expectations |
| Endpoints | 1.00 / 1.00 on applications with endpoint expectations |
| Authentication required | 1.00 / 1.00 |
| Authentication declared none | 1.00 / 1.00 |
| Entities, fields, business rules, workflow states, roles | 1.00 / 1.00 where expected |
| Unsupported Go backend | Limitation reported; module marked Partially Analysed |

Every held-out workbook passed post-write validation.

### Safety checks
- A copied fixture is hashed before and after a run, including a run whose output folder sits inside the project. No source file changes.
- A test searches the serialised inventory for a known secret value and finds none.
- Designed versus executed is stated as designed = executed + not executed, with executed = 0.

---

## 10. Limitations

**Analysis**
- Heuristic parsing, not a compiler or type checker. Status codes, roles and rules appear only where the source states them.
- Go, Ruby, PHP, Rust, Dart and Swift are not analysed. Server code in Go, Ruby, PHP and Rust is reported, and its modules are not marked complete.
- Lazy-loaded route components (`() => import(...)`) are not reliably named. This was not measured.
- Business purpose comes only from documentation that names the module. Most projects will show "Not evidenced".
- Module boundaries follow naming conventions. Monorepos with unusual layouts can split or merge modules.

**Presentation**
- Module names are singular keys, so `sales` displays as "Sale". The key is stable; the display is cosmetic and not yet fixed.
- Partially Analysed means a project layer had no evidence for that module. It is not a judgement that the code is wrong.

**Not verified**
- The workbook was not opened in Microsoft Excel or LibreOffice. It was checked with openpyxl and by inspecting the zip container.
- `/autotest-architect` was not run in a live Claude Code session. The skill folder layout was checked against a skill already installed on the development machine.
- Performance on large repositories was not measured. The largest fixture has about a dozen endpoints.
- Accuracy on new applications is unknown until tested on applications nobody has tuned against.

**Scope**
- The engine designs tests; it does not run them. It does not call the application's APIs or database.
- Discovery completeness is not claimed. The workbook says so.

---

## 11. Design decisions

| Decision | Reason |
|---|---|
| Python `ast` for Python, regex for other languages | Stdlib only for parsing; every item keeps file and line |
| matplotlib for PNG diagrams; Mermaid source also written | No Node tooling needed; Mermaid stays the maintainable source |
| Manual reading file for supplied images | Python cannot read PNG, JPG or PDF; Claude can view them and record components |
| Two installs: pip package and skill folder | The skill is what Claude Code reads; the package is what the skill runs |
| Excel as the only deliverable format | The spec requires the workbook; failures are reported, never replaced by CSV |
| Inventories as sections of Modules & Fields | The workbook was reduced from 17 worksheets to 8 at the user's request; endpoints, entities, rules and workflows sit inside the module and flow sections |
| No pandas; no PyYAML | Not needed; PyYAML was listed but unused and was removed |
| Singular module keys | Keeps `employee` and `employees` as one module |
| Resume by file hash, not timestamp | Changed content is detected reliably |

---

## 12. Development

```
python -m pip install -e ".[dev]"
python -m pytest                          # 140 tests
python tests/validate_heldout.py          # scores against the reference inventories
python tests/make_examples.py             # regenerates examples/ and templates/
```

To add language support, follow `CONTRIBUTING.md`: detect it in `repository_discovery.py`, extract evidence in the
relevant engine, add a fixture and its reference **before** running the tool on it, and add tests.

Keep the workbook at 8 worksheets in order; the validator enforces it.

---

## 13. Status

| Item | State |
|---|---|
| Version | 1.0.0 |
| Phases 1 to 6 | Complete, each verified before the next |
| Tests | 140 passing; pyflakes clean on the package |
| Licence | MIT |
| Version control | Not a git repository; nothing committed |
