"""Compares a supplied architecture diagram with the repository-derived architecture.

Findings never call a component "incorrect". An element that the repository cannot confirm is reported
as *unverified*, because it may belong to an external service or a separately managed repository.
"""
from __future__ import annotations

import re

from autotest_architect.architecture.diagram_parser import ParsedDiagram
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.models.architecture import ArchComponent, ArchRelation

SYNONYMS = {
    "postgres": "postgresql", "postgre": "postgresql", "psql": "postgresql", "mariadb": "mysql",
    "mongo": "mongodb", "db": "database", "datastore": "database", "ui": "frontend", "web": "frontend",
    "client": "frontend", "server": "backend", "api": "backend", "service": "backend", "rest": "api",
    "js": "javascript", "reactjs": "react", "vuejs": "vue", "nodejs": "node", "springboot": "spring",
}
STOP = {"the", "a", "an", "and", "of", "layer", "component", "app", "application", "module", "system", "tier"}


def _tokens(name: str) -> set[str]:
    words = re.split(r"[^a-z0-9]+", name.lower())
    tokens = {SYNONYMS.get(w, w) for w in words if w and w not in STOP}
    return tokens


def same_component(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    jaccard = len(ta & tb) / len(ta | tb)
    if jaccard >= 0.5:
        return True
    short, long_ = sorted([" ".join(sorted(ta)), " ".join(sorted(tb))], key=len)
    return len(short) >= 4 and short in long_


def _find(name: str, candidates: list[str]) -> str | None:
    return next((c for c in candidates if same_component(name, c)), None)


def compare(kb: KnowledgeBase, parsed: ParsedDiagram) -> list[dict]:
    findings: list[dict] = []
    if not parsed.supported:
        findings.append({"category": "Limitation", "item": parsed.source_file,
                         "detail": parsed.message or "Diagram could not be interpreted; comparison not performed.",
                         "confidence": "Missing information", "evidence": ""})
        return findings

    repo_components: list[ArchComponent] = [c for c in kb.components if c.layer != "Module"]
    repo_names = [c.name for c in repo_components]
    diagram_names = parsed.components

    for comp in repo_components:
        if _find(comp.name, diagram_names) is None:
            findings.append({"category": "Missing component", "item": comp.name,
                             "detail": f"{comp.component_type} found in repository but not shown in the diagram.",
                             "confidence": comp.confidence, "evidence": "; ".join(comp.evidence[:3])})

    for name in diagram_names:
        if _find(name, repo_names) is None:
            findings.append({"category": "Unverified component", "item": name,
                             "detail": "Shown in the diagram but not verified in the repository. It may be an external "
                                       "service or a separately managed repository.",
                             "confidence": "Unverified", "evidence": ""})
        if re.search(r"legacy|deprecated|old|v1 only", name, re.I):
            findings.append({"category": "Potentially outdated", "item": name,
                             "detail": "Label suggests the element may be outdated; confirm with the owning team.",
                             "confidence": "Unverified", "evidence": ""})

    repo_rels: list[ArchRelation] = [r for r in kb.relations if r.source in repo_names + [c.name for c in kb.components if c.layer == "Module"]
                                     and r.target in [c.name for c in kb.components]]

    def repo_has(a: str, b: str) -> ArchRelation | None:
        for r in repo_rels:
            if (same_component(r.source, a) and same_component(r.target, b)) or \
               (same_component(r.source, b) and same_component(r.target, a)):
                return r
        return None

    for src, dst, label in parsed.relations:
        s_match = _find(src, repo_names)
        d_match = _find(dst, repo_names)
        if s_match is None or d_match is None:
            findings.append({"category": "Unverified relationship", "item": f"{src} -> {dst}",
                             "detail": f"Relationship label '{label or '(none)'}' involves an element the repository does not confirm.",
                             "confidence": "Unverified", "evidence": ""})
            continue
        if repo_has(s_match, d_match):
            findings.append({"category": "Consistent relationship", "item": f"{src} -> {dst}",
                             "detail": f"Relationship is supported by repository evidence ({label or 'no label'}).",
                             "confidence": "Confirmed", "evidence": ""})
        else:
            findings.append({"category": "Inconsistent relationship", "item": f"{src} -> {dst}",
                             "detail": "Shown in the diagram but no matching relationship was found in the repository.",
                             "confidence": "Unverified", "evidence": ""})

    def shown(a: str, b: str) -> bool:
        return any((same_component(s, a) and same_component(d, b)) or (same_component(s, b) and same_component(d, a))
                   for s, d, _ in parsed.relations)

    category_map = {
        "HTTP API": "Missing API relationship",
        "persists": "Missing database relationship",
        "calls external": "Missing integration",
        "database connection": "Missing database relationship",
        "foreign key": "Missing database relationship",
        "imports": None,
    }
    for rel in kb.relations:
        if rel.source not in repo_names or rel.target not in repo_names:
            continue
        category = next((cat for key, cat in category_map.items() if key in rel.label), None)
        if category is None:
            continue
        if not shown(rel.source, rel.target):
            findings.append({"category": category, "item": f"{rel.source} -> {rel.target}",
                             "detail": f"Repository evidence shows: {rel.label}. Not present in the diagram.",
                             "confidence": rel.confidence, "evidence": "; ".join(rel.evidence[:3])})
    return findings
