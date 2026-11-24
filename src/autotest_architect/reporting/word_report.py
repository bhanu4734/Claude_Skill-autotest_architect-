"""Word document: what the project does, module by module, in plain language.

Order:
  1. What the application does: purpose of each business area, who uses it, what it stores
  2. How it fits together: the architecture pictures and the request flows
  3. Each module: its purpose, its functions (one line per endpoint), its screens, its data, its rules and its access
  4. Coverage and what to check first
  5. Limitations: what the analysis could not see

Every statement comes from the analysed records. Test-case detail is in the workbook, not here.
The document is written with python-docx and reopened to check that every module appears.
"""
from __future__ import annotations

import re

from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Inches, Pt, RGBColor

from autotest_architect import __version__
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.logger import get_logger
from autotest_architect.reporting.html_report import _frameworks
from autotest_architect.reporting.plain_language import access_summary, area_purpose, clean_rules, endpoints_for_module, used_flows

log = get_logger("word")

PICTURES = (
    ("system_architecture.png", "The application: screens, server and database."),
    ("module_dependencies.png", "How the modules use each other."),
    ("data_flow.png", "Screens, endpoints and tables per module."),
    ("table_access.png", "Which business area reads or writes which table (number = request paths)."),
)
GREY = RGBColor(0x55, 0x55, 0x55)
MAX_FUNCTIONS = 15       # endpoints listed per module; the rest are named in the workbook
MAX_RULES = 6
MAX_LIMITATIONS = 15
TOP_CHECKS = 8


def write_word_report(kb: KnowledgeBase, output_path: Path) -> dict[str, Any]:
    doc = Document()
    _styles(doc)
    _cover(doc, kb)
    _what_it_does(doc, kb)
    images = _architecture(doc, kb)
    _modules(doc, kb)
    _coverage(doc, kb)
    _limitations(doc, kb)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    reopened = Document(output_path)  # a file that cannot be read back is not a deliverable
    headings = {p.text for p in reopened.paragraphs if p.style.name == "Heading 3"}
    missing = [m.name for m in kb.modules if f"{m.name} ({m.module_id})" not in headings]
    if missing:
        raise RuntimeError(f"Word document has no chapter for: {missing}")
    log.info("Word document written: %s (%d modules, %d pictures)", output_path, len(kb.modules), images)
    return {"path": str(output_path), "chapters": len(kb.modules), "images": images,
            "paragraphs": len(reopened.paragraphs)}


# ----------------------------------------------------------------------------- basics
def _styles(doc: Document) -> None:
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    for section in doc.sections:
        section.left_margin = section.right_margin = Inches(0.85)
        section.top_margin = section.bottom_margin = Inches(0.75)


def _note(doc: Document, text: str) -> None:
    run = doc.add_paragraph().add_run(text)
    run.italic = True
    run.font.color.rgb = GREY


def _label(doc: Document, label: str, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.add_run(label + " ").bold = True
    paragraph.add_run(text)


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


def _project_description(kb: KnowledgeBase) -> str:
    """The repository's own description of what it does: the first real paragraph of its README, if there is one."""
    root = Path(kb.project.get("root", ""))
    readmes = [d for d in kb.project.get("doc_files", []) if Path(d).name.lower().startswith("readme")]
    readmes.sort(key=lambda d: (d.count("/"), d))  # the root README describes the application; others describe parts
    for doc in readmes:
        text = (root / doc).read_text(encoding="utf-8", errors="replace") if (root / doc).exists() else ""
        for block in text.split("\n\n"):
            clean = " ".join(line.strip() for line in block.splitlines()
                             if line.strip() and not line.strip().startswith(("#", "!", "[", "|", "<", "-", "*", "`", ">")))
            clean = clean.replace("**", "").replace("__", "").strip()
            if len(clean.split()) >= 8 and not _is_instruction(clean):
                return clean
    return ""


INSTRUCTION_WORDS = re.compile(r"\b(psql|npm|npx|mvn|mvnw|gradle|yarn|pip|docker|kubectl|git clone|cd|install|run the|"
                               r"execute|following command|using the following)\b", re.I)


def _is_instruction(text: str) -> bool:
    """Setup steps (install, run this command) are not a description of what the application does."""
    return bool(INSTRUCTION_WORDS.search(text)) or text.rstrip().endswith(":") or "`" in text


def _screens(rec: dict) -> list[str]:
    """Only real routes count as screens; component names are not screens."""
    names = [f["name"].split(" screen ")[-1] for f in rec.get("features", []) if f.get("kind") == "Screen"]
    return _unique([n for n in names if n.startswith("/")])


def _rules(rec: dict) -> list[str]:
    return clean_rules(rec)


def _short_gaps(limitations: list[str]) -> list[str]:
    """Plain names for what is missing, instead of the long evidence messages."""
    labels = {"backend": "no backend code", "database": "no table of its own", "frontend": "no screens or forms"}
    out = []
    for text in limitations:
        for key, label in labels.items():
            if f"No {key} evidence" in text:
                out.append(label)
    return _unique(out)


def _first_sentence(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    return text.split(". ")[0].rstrip(".") + "."


def _purpose(kb: KnowledgeBase, module) -> str:
    """The module's own purpose. A sentence from the repository's documentation is used only when it names this module;
    otherwise the purpose is built from what the module's endpoints do, so a README about the whole app is never repeated."""
    return area_purpose(module, kb.module_records.get(module.key, {}), kb.flows, {x.key: x.name for x in kb.modules}, kb.evidence)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


# ----------------------------------------------------------------------------- 0. cover
def _cover(doc: Document, kb: KnowledgeBase) -> None:
    project = kb.project.get("name", "Repository")
    doc.add_heading(f"{project}: what it does and how it is built", level=0)
    doc.add_paragraph(f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by AutoTest Architect {__version__}.")
    run = doc.add_paragraph().add_run(
        "Scope: this repository only. Test cases are designs and nothing has been executed. Calls to services outside "
        "the repository are described by the request only. Test-case detail, every endpoint in a table, and every "
        "coverage gap are in the workbook.")
    run.bold = True
    _label(doc, "Read in this order:", "1. what the application does, 2. how it fits together, 3. each module, "
           "4. coverage, 5. limitations.")


# ----------------------------------------------------------------------------- 1. what it does
def _what_it_does(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("1. What the application does", level=1)
    frameworks = ", ".join(_frameworks(kb.project)) or "none detected"
    description = _project_description(kb)
    if description:
        doc.add_paragraph(description)
        _note(doc, "Taken from the repository's own README.")
    doc.add_paragraph(
        f"The repository holds an application built with {frameworks}. The code is organised into "
        f"{len(kb.modules)} business areas (modules). Each area is described below by what it lets users and systems "
        "do, the screens and endpoints that do it, the data it stores, and the rules it enforces.")

    roles = _unique(sorted({r for rec in kb.module_records.values() for r in rec.get("roles", [])}))
    mechanisms = _unique(sorted({m for rec in kb.module_records.values() for m in rec.get("auth_mechanisms", [])}))
    _label(doc, "Who uses it:", ", ".join(roles) if roles else "no roles were found in the code.")
    _label(doc, "How people sign in:", ", ".join(mechanisms) if mechanisms else "no sign-in mechanism was found in the code.")
    tables = sorted({c["name"] for c in kb.catalogue if c["type"] == "Table"}) or _unique(sorted(
        {(e.get("table") or e.get("name", "")).lower() for rec in kb.module_records.values() for e in rec.get("entities", [])}))
    _label(doc, "Data stored:", f"{len(tables)} database table(s): " + (", ".join(tables) if tables else "none found") + ".")

    doc.add_heading("The business areas at a glance", level=2)
    rows = []
    for m in kb.modules:
        rec = kb.module_records.get(m.key, {})
        flows = [f for f in kb.flows if f["module"] == m.key]
        endpoints = endpoints_for_module(rec, flows)
        rows.append([m.name, _purpose(kb, m), len(endpoints), m.status])
    _table(doc, ["Business area", "What it is for", "Endpoints", "Analysis status"], rows)


# ----------------------------------------------------------------------------- 2. how it fits together
def _architecture(doc: Document, kb: KnowledgeBase) -> int:
    doc.add_heading("2. How it fits together", level=1)
    complete = sum(1 for f in kb.flows if f["completeness"].startswith("Complete"))
    doc.add_paragraph(
        f"A request starts on a screen, calls an endpoint, is handled by a controller and a service, reads or writes a "
        f"repository, and ends in a database table. {len(kb.flows)} such request paths were traced; {complete} of them "
        "are complete from screen to table in the code. The others stop where the code could not show the next step.")
    images = 0
    for name, caption in PICTURES:
        path = kb.diagrams.get(name)
        if path and Path(path).exists():
            doc.add_picture(str(path), width=Inches(6.4))
            _note(doc, caption)
            images += 1
    if not images:
        _note(doc, "No picture could be drawn: the repository did not give enough evidence.")
    dependency = kb.diagrams.get("module_dependencies.png")
    if not (dependency and Path(dependency).exists()):
        _note(doc, "No business area uses another one in the code, so no dependency picture is drawn.")
    return images


# ----------------------------------------------------------------------------- 3. modules
def _modules(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("3. Each business area", level=1)
    if not kb.modules:
        _note(doc, "No business area was found, so there is nothing to describe here. See the limitations.")
        return
    for m in kb.modules:
        rec = kb.module_records.get(m.key, {})
        flows = [f for f in kb.flows if f["module"] == m.key]
        doc.add_heading(f"{m.name} ({m.module_id})", level=3)
        _label(doc, "Purpose:", _purpose(kb, m))

        endpoints = endpoints_for_module(rec, flows)
        if endpoints:
            doc.add_paragraph("Functions (what each endpoint does):")
            for item in endpoints[:MAX_FUNCTIONS]:
                doc.add_paragraph(f"{item['endpoint']}: {item['description']}", style="List Bullet")
            if len(endpoints) > MAX_FUNCTIONS:
                _note(doc, f"{len(endpoints) - MAX_FUNCTIONS} more endpoints are listed in the workbook.")
        else:
            _label(doc, "Functions:", "no API endpoints in this area.")

        screens = _screens(rec)
        _label(doc, "Screens:", ", ".join(screens) if screens else "none found.")
        tables = _unique(sorted({t for f in flows for t in f["tables"]}))
        _label(doc, "Data it uses:", ", ".join(tables) if tables else "no table access found.")
        used = used_flows(m, kb.flows, {x.key: x.name for x in kb.modules}, kb.evidence)
        if used:
            _label(doc, "Requests its screens send:", "; ".join(f"{f['title']} ({f['module_name']})" for f in used[:8])
                   + (f" and {len(used) - 8} more" if len(used) > 8 else "") + ".")
        _label(doc, "Who may use it:", access_summary(rec.get("apis", [])))

        rules = _rules(rec)
        if rules:
            doc.add_paragraph("Rules enforced:")
            for rule in rules[:MAX_RULES]:
                doc.add_paragraph(rule, style="List Bullet")
        gaps = _short_gaps(m.limitations)
        if gaps:
            _note(doc, "Gaps in the code: " + "; ".join(gaps) + ".")


# ----------------------------------------------------------------------------- 4. coverage
def _coverage(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("4. Coverage and what to check first", level=1)
    _note(doc, "Coverage describes the test design only. No test has been executed.")
    labels = {
        "api_coverage": "Endpoints with tests", "field_validation": "Form fields with validation tests",
        "business_rule_coverage": "Business rules with tests", "workflow_coverage": "Workflows with tests",
        "database_coverage": "Tables with constraint tests", "module_completed": "Business areas fully analysed",
    }
    metrics = kb.coverage.get("metrics", {})
    rows = []
    for key, label in labels.items():
        m = metrics.get(key, {})
        share = "not applicable" if m.get("percent") is None else f"{m.get('percent')}%"
        rows.append([label, f"{m.get('covered', 0)} of {m.get('total', 0)}", share])
    _table(doc, ["Measure", "Covered", "Share"], rows)
    questions = _unique([q for q in kb.open_questions if not q.startswith("Not claimed")])
    if questions:
        doc.add_paragraph("Check these first:")
        for question in questions[:TOP_CHECKS]:
            doc.add_paragraph(question, style="List Bullet")


# ----------------------------------------------------------------------------- 5. limitations
def _limitations(doc: Document, kb: KnowledgeBase) -> None:
    doc.add_heading("5. Limitations", level=1)
    if not kb.modules and not kb.test_cases:
        doc.add_paragraph("Nothing was analysed: no supported source produced a business area.")
    for limitation in kb.limitations[:MAX_LIMITATIONS]:
        doc.add_paragraph(limitation, style="List Bullet")
    if len(kb.limitations) > MAX_LIMITATIONS:
        _note(doc, f"{len(kb.limitations) - MAX_LIMITATIONS} more limitations are in the workbook's Discovery Log.")
