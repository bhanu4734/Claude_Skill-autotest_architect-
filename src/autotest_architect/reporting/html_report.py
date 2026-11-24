"""Interactive report: one self-contained index.html that opens in any browser, with no server and no internet.

The page reads a JSON bundle embedded in it. The bundle holds the architecture graph (laid out here, so the
page only draws it), every exact flow, the component catalogue, module explanations, test design and coverage,
limitations and open questions.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from autotest_architect import __version__
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.logger import get_logger
from autotest_architect.reporting.plain_language import endpoints_for_module, module_purpose

log = get_logger("report")

TEMPLATE = Path(__file__).with_name("report_template.html")
PLACEHOLDER = "__REPORT_DATA__"
LAYER_ORDER = ["Page", "Endpoint", "Controller", "Service", "Repository", "Table", "External"]
COLUMN_GAP = 250
ROW_HEIGHT = 46
GRAPH_LAYERS = frozenset(LAYER_ORDER)


def build_graph(flows: list[dict]) -> dict[str, Any]:
    """Nodes and edges from the flows. API-call steps are shown in the flow timeline, not as graph nodes."""
    nodes: dict[str, dict] = {}
    edges: dict[tuple[str, str], dict] = {}
    for flow in flows:
        previous = None
        for step in flow["steps"]:
            if step["layer"] not in GRAPH_LAYERS:
                continue
            key = f"{step['layer']}|{step['label']}"
            node = nodes.setdefault(key, {"id": key, "layer": step["layer"], "label": step["label"],
                                          "file": step["file"], "line": step["line"], "detail": step["detail"],
                                          "module": flow["module"], "flows": []})
            if flow["id"] not in node["flows"]:
                node["flows"].append(flow["id"])
            if previous and previous != key:
                edge = edges.setdefault((previous, key), {"from": previous, "to": key, "flows": []})
                if flow["id"] not in edge["flows"]:
                    edge["flows"].append(flow["id"])
            previous = key
    _layout(nodes)
    return {"nodes": sorted(nodes.values(), key=lambda n: (LAYER_ORDER.index(n["layer"]), n["x"], n["y"])),
            "edges": list(edges.values()), "layers": LAYER_ORDER}


def _layout(nodes: dict[str, dict]) -> None:
    """Columns by layer; inside a column nodes are grouped by module so related items sit side by side."""
    for layer_index, layer in enumerate(LAYER_ORDER):
        members = sorted((n for n in nodes.values() if n["layer"] == layer),
                         key=lambda n: (n["module"], n["label"]))
        for row, node in enumerate(members):
            node["x"] = 40 + layer_index * COLUMN_GAP
            node["y"] = 60 + row * ROW_HEIGHT


def _clean_rule(text: str) -> str:
    """Rule text as a sentence: stray colons and spaces removed."""
    return (text or "").strip().rstrip(":. ").strip()


def _unique_names(items) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def build_report_data(kb: KnowledgeBase, workbook_name: str) -> dict[str, Any]:
    project = kb.project
    graph = build_graph(kb.flows)
    explanations: dict[str, list] = {}
    for record in kb.explanations:
        explanations.setdefault(record["module_id"], []).append(record)
    modules = []
    for module in kb.modules:
        flow_count = sum(1 for f in kb.flows if f["module"] == module.key)
        rec = kb.module_records.get(module.key, {})
        modules.append({
            "id": module.module_id, "key": module.key, "name": module.name, "code": module.code,
            "status": module.status, "layers": module.layers, "submodules": module.submodules,
            "limitations": module.limitations, "flows": flow_count,
            "screens": sum(1 for f in rec.get("features", []) if f.get("kind") == "Screen"),
            "forms": len({f.get("form_name") for f in rec.get("fields", [])}),
            "endpoints": len(rec.get("apis", [])), "tables": len(rec.get("entities", [])),
            "tests": sum(1 for t in kb.test_cases if t.get("module_id") == module.module_id),
            "explanations": explanations.get(module.module_id, []),
            "endpoints_plain": endpoints_for_module(rec, [f for f in kb.flows if f["module"] == module.key]),
            "purpose": module_purpose(module.name, rec.get("apis", [])),
            "screen_names": _unique_names(f["name"].split(" screen ")[-1] for f in rec.get("features", [])
                                          if f.get("kind") == "Screen" and f["name"].split(" screen ")[-1].startswith("/")),
            "table_names": sorted({tb for f in kb.flows if f["module"] == module.key for tb in f["tables"]}),
            "rules": _unique_names(_clean_rule(r.get("text", "")) for r in rec.get("rules", [])),
        })
    test_sheet_counts: dict[str, int] = {}
    for test in kb.test_cases:
        test_sheet_counts[test["test_category"]] = test_sheet_counts.get(test["test_category"], 0) + 1
    return {
        "project": {
            "name": project.get("name", ""), "root": project.get("root", ""),
            "languages": project.get("languages", []),
            "frameworks": [f["name"] for f in project.get("frameworks", [])],
            "databases": project.get("databases", []), "entry_points": project.get("entry_points", []),
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "tool_version": __version__,
        },
        "summary": {
            "modules": len(kb.modules), "flows": len(kb.flows),
            "complete_flows": sum(1 for f in kb.flows if f["completeness"].startswith("Complete")),
            "endpoints": len(kb.flows),
            "pages": sum(1 for c in kb.catalogue if c["type"] == "Page"),
            "classes": sum(1 for c in kb.catalogue if c["type"] not in ("Endpoint", "Page", "Table", "External service")),
            "tables": sum(1 for c in kb.catalogue if c["type"] == "Table"),
            "tests": len(kb.test_cases), "gaps": len(kb.coverage.get("gaps", [])),
            "open_questions": len(kb.open_questions), "secrets": len(kb.secret_findings),
        },
        "modules": modules,
        "flows": kb.flows,
        "graph": graph,
        "catalogue": kb.catalogue,
        "tests": {"by_category": test_sheet_counts, "metrics": kb.coverage.get("metrics", {}),
                  "quality": kb.coverage.get("quality", {}),
                  "design_vs_execution": kb.coverage.get("design_vs_execution", {}),
                  "discovery_completeness": kb.coverage.get("discovery_completeness", "")},
        "gaps": kb.coverage.get("gaps", [])[:600],
        "limitations": kb.limitations,
        "open_questions": kb.open_questions,
        "secrets": kb.secret_findings,
        "explanations_requested": kb.explanations_requested,
        "workbook": workbook_name,
    }


def write_report(kb: KnowledgeBase, output_path: Path, workbook_name: str) -> None:
    data = build_report_data(kb, workbook_name)
    payload = json.dumps(data, ensure_ascii=False, default=str).replace("</", "<\\/")
    template = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise RuntimeError(f"Report template {TEMPLATE} has no {PLACEHOLDER} marker; the report cannot be written.")
    html = template.replace(PLACEHOLDER, payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    log.info("Interactive report written: %s", output_path)


README_TEXT = """AutoTest Architect - report folder
=================================

Open  index.html  in a web browser (double-click it). It works offline and needs no installation.

FILES IN THIS FOLDER
  index.html                     The interactive report: architecture, flows, components, modules, tests.
  {workbook}                     The QA workbook: 8 worksheets with the flows, components, test cases and gaps.
  {document}                    The Word document: the architecture, then one chapter per module.
  README.txt                     This file.
  technical/                     Files the tool uses to resume and to audit a run. You do not need them.

HOW TO READ THE REPORT
  Architecture   The layered graph: pages -> endpoints -> controllers -> services -> repositories -> tables.
                 Click any box for its file and line. Pick a flow to highlight the path it takes.
  Flows          One exact flow per endpoint, step by step, with the file and line of every step.
  Components     Every class, page, endpoint, table and external service, with a summary built from the code.
  Modules        The module list. Explanations appear when they were requested for the run.
  Tests          Design coverage and the gaps to close. No test has been executed.
  Limitations    What the analysis could not see, open questions for the owning team, and masked secrets.

Coverage figures describe test design only. Nothing was executed.

Generated by AutoTest Architect {version} on {generated}.
Re-run the analysis with:  python -m autotest_architect --project "<project folder>"
"""


def write_readme(output_path: Path, workbook_name: str, document_name: str) -> None:
    text = README_TEXT.format(workbook=workbook_name, document=document_name, version=__version__,
                              generated=datetime.now().strftime("%Y-%m-%d %H:%M"))
    output_path.write_text(text, encoding="utf-8")
