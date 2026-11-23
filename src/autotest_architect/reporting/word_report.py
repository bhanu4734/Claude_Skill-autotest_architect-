"""Word document: architecture, then one chapter per module, then coverage and limitations.

Every statement comes from the analysed records. Where a part of the design was not found, the document says so
instead of leaving the section empty. The document is written with python-docx and reopened to check it.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Inches, Pt, RGBColor

from autotest_architect import __version__
from autotest_architect.documentation.module_documentation import SECTIONS
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.logger import get_logger

log = get_logger("word")

MAX_LIST = 40          # longest list shown in one bullet list; the rest is counted
MAX_FLOWS = 120
DIAGRAMS = (("system_architecture.png", "System architecture: how the parts of the repository connect."),
            ("module_dependencies.png", "Module dependencies: which modules use which."),
            ("data_flow.png", "Screens, endpoints and tables for each module."))
GREY = RGBColor(0x55, 0x55, 0x55)


def write_word_report(kb: KnowledgeBase, output_path: Path) -> dict[str, Any]:
    """Write the document and reopen it. Returns what it contains; raises if it cannot be written or read back."""
    doc = Document()
    _base_styles(doc)
    _title(doc, kb)
    _how_to_read(doc)
    images = _architecture(doc, kb)
    _modules_at_a_glance(doc, kb)
    for module in kb.modules:
        _module_chapter(doc, kb, module)
    _coverage_and_gaps(doc, kb)
    _limitations(doc, kb)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    reopened = Document(output_path)  # a file that cannot be read back is not a deliverable
    headings = [p.text for p in reopened.paragraphs if p.style.name == "Heading 2"]
    expected = [m.name for m in kb.modules]
    missing = [name for name in expected if not any(name in h for h in headings)]
    if missing:
        raise RuntimeError(f"Word document is missing chapters for: {missing}")
    log.info("Word document written: %s (%d modules, %d images)", output_path, len(kb.modules), images)
    return {"path": str(output_path), "chapters": len(kb.modules), "images": images, "paragraphs": len(reopened.paragraphs)}


# ----------------------------------------------------------------------------- basics
def _base_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    for section in doc.sections:
        section.left_margin = section.right_margin = Inches(0.9)
        section.top_margin = section.bottom_margin = Inches(0.8)


def _note(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    run = paragraph.add_run(text)
    run.italic = True
    run.font.color.rgb = GREY


def _bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def _table(doc: Document, headers: list[str], rows: list[list[Any]]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    for index, text in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = text
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = "" if value is None else str(value)
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9)
    doc.add_paragraph()


def _list_with_count(doc: Document, label: str, items: list[str]) -> None:
    if not items:
        doc.add_paragraph(f"{label}: none found in the repository.", style="List Bullet")
        return
    shown = items[:MAX_LIST]
    more = f" and {len(items) - MAX_LIST} more" if len(items) > MAX_LIST else ""
    doc.add_paragraph(f"{label} ({len(items)}): " + "; ".join(shown) + more, style="List Bullet")


# ----------------------------------------------------------------------------- front matter
def _title(doc: Document, kb: KnowledgeBase) -> None:
    project = kb.project.get("name", "Repository")
    doc.add_heading(f"{project}: architecture, modules and test design", level=0)
    doc.add_paragraph(f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by AutoTest Architect {__version__}.")
    box = doc.add_paragraph()
    run = box.add_run("Scope. This document describes only the repository it was generated from. Test cases are "
                      "designs: nothing has been executed. A call from this repository to a service outside it is "
                      "described by the request it sends; the response belongs to that service and is not tested here.")
    run.bold = True


def _how_to_read(doc: Document) -> None:
    doc.add_heading("How to use this document", level=1)
    _bullets(doc, [
        "Read the architecture first. It shows how the screens, endpoints, services and tables connect.",
        "Each module has its own chapter. 'What it contains' lists its parts as found in the code.",
        "'How it is useful' says what to test first in that module and why.",
        "'Test cases' lists the designed tests for the module. The same tests are in the workbook's Test Cases sheet.",
        "'Explanation' gives the detailed module explanation when it was requested for this run.",
        "'Open questions' lists what the owning team must confirm. Read them before relying on a chapter.",
    ])


# ----------------------------------------------------------------------------- architecture
def _architecture(doc: Document, kb: KnowledgeBase) -> int:
    doc.add_heading("1. Architecture", level=1)
    images = 0
    for name, caption in DIAGRAMS:
        path = kb.diagrams.get(name)
        if path and Path(path).exists():
            doc.add_picture(str(path), width=Inches(6.2))
            _note(doc, caption)
            images += 1
        else:
            _note(doc, f"{caption} Not generated: the repository did not give enough evidence for this picture.")
    if kb.flows:
        doc.add_heading("Use-case flows", level=2)
        doc.add_paragraph("Each endpoint is traced from the page that calls it to the table it writes. A flow marked "
                          "'Complete' has every link found in the code.")
        rows = [[f["id"], f["title"], ", ".join(f["pages"]) or "no calling page found",
                 ", ".join(f["tables"]) or "none", f["completeness"]] for f in kb.flows[:MAX_FLOWS]]
        _table(doc, ["Flow", "Endpoint", "Page(s)", "Table(s)", "Completeness"], rows)
        if len(kb.flows) > MAX_FLOWS:
            _note(doc, f"{len(kb.flows) - MAX_FLOWS} more flows are in the workbook's Flows & Architecture sheet.")
    else:
        _note(doc, "No endpoint flows were found: this repository has no backend endpoints that the analysis could trace.")
    return images


def _modules_at_a_glance(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("2. Modules at a glance", level=1)
    rows = []
    for m in kb.modules:
        rec = kb.module_records.get(m.key, {})
        rows.append([m.module_id, m.name, m.status,
                     sum(1 for f in rec.get("features", []) if f.get("kind") == "Screen"),
                     len(rec.get("fields", [])), len(rec.get("apis", [])), len(rec.get("entities", [])),
                     sum(1 for t in kb.test_cases if t.get("module_id") == m.module_id)])
    if rows:
        _table(doc, ["ID", "Module", "Status", "Screens", "Fields", "Endpoints", "Tables", "Test cases"], rows)
    else:
        _note(doc, "No modules were found, so there are no chapters. Read the limitations at the end of this document.")


# ----------------------------------------------------------------------------- module chapters
def _module_chapter(doc: Document, kb: KnowledgeBase, module) -> None:
    rec = kb.module_records.get(module.key, {})
    doc.add_heading(f"{module.name} ({module.module_id})", level=2)
    doc.add_paragraph(f"Status: {module.status}. Layers found: {', '.join(module.layers) or 'none'}.")

    doc.add_heading("What it contains", level=3)
    screens = [f["name"] for f in rec.get("features", []) if f.get("kind") == "Screen"]
    forms = {}
    for f in rec.get("fields", []):
        forms.setdefault(f.get("form_name") or "unnamed form", []).append(f)
    endpoints = [f"{a['method']} {a['path']}" for a in rec.get("apis", [])]
    tables = [e.get("table") or e.get("name") for e in rec.get("entities", [])]
    rules = [r.get("text", "") for r in rec.get("rules", [])]
    workflows = [w.get("name", "") for w in rec.get("workflows", [])]
    outside = [f"{c['method']} {c['path']}" for c in rec.get("client_calls", [])]
    _list_with_count(doc, "Screens and pages", screens)
    _list_with_count(doc, "Forms", [f"{name} ({len(fields)} fields)" for name, fields in forms.items()])
    _list_with_count(doc, "Endpoints", endpoints)
    _list_with_count(doc, "Database tables", tables)
    _list_with_count(doc, "Business rules", rules)
    _list_with_count(doc, "Workflows", workflows)
    _list_with_count(doc, "Calls to services outside this repository", outside)
    doc.add_paragraph(f"Source files: {len(module.source_files)}." +
                      (f" Examples: {', '.join(module.source_files[:6])}." if module.source_files else ""),
                      style="List Bullet")

    doc.add_heading("How it is useful", level=3)
    _bullets(doc, _usefulness(rec, outside))

    doc.add_heading("Test cases", level=3)
    tests = [t for t in kb.test_cases if t.get("module_id") == module.module_id]
    if tests:
        _table(doc, ["ID", "Scenario", "Category", "Priority", "Expected result"],
               [[t["test_case_id"], t["test_scenario"], t["test_category"], t["priority"], t["expected_result"]]
                for t in tests])
    else:
        _note(doc, "No test cases were designed for this module, because it has no screens, forms, endpoints, tables or rules.")

    doc.add_heading("Explanation", level=3)
    if kb.explanations_requested:
        _explanation(doc, kb, module.module_id)
    else:
        _note(doc, "Detailed explanations were not requested for this run. Run the analysis again with explanations set to yes.")

    open_items = list(rec.get("open_questions", [])) + list(module.limitations)
    if open_items:
        doc.add_heading("Open questions and limitations", level=3)
        _bullets(doc, open_items[:MAX_LIST])


def _usefulness(rec: dict, outside: list[str]) -> list[str]:
    """Plain statements about what each part of the module is good for. Only parts that exist are mentioned."""
    lines: list[str] = []
    screens = [f for f in rec.get("features", []) if f.get("kind") == "Screen"]
    if screens:
        lines.append(f"{len(screens)} screen(s): test them first, because they are what users see. Check that each one "
                     "opens and shows its content.")
    if rec.get("fields"):
        lines.append(f"{len(rec['fields'])} form field(s): each has validation rules that tests can check with valid, "
                     "invalid and boundary values.")
    if rec.get("apis"):
        lines.append(f"{len(rec['apis'])} endpoint(s): the server operations the screens rely on. Test each with a valid "
                     "request, an invalid one and an unauthenticated one where authentication applies.")
    if rec.get("entities"):
        lines.append(f"{len(rec['entities'])} table(s): the stored data. Check the primary keys, unique and required columns "
                     "and the relationships between tables.")
    if rec.get("rules"):
        lines.append(f"{len(rec['rules'])} business rule(s): each rule is a behaviour the tests must confirm.")
    if rec.get("workflows"):
        lines.append(f"{len(rec['workflows'])} workflow(s): test every allowed state change and the refused ones.")
    if outside:
        lines.append(f"{len(outside)} call(s) to a service outside this repository: the tests check the request the app "
                     "sends. The reply from that service is outside this analysis.")
    if not lines:
        lines.append("The code of this module gave no screens, forms, endpoints, tables or rules to test. It is listed "
                     "so that its place in the application is known.")
    return lines


def _explanation(doc: Document, kb: KnowledgeBase, module_id: str) -> None:
    records = [r for r in kb.explanations if r.get("module_id") == module_id]
    if not records:
        _note(doc, "No explanation was produced for this module.")
        return
    for record in records:
        if record.get("type") == "Submodule":
            doc.add_heading(record["name"], level=4)
        for section in SECTIONS:
            text = record.get(section, "")
            if not text:
                continue
            doc.add_paragraph().add_run(section).bold = True
            doc.add_paragraph(text)
        gaps = record.get("evidence_gaps", [])
        if gaps:
            _note(doc, "Not evidenced in the code: " + ", ".join(gaps) + ".")


# ----------------------------------------------------------------------------- closing sections
def _coverage_and_gaps(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("3. Design coverage and gaps", level=1)
    _note(doc, "Coverage describes the test design only. No test has been executed.")
    metrics = kb.coverage.get("metrics", {})
    rows = []
    for key, m in metrics.items():
        share = "not applicable" if m.get("percent") is None else f"{m.get('percent')}%"
        rows.append([key.replace("_", " "), f"{m.get('covered', 0)} of {m.get('total', 0)}", share])
    if rows:
        _table(doc, ["Measure", "Covered", "Share"], rows)
    gaps = kb.coverage.get("gaps", [])
    if gaps:
        doc.add_heading("Gaps to close", level=2)
        _table(doc, ["Item", "Module", "Why", "What to do"],
               [[g["name"], g["module"], g["reason"], g["action"]] for g in gaps[:MAX_FLOWS]])
    if kb.open_questions:
        doc.add_heading("Open questions for the owning team", level=2)
        _bullets(doc, kb.open_questions[:MAX_FLOWS])


def _limitations(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("4. Limitations and scope", level=1)
    if not kb.modules and not kb.test_cases:
        doc.add_paragraph("Nothing was analysed: no supported source produced a module, so this document has no chapters.")
    outside = sorted({e.data.get("name", "") for e in kb.evidence if e.kind == "external" and e.data.get("unverified")})
    if outside:
        doc.add_paragraph("Calls to services outside this repository: " + ", ".join(outside) +
                          ". Only the requests are described.", style="List Bullet")
    if kb.limitations:
        _bullets(doc, kb.limitations[:MAX_FLOWS])
    else:
        doc.add_paragraph("No limitations were recorded.")
    _note(doc, "Discovery completeness is not claimed. The analysis covers what the repository shows; it cannot see "
               "runtime configuration, data or behaviour that is not in the code.")
