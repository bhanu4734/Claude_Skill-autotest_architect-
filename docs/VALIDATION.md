# Validation record (Phase 6)

## What was validated, and how honest each number is

There are two kinds of fixture. Only one of them gives an accuracy measure.

1. **Development fixtures** (`tests/fixtures/crud_flask`, `fullstack_express_react`, `spring_angular`, `erp_django`).
   I wrote these while building the engine, and I fixed the engine against them. Their results are a development
   measure, not an accuracy measure.
2. **Held-out applications** (`tests/fixtures/heldout/*`). I wrote four applications after the engine was in place.
   Their reference inventories (`tests/reference_inventory.py`, `HELD_OUT`) were written from the source before the
   tool was run on them.

The first run on the held-out set (the **baseline**) exposed real defects. I fixed those defects. The "after fixes"
numbers below are therefore **no longer held out**: the same four applications were used to tune the fixes. A fresh
accuracy measure needs new applications that nobody has tuned against. The regression tests in `tests/test_heldout.py`
guard these numbers from further slipping. They do not prove general accuracy.

## Held-out results: baseline versus after fixes

Recall / precision. A dash means nothing was expected or found for that measure.

| Application | Measure | Baseline (recall / precision) | After fixes |
|---|---|---|---|
| nest_vue_mongo | modules | 1.00 / 1.00 | 1.00 / 1.00 |
| nest_vue_mongo | endpoints | 1.00 / 1.00 | 1.00 / 1.00 |
| nest_vue_mongo | auth_required | 0.50 / 1.00 | 1.00 / 1.00 |
| nest_vue_mongo | entities | 1.00 / 1.00 | 1.00 / 1.00 |
| nest_vue_mongo | fields | 0.83 / 0.83 | 1.00 / 1.00 |
| nest_vue_mongo | business_rules | 1.00 / 1.00 | 1.00 / 1.00 |
| nest_vue_mongo | roles | 1.00 / 1.00 | 1.00 / 1.00 |
| nest_vue_mongo | frontend_routes | 1.00 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | modules | 1.00 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | endpoints | 1.00 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | auth_required | 0.33 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | auth_declared_none | 0.00 / 0.00 | 1.00 / 1.00 |
| aspnet_sqlserver | entities | 0.00 / 0.00 | 1.00 / 1.00 |
| aspnet_sqlserver | fields | 0.00 / 0.00 | 1.00 / 1.00 |
| aspnet_sqlserver | business_rules | 1.00 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | workflow_states | 1.00 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | secrets | 1.00 / 1.00 | 1.00 / 1.00 |
| aspnet_sqlserver | roles | 1.00 / 1.00 | 1.00 / 1.00 |
| go_react_unsupported | modules | 1.00 / 1.00 | 1.00 / 1.00 |
| go_react_unsupported | frontend_routes | 1.00 / 1.00 | 1.00 / 1.00 |
| go_react_unsupported | limitation reported | 1.00 | 1.00 |
| erp_flask_large | modules | 1.00 / 0.33 | 1.00 / 1.00 |
| erp_flask_large | endpoints | 1.00 / 1.00 | 1.00 / 1.00 |
| erp_flask_large | auth_required | 1.00 / 1.00 | 1.00 / 1.00 |
| erp_flask_large | entities | 1.00 / 1.00 | 1.00 / 1.00 |
| erp_flask_large | fields | 1.00 / 1.00 | 1.00 / 1.00 |
| erp_flask_large | business_rules | 1.00 / 1.00 | 1.00 / 1.00 |
| erp_flask_large | workflow_states | 1.00 / 1.00 | 1.00 / 1.00 |

Every held-out workbook passed post-write validation (`workbook_valid = True`).

## Defects the baseline found and that were fixed
- NestJS `@UseGuards` placed after the verb decorator was not seen. The handler finder also took `UseGuards(` for the method name.
- NestJS global prefix from `app.setGlobalPrefix('api')` was not applied, so served paths were wrong.
- Vue `v-model.number` was not read as the field name.
- ASP.NET `[Authorize]` placed after `[HttpPost]` was not seen. `[AllowAnonymous]` on one action leaked into the next action.
- EF Core entities were missed when the DbSet and the entity class were in different files.
- ASP.NET DTO fields were not attached to a module, because `Dtos/` is a generic folder and the class-name fallback used a generic word.
- A form's fields were attached to a module named after its folder (`wwwroot`) rather than the resource it submits to.
- SQLAlchemy models became one module per class (`customer`, `order`, ...) instead of one per package (`sales`).
- An ORM class and its SQL table were reported as two entities.
- Pydantic schema fields counted as frontend evidence, so projects with no frontend looked as if they had one.
- A Go backend (unsupported language) left its modules reported as Completed. They are now Partially Analysed.
- Database layer detection counted SQLAlchemy (an access library) as a database.

## Difficult cases (second round)

Eight harder cases in `tests/fixtures/difficult/`, with references in `tests/reference_difficult.py` written from the source before the run:

| Case | What it stresses |
|---|---|
| `docs_only` | A repository with no source code |
| `encoding_and_syntax` | UTF-8 byte-order mark, CRLF line endings, a Python file with a syntax error |
| `blueprint_factory` | Flask app factory; `url_prefix` given at `register_blueprint`, in another file |
| `monorepo_dist_noise` | Frontend and backend in one repo; `dist/` and `node_modules/` contain fake routes and calls that must not appear |
| `express_nested_routers` | Three levels of Express router mounting (`/api` -> `/v2` -> `/orders`) |
| `vue_lazy_routes` | Lazily loaded route components (`import('./views/X.vue')`) |
| `spring_multiline` | Annotations split across lines; a class-level prefix; a namespace segment in the path |
| `secrets_and_binaries` | `${VAR}` and `os.getenv` references (not secrets), a literal `api_key`, binary files |

Plus scenario tests in `tests/test_difficult.py`: an empty project, a file over the size limit (skipped with a reason),
a parser that raises (the run continues and names the file), cell sanitising, and the command-line exit code.

**Result after fixes:** every expected item found, nothing forbidden reported, every workbook valid.

**Caveat:** these cases were used to find and fix defects, so they are regression guards, not a held-out measure.

Defects these cases exposed (all fixed, all generic):
- A workbook with no explanations requested failed validation because the check was case-sensitive.
- A UTF-8 byte-order mark hid a whole Python file from analysis.
- Blueprint URL prefixes set at registration were ignored; `items` was also a generic token, so a real module was discarded.
- Nested Express routers resolved only one level of mounting.
- Lazily loaded Vue route components were named `vue`.
- A Spring auth window reached into the next handler, and the namespace segment was chosen as the module over the controller's resource.
- `${DB_PASSWORD}` was reported as a secret, because only the first character of the value was checked.
- One unusual file could stop the whole run. Each per-file analysis is now guarded and the failure is recorded as a limitation naming the file.
- Cell text containing control characters that Excel refuses would have failed the workbook write. Control characters are stripped and over-long text is truncated.

Performance on a synthetic repository of 150 modules (about 2,500 test cases): 27 seconds with explanations. Profiling found that openpyxl rehashed a style on every cell assignment (about 40% of the time) and that traceability scanned every test for every feature. Both are fixed.

## Development fixtures (after the same fixes)
Endpoints, auth, entities, fields, rules and states all match their references (see `tests/test_discovery.py`).
These fixtures informed the engine, so they say little about accuracy on new code.

## Test suite
`python -m pytest` runs 140 tests covering:
- discovery quality against reference inventories, read-only safety, secret masking, unanalysed languages;
- resume: completed unchanged modules are reused, partial modules and changed modules are reprocessed;
- architecture: evidence-based components, Mermaid and PNG validity, comparison categories, the image-only limitation, manual reading;
- test design: pairwise coverage, boundary formatting, mandatory columns, unique IDs, traceability references,
  source references that exist, no duplicates, design-versus-execution statement;
- workbook: exactly the 8 planned sheets, validation of every fixture, frozen headers and filters, embedded pictures, link
  targets, no CSV fallback, failure reported not replaced, and validator sensitivity (a broken copy is caught).

## Safety checks
- Read-only: a copy of a fixture is hashed before and after a run, including a run whose default output folder is inside the project. No source file changes; the output folder is never treated as evidence.
- Secrets: values never appear in `discovery_inventory.json` or in the workbook. Verified by a test that searches the serialised inventory for a known value.
- Test execution: none. The coverage section states designed = executed + not executed, with executed = 0.

## Not verified here (be aware)
- **Excel rendering.** The workbook is validated by reopening it with openpyxl and by checking the zip container. It was not opened in Microsoft Excel or LibreOffice, which are not installed in this environment.
- **Live Claude Code invocation.** The skill folder layout was checked against a skill already installed on this machine (`skills/<name>/SKILL.md` with `name` and `description` frontmatter). The `/autotest-architect` command itself was not run in a live session.
- **Performance on real large repositories.** Measured only on fixtures (1 to 2 seconds each) and a synthetic 150-module repository (27 seconds with explanations). A real monorepo with unusual structure has not been timed.
- **Lazy-loaded route components.** Component names inside `() => import('...')` route definitions are heuristic and were not measured.

## Known remaining limitations
- Go, Ruby, PHP and Rust servers are reported but not analysed.
- Module names are singular keys: `sales` displays as "Sale". The key is stable; the display is cosmetic.
- Module status is Partially Analysed when a project layer has no evidence for a module, even when that layer is correct for other modules (for example, a backend-only module in an app whose form lives in another module).
- Blueprints are matched to their `register_blueprint` call by variable name. Two blueprints with the same variable name in different packages would get the same prefix.
- Business purpose comes only from documentation that mentions the module. Most projects will show "Not evidenced" for it.

## Reproduce
```
python -m pytest
python tests/validate_heldout.py
python tests/make_examples.py      # regenerates examples/ and templates/ from real runs
```
