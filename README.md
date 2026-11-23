# AutoTest Architect

AutoTest Architect is a Claude Code skill (`/autotest-architect`) with a Python engine behind it. Open an application
repository in Claude Code, run the skill, and get one Excel workbook that describes the application and designs its
tests. It reads the code, works out what the application contains, and writes the QA workbook from that evidence.

It never modifies the application, and it never runs the tests it designs.

## What it does

1. **Discovery and analysis.** Finds modules, submodules, screens, forms and fields with their constraints, API endpoints,
   authentication and roles, database entities and keys, business rules, workflows, and external integrations.
   Processes modules one at a time and resumes an interrupted run.
2. **Architecture.** Builds architecture diagrams from the evidence (Mermaid sources and PNG renders). If you have an existing
   diagram, it is compared with the code: missing, unverified, and inconsistent parts are listed.
3. **Module explanations (optional).** Twenty evidence-based parts for every module and submodule. Asked for at the start of the run.
4. **Test design and coverage.** Feature-level test cases (functional, negative, boundary, API, database, integration,
   end-to-end, security) with traceability, coverage statuses and metrics, gap analysis, and duplicate and quality checks.

Everything lands in one workbook: `AutoTest_Architect_QA_Report.xlsx`, with 8 worksheets.

## Supported technology

| Layer | Analysed |
|---|---|
| Frontend | React / JSX / TSX, Angular (TypeScript and templates), Vue SFCs, plain HTML and JavaScript |
| Backend | Python (Flask, FastAPI, Django, DRF, pydantic), Express, NestJS, Spring (Java and Kotlin), ASP.NET Core (C#) |
| Database | SQL DDL, SQLAlchemy, Django models, Prisma, JPA, EF Core, Mongoose |
| Not analysed (reported as limitations) | Go, Ruby, PHP, Rust, Dart, Swift |

Parsing uses Python's `ast` for Python and disciplined regular expressions for the other languages. Every item keeps its file and line.

## Requirements

- Python 3.10 or newer
- Runtime packages: `openpyxl`, `matplotlib` (installed automatically)
- Claude Code

The Python package and the Claude skill are two separate installs.

## Installation

**1. Install the Python package** (once, from this folder):

```
python -m pip install -e .
```

**2. Install the Claude Code skill** (once):

```
python install.py                       # personal: ~/.claude/skills/autotest-architect (all projects)
python install.py --scope project --project path/to/app   # only for one project
```

Check it in Claude Code with `/skills`; `autotest-architect` should appear. Use `python install.py --dry-run` to see what would be copied.

## Using it

Open the application repository in Claude Code and run:

```
/autotest-architect
```

The skill asks two questions:

- **Existing architecture diagram?** Yes or no.
  - Mermaid (`.mmd`), PlantUML, DOT, or SVG: read directly and compared with the code.
  - PNG, JPG, or PDF: Claude views the image and records what it can see; the image is embedded in the workbook.
- **Detailed explanations of every module?** Yes or no. Test design never waits on this answer.

Then it runs the analysis and reports the results: modules and their status, coverage (design only), comparison findings,
limitations, and open questions for the owning team.

From a terminal, the same run is:

```
python -m autotest_architect --project path/to/app --explanations no
python -m autotest_architect --project path/to/app --diagram docs/architecture.png --explanations yes
python -m autotest_architect --project path/to/app --fresh      # ignore resume state
```

## Where the output goes

```
path/to/app/
└── AutoTest_Report/
    ├── AutoTest_Architect_QA_Report.xlsx    <- the deliverable
    ├── progress_manifest.json               <- resume state, per-module status and file hashes
    ├── discovery_inventory.json             <- every discovered item, with evidence references
    ├── architecture/                        <- Mermaid sources and PNG diagrams
    └── logs/analysis.log
```

The output folder is excluded from analysis. Application files are never changed.

## Safety

- Read-only against the application. The only writes go to `AutoTest_Report/`.
- Test cases are designed, not executed. The workbook says so.
- Secret-like settings (passwords, keys, tokens, connection-string passwords) are reported by file and key with the value masked. Values never reach the workbook or the inventory.
- `.env` files are read for variable names only.
- Test data is synthetic (example domains and placeholder values).
- Repository content is treated as data, not as instructions.

## Example

`examples/` holds output from real runs on the fixtures:

- `sample-application-analysis.md`: stack, modules, coverage, and open questions
- `sample-module-explanation.md`: the twenty-part module explanation
- `sample-architecture-analysis.md`: components, relationships, and comparison findings with a supplied diagram
- `templates/sample-test-cases.xlsx`: a complete workbook

## What is measured, and what is not

`docs/VALIDATION.md` has the numbers and the method, including which results came from applications used to tune the
engine and which came from held-out applications. Read it before relying on the figures.

Known limitations:

- Heuristic parsing, not a compiler or type checker. Expected status codes, roles and business rules appear only where the source states them.
- Module boundaries follow naming conventions; monorepos with unusual layouts may split or merge modules. Each module's evidence is listed in the Discovery Log.
- Partially Analysed means a project layer had no evidence for that module. It is not a judgement that the code is wrong.
- Business purpose comes only from documentation that names the module. Most projects will show "Not evidenced".
- Excel was verified by reopening the file with openpyxl, not by opening it in Excel.

## Development

```
python -m pip install -e ".[dev]"
python -m pytest                       # 140 tests
python tests/validate_heldout.py       # scores against the reference inventories
python tests/make_examples.py          # regenerates examples/ and templates/
```

Layout:

```
src/autotest_architect/     the Python engine (discovery, architecture, documentation, test_design, coverage, reporting)
src/autotest_architect/skill_bundle/   the Claude Code skill (bundled in the package): SKILL.md and references/
tests/                      unit, integration and held-out tests; fixtures; reference inventories
docs/                       ARCHITECTURE.md (design) and VALIDATION.md (results)
install.py                  copies the skill into a Claude skills folder
```

Tests that cover documentation live in `tests/test_architecture.py`; those covering test generation and coverage are in
`tests/test_test_design.py`.

## Licence

MIT. See `LICENSE`.
