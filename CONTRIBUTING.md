# Contributing

## Setup
```
python -m pip install -e ".[dev]"
python -m pytest
```

## Ground rules
- Evidence first. A discovered item must point at a file and line. Never add a component, endpoint, rule or
  expectation that the source does not show. Use "Not evidenced" or a clarification instead.
- The target application is read-only. Nothing may write into it except the output folder.
- Never report secret values. Mask them at the point of discovery.
- Keep the workbook's 17 worksheets and their order. The validator enforces it.

## Adding support for a language or framework
1. Add detection to `discovery/repository_discovery.py` (manifest or import signal).
2. Add evidence extraction to the relevant engine (`frontend_discovery.py`, `backend_discovery.py`,
   `database_discovery.py`). Return `Evidence` records with a `chain` and file/line.
3. Add a fixture under `tests/fixtures/` and an entry in `tests/reference_inventory.py` **before** running the tool on it.
4. Add tests to `tests/test_discovery.py`.

## Validation
`python tests/validate_heldout.py` scores the tool against the reference inventories and prints every miss.
A change that lowers a recall or precision number must say why in the pull request.

## Commit and pull request conventions
Describe the evidence a change relies on and which fixture covers it.
