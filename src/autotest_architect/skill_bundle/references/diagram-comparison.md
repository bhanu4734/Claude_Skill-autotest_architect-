# Diagram comparison

Sources: `src/autotest_architect/architecture/diagram_parser.py`, `diagram_comparator.py`

## Reading the supplied diagram
- **Mermaid** (`.mmd`, `.mermaid`, or a mermaid block in `.md`): nodes and edges with labels.
- **PlantUML** (`.puml`, `.plantuml`): bracketed components and arrows with labels.
- **Graphviz DOT** (`.dot`, `.gv`): edges with labels.
- **SVG**: text labels only. Connectors are not interpreted.
- **PNG, JPG, PDF**: not readable by the Python package. Claude reads the image and records a manual reading
  (`architecture/existing_diagram_manual.json`). The reading is labelled "Manual reading of supplied image".
  The image itself is embedded in the workbook.

## Matching names
Names are compared by their words after normalising case and common synonyms (postgres = postgresql, db = database,
ui = frontend, api = backend). Two names match when they share at least half their words, or one contains the other.

## Findings
| Category | Meaning |
|---|---|
| Missing component | Repository has it, the diagram does not show it |
| Unverified component | Diagram shows it, the repository does not confirm it. It may be an external service or a separate repository. It is **not** called incorrect. |
| Potentially outdated | The label says legacy, deprecated, or old. Confirm with the owner. |
| Consistent relationship | Both ends match and the repository has the relationship |
| Inconsistent relationship | Both ends match but the repository has no such relationship |
| Unverified relationship | One end is not confirmed by the repository |
| Missing API relationship | Repository shows a client-to-API call that the diagram omits |
| Missing database relationship | Repository shows a persistence link that the diagram omits |
| Missing integration | Repository shows an external call that the diagram omits |
| Limitation | The supplied file could not be interpreted, so no comparison was made |

Confidence on each finding is shown: Confirmed, Inferred, Unverified, or Missing information.
