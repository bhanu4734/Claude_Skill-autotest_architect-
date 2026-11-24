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
from autotest_architect.architecture.diagram_generator import count_screens
from autotest_architect.reporting.plain_language import access_rule, clean_rules, area_purpose, endpoints_for_module, screens_of, table_use, used_flows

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


METRIC_LABELS = {
    "module_discovery": "Business areas analysed", "module_completed": "Business areas fully analysed",
    "feature_mapping": "Features with tests", "field_validation": "Form fields with validation tests",
    "api_coverage": "Endpoints with tests", "business_rule_coverage": "Business rules with tests",
    "workflow_coverage": "Workflows with tests", "database_coverage": "Tables with constraint tests",
}


def _frameworks(project: dict) -> list[str]:
    """Framework names without the databases (listed separately) and without a bare "Spring" next to Spring Boot."""
    databases = {d.lower() for d in project.get("databases", [])}
    names = _unique_names(f["name"] for f in project.get("frameworks", []))
    names = [n for n in names if n.lower() not in databases]
    if any(n.startswith("Spring ") for n in names):
        names = [n for n in names if n != "Spring"]
    return names


def _report_flows(flows: list[dict]) -> list[dict]:
    out = []
    for f in flows:
        item = dict(f)
        item["access_rule"] = access_rule(f.get("auth", "Not evidenced"), f.get("roles"))
        item["table_use"] = table_use(f)
        item["page_names"] = sorted({p.split("/")[-1].rsplit(".", 1)[0] for p in f.get("pages", [])})
        out.append(item)
    return out


def _report_gaps(gaps: list[dict]) -> list[dict]:
    """Gaps as rows a reader can act on: identical rows are shown once, with how many times they occur."""
    rows: dict[tuple, dict] = {}
    for g in gaps:
        key = (g.get("type"), g.get("name"), g.get("module"), g.get("status"), g.get("action") or g.get("reason"))
        if key in rows:
            rows[key]["count"] += 1
        else:
            rows[key] = dict(g, count=1)
    return list(rows.values())[:600]


def _access_matrix(kb: KnowledgeBase) -> dict[str, Any]:
    """Which area reads or writes which table, for the system map: the same figures as table_access.png."""
    from autotest_architect.architecture.diagram_generator import _merged_access
    tables = sorted({tb for f in kb.flows for tb in f["tables"]})
    rows = []
    for m in kb.modules:
        cells = {}
        for tb in tables:
            flows = [f for f in kb.flows if f["module"] == m.key and tb in f["tables"]]
            if flows:
                cells[tb] = {"kind": _merged_access(flows, tb), "paths": len(flows)}
        if cells:
            rows.append({"key": m.key, "name": m.name, "cells": cells})
    return {"tables": tables, "rows": rows}


def build_report_data(kb: KnowledgeBase, workbook_name: str) -> dict[str, Any]:
    project = kb.project
    graph = build_graph(kb.flows)
    explanations: dict[str, list] = {}
    for record in kb.explanations:
        explanations.setdefault(record["module_id"], []).append(record)
    modules = []
    names = {x.key: x.name for x in kb.modules}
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
            "purpose": area_purpose(module, rec, kb.flows, names, kb.evidence),
            "screen_names": screens_of(rec),
            "uses": [f["id"] for f in used_flows(module, kb.flows, names, kb.evidence)],
            "table_names": sorted({tb for f in kb.flows if f["module"] == module.key for tb in f["tables"]}),
            "rules": clean_rules(rec),
        })
    test_sheet_counts: dict[str, int] = {}
    for test in kb.test_cases:
        test_sheet_counts[test["test_category"]] = test_sheet_counts.get(test["test_category"], 0) + 1
    return {
        "project": {
            "name": project.get("name", ""), "root": project.get("root", ""),
            "languages": project.get("languages", []),
            "frameworks": _frameworks(project),
            "databases": project.get("databases", []), "entry_points": project.get("entry_points", []),
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "tool_version": __version__,
        },
        "summary": {
            "modules": len(kb.modules), "flows": len(kb.flows),
            "complete_flows": sum(1 for f in kb.flows if f["completeness"].startswith("Complete")),
            "endpoints": len(kb.flows),
            "pages": count_screens(kb),
            "classes": sum(1 for c in kb.catalogue if c["type"] in ("Controller", "Service", "Repository", "Entity", "DTO", "Configuration", "Security", "Database context", "Class")),
            "tables": sum(1 for c in kb.catalogue if c["type"] == "Table"),
            "tests": len(kb.test_cases), "gaps": len(kb.coverage.get("gaps", [])),
            "open_questions": len(kb.open_questions), "secrets": len(kb.secret_findings),
        },
        "modules": modules,
        "flows": _report_flows(kb.flows),
        "graph": graph,
        "catalogue": kb.catalogue,
        "tests": {"by_category": test_sheet_counts, "metrics": kb.coverage.get("metrics", {}),
                  "metric_rows": [{"label": METRIC_LABELS.get(k, k.replace("_", " ").capitalize()), **v}
                                  for k, v in kb.coverage.get("metrics", {}).items()],
                  "quality": kb.coverage.get("quality", {}),
                  "design_vs_execution": kb.coverage.get("design_vs_execution", {}),
                  "discovery_completeness": kb.coverage.get("discovery_completeness", "")},
        "gaps": _report_gaps(kb.coverage.get("gaps", [])),
        "test_cases": [{k: t.get(k, "") for k in (
            "test_case_id", "module", "feature_name", "test_scenario", "preconditions", "test_data", "detailed_steps",
            "expected_result", "test_category", "priority", "severity", "source_reference", "related_api",
            "business_rule")} for t in kb.test_cases],
        "access_matrix": _access_matrix(kb),
        "system": {"screens": count_screens(kb), "endpoints": len(kb.flows),
                   "fields": sum(len(r.get("fields", [])) for r in kb.module_records.values()),
                   "calls": sum(1 for e in kb.evidence if e.kind == "api_call"),
                   "auth_mechanisms": kb.project.get("auth_mechanisms", []),
                   "frontend": [f["name"] for f in kb.project.get("frameworks", []) if f.get("layer") == "Frontend"],
                   "backend": [n for n in _frameworks(kb.project) if any(
                       f["name"] == n and f.get("layer") == "Backend" for f in kb.project.get("frameworks", []))],
                   "outside": sorted({e.data.get("name", "") for e in kb.evidence
                                      if e.kind == "external" and e.data.get("unverified")})},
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
  index.html                     The interactive report: overview, architecture, flows, business areas, tests.
  {workbook}                     The QA workbook: 8 worksheets with the flows, components, test cases and gaps.
  {document}                    The Word document: what the application does, then each business area.
  README.txt                     This file.
  technical/                     Files the tool uses to resume and to audit a run. You do not need them.

HOW TO READ THE REPORT
  Overview       Key numbers and every business area at a glance.
  Architecture   Pick a business area: each request path in columns, page -> endpoint -> controller -> service
                 -> repository -> table. Click any box for its file and line.
  Flows          One exact flow per endpoint, step by step, with who may call it and the tables it reads or writes.
  Modules        Each business area: what it does, its endpoints in plain language, and its detailed explanation.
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
