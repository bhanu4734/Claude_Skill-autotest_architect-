"""Module explanation engine: 18 evidence-based sections per module and per submodule.

Every section is assembled from discovered evidence. Where the repository offers nothing, the section
says "Not evidenced in repository" and is listed under evidence gaps. Business purpose is only taken
from documentation text that mentions the module, quoted with its file reference.
"""
from __future__ import annotations

import re
from pathlib import Path

from autotest_architect.architecture.architecture_engine import module_relations
from autotest_architect.discovery.common import read_text
from autotest_architect.discovery.module_mapper import display_name
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.models.module import Module

SECTIONS = [
    "Module overview", "Business purpose", "Main functionalities", "Screens and navigation",
    "Forms and input fields", "Field validations", "User actions and operations", "Frontend components",
    "Backend controllers and services", "Related APIs", "Database entities and relationships", "Business rules",
    "Dependencies on other modules", "Operational workflows", "Permissions and access control", "Error handling",
    "Important testing considerations", "Source references",
]
NOT_EVIDENCED = "Not evidenced in repository"
ERROR_PATTERN = re.compile(r"\b(40[0-9]|50[0-9])\b|HTTPException|NotFound|Unauthorized|Forbidden|BadRequest|"
                           r"HttpStatus\.\w+|status\(\s*\d{3}", re.I)


def _bullet(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def _purpose(root: Path, kb: KnowledgeBase, key: str, name: str) -> tuple[str, bool]:
    hits: list[str] = []
    pattern = re.compile(rf"\b{re.escape(key)}s?\b|\b{re.escape(name)}\b", re.I)
    other_names = [m.name.lower() for m in kb.modules if m.key != key and m.name.lower() != name.lower()]
    for doc in kb.project.get("doc_files", [])[:40]:
        text = read_text(root / doc, 300_000) or ""
        for line in text.splitlines():
            clean = line.strip()
            # a line that names several other modules describes the whole application, not this module
            crowded = sum(1 for other in other_names if re.search(rf"\b{re.escape(other)}s?\b", clean, re.I)) >= 2
            if clean and len(clean) < 400 and pattern.search(clean) and not crowded:
                hits.append(f'"{clean}" ({doc})')
                if len(hits) >= 3:
                    return "\n".join(f"- {h}" for h in hits), True
    if hits:
        return "\n".join(f"- {h}" for h in hits), True
    return NOT_EVIDENCED + " (no documentation mentions this module; purpose not stated)", False


def _explain(root: Path, kb: KnowledgeBase, module: Module, rec: dict, sub: str | None) -> dict:
    def keep(item: dict) -> bool:
        return sub is None or item.get("submodule") == sub

    features = [f for f in rec.get("features", []) if keep(f)]
    fields = [f for f in rec.get("fields", []) if keep(f)]
    apis = [a for a in rec.get("apis", []) if keep(a)]
    entities = [e for e in rec.get("entities", []) if keep(e)]
    rules = [r for r in rec.get("rules", []) if keep(r)]
    workflows = rec.get("workflows", []) if sub is None else []
    module_evidence = [e for e in kb.evidence if e.module_key == module.key and
                       (sub is None or _display_key(e.submodule_key) == sub)]

    routes = [e for e in module_evidence if e.kind == "route"]
    navs = [e for e in module_evidence if e.kind == "nav"]
    actions = [e for e in module_evidence if e.kind == "action"]

    s: dict[str, tuple[str, bool]] = {}
    layers = ", ".join(module.layers) or "none"
    overview = (f"{module.name} ({module.module_id}): {len(features)} features, {len(apis)} API endpoints, "
                f"{len(entities)} database entities, {len(rules)} business rules; layers found: {layers}. "
                f"Processing status: {module.status}.")
    s["Module overview"] = (overview, True)
    s["Business purpose"] = _purpose(root, kb, module.key, module.name)
    s["Main functionalities"] = (_bullet([f["name"] for f in features[:40]]) or NOT_EVIDENCED, bool(features))
    nav_lines = [f"{r.data['path']} ({r.file}:{r.line})" for r in routes]
    nav_lines += [f"Navigation link '{n.data['label']}' -> {n.data['path']}" for n in navs]
    s["Screens and navigation"] = (_bullet(nav_lines[:40]) or NOT_EVIDENCED, bool(nav_lines))
    form_lines = []
    for f in fields:
        form_lines.append(f"{f['form_name']} / {f['name']} ({f['source']}, type {f['html_type']}, required: {f['required']})")
    s["Forms and input fields"] = (_bullet(form_lines[:60]) or NOT_EVIDENCED, bool(form_lines))
    constraint_lines = []
    for f in fields:
        parts = []
        if f.get("max_length") is not None:
            parts.append(f"max length {f['max_length']}")
        if f.get("min_length") is not None:
            parts.append(f"min length {f['min_length']}")
        if f.get("min_value") is not None:
            parts.append(f"min {f['min_value']:g}")
        if f.get("max_value") is not None:
            parts.append(f"max {f['max_value']:g}")
        if f.get("pattern"):
            parts.append(f"pattern {f['pattern']}")
        if f.get("required") == "Yes":
            parts.insert(0, "required")
        if parts:
            constraint_lines.append(f"{f['form_name']} / {f['name']}: " + ", ".join(parts))
    s["Field validations"] = (_bullet(constraint_lines[:60]) or NOT_EVIDENCED, bool(constraint_lines))
    action_lines = sorted({f"{a.data['label']} ({a.data['action_type']}) at {a.file}:{a.line}" for a in actions})
    s["User actions and operations"] = (_bullet(action_lines[:60]) or NOT_EVIDENCED, bool(action_lines))
    frontend_files = sorted({e.file for e in module_evidence if e.kind in ("route", "nav", "field", "action")})
    comps = sorted({r.data.get("component", "") for r in routes if r.data.get("component")})
    fe_lines = [f"Component {c}" for c in comps] + [f"File {f}" for f in frontend_files[:30]]
    s["Frontend components"] = (_bullet(fe_lines) or NOT_EVIDENCED, bool(fe_lines))
    handlers = sorted({f"{a['method']} {a['path']} -> {a.get('handler') or 'anonymous handler'} ({a.get('framework', '')})"
                       for a in apis})
    services = sorted(set(rec.get("services", []))) if sub is None else []
    be_lines = handlers + [f"Service {svc}" for svc in services]
    s["Backend controllers and services"] = (_bullet(be_lines[:60]) or NOT_EVIDENCED, bool(be_lines))
    api_lines = [f"{a['method']} {a['path']} | auth: {a['auth_required']}"
                 + (f" | roles: {', '.join(a['roles'])}" if a.get("roles") else "")
                 + (f" | called from: {', '.join(a['consumers'])}" if a.get("consumers") else "") for a in apis]
    s["Related APIs"] = (_bullet(api_lines[:60]) or NOT_EVIDENCED, bool(api_lines))
    ent_lines = []
    for e in entities:
        fks = ", ".join(f"{fk['column']} -> {fk['ref_table']}.{fk.get('ref_column', '')}" for fk in e.get("foreign_keys", []))
        ent_lines.append(f"{e['name']} (table {e.get('table', '')}; PK: {', '.join(e.get('primary_keys', [])) or 'not evidenced'}"
                         + (f"; FK: {fks}" if fks else "") + ")")
    s["Database entities and relationships"] = (_bullet(ent_lines[:60]) or NOT_EVIDENCED, bool(ent_lines))
    s["Business rules"] = (_bullet([f"{r['text']} ({r['kind']}; {r['source_ref']})" for r in rules[:60]]) or NOT_EVIDENCED, bool(rules))
    deps = [f"{r.target} ({r.label})" for r in module_relations(kb) if r.source == module.name] + \
           [f"Used by {r.source} ({r.label})" for r in module_relations(kb) if r.target == module.name]
    s["Dependencies on other modules"] = (_bullet(sorted(set(deps))) or NOT_EVIDENCED, bool(deps))
    wf_lines = []
    for w in workflows:
        wf_lines.append(f"{w['name']}: states [{', '.join(w.get('states', [])) or 'not evidenced'}]; "
                        f"transitions: {'; '.join(w.get('transitions', [])) or 'none evidenced'}")
    s["Operational workflows"] = (_bullet(wf_lines) or NOT_EVIDENCED, bool(wf_lines))
    acc = [f"{a['method']} {a['path']}: auth {a['auth_required']}" + (f", roles {', '.join(a['roles'])}" if a.get("roles") else "")
           for a in apis]
    if rec.get("roles"):
        acc.append("Roles referenced in code: " + ", ".join(rec["roles"]))
    if rec.get("auth_mechanisms"):
        acc.append("Mechanisms: " + ", ".join(rec["auth_mechanisms"]))
    s["Permissions and access control"] = (_bullet(acc) or NOT_EVIDENCED, bool(acc))
    error_lines = [f"{r['text']} ({r['kind']}; {r['source_ref']})" for r in rules if r.get("kind") == "Exception"]
    status_hits = []
    for file in module.source_files[:30]:
        text = read_text(root / file, 300_000) or ""
        for match in ERROR_PATTERN.finditer(text):
            line_no = text.count("\n", 0, match.start()) + 1
            status_hits.append(f"{file}:{line_no} '{match.group(0).strip()}'")
            if len(status_hits) >= 10:
                break
    error_lines += [f"HTTP/error literal {hit}" for hit in status_hits]
    s["Error handling"] = (_bullet(error_lines[:40]) or NOT_EVIDENCED, bool(error_lines))
    tests = []
    required = [f"{f['name']} ({f['form_name']})" for f in fields if f.get("required") == "Yes"]
    if required:
        tests.append("Mandatory fields to cover: " + ", ".join(required[:15]))
    no_auth = [f"{a['method']} {a['path']}" for a in apis if a["auth_required"] == "Not evidenced"]
    if no_auth:
        tests.append("Endpoints without authentication evidence (confirm expected behaviour): " + ", ".join(no_auth[:10]))
    if workflows:
        tests.append("Lifecycle transitions to cover end to end: " + "; ".join(
            t for w in workflows for t in w.get("transitions", [])[:6]))
    if any(e.get("unique_columns") for e in entities):
        tests.append("Uniqueness constraints to verify: " + ", ".join(
            f"{e['name']}({', '.join(e['unique_columns'])})" for e in entities if e.get("unique_columns")))
    if rec.get("open_questions") and sub is None:
        tests.append(f"Open questions for clarification: {len(rec['open_questions'])} (see Coverage Gaps)")
    s["Important testing considerations"] = (_bullet(tests) or NOT_EVIDENCED, bool(tests))
    refs = sorted({f"{e.file}:{e.line}" for e in module_evidence})[:40]
    s["Source references"] = (_bullet(refs) or NOT_EVIDENCED, bool(refs))

    gaps = [name for name in SECTIONS if not s[name][1]]
    record = {
        "module_id": module.module_id,
        "name": module.name if sub is None else f"{module.name} / {sub}",
        "type": "Module" if sub is None else "Submodule",
        "parent": "" if sub is None else module.name,
        "status": module.status,
        "evidence_gaps": gaps,
    }
    for name in SECTIONS:
        record[name] = s[name][0]
    return record


def _display_key(key: str) -> str:
    return display_name(key) if key else ""


def build_explanations(root: Path, kb: KnowledgeBase) -> list[dict]:
    """Module and submodule explanations, in module order. Only called when the user asked for them."""
    records: list[dict] = []
    for module in kb.modules:
        rec = kb.module_records.get(module.key, {})
        records.append(_explain(root, kb, module, rec, None))
        for sub in module.submodules:
            records.append(_explain(root, kb, module, rec, sub))
    return records

