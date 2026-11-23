"""Component catalogue: one record for every class, page, endpoint, table and external service in the project.

Each record has a summary written from facts found in the code (methods, injected dependencies, endpoints,
columns, call sites). Nothing in a summary is guessed; when a fact is missing the summary says so.
"""
from __future__ import annotations

from collections import defaultdict

from autotest_architect.discovery.common import Evidence
from autotest_architect.knowledge_base import KnowledgeBase

KIND_LABEL = {
    "controller": "Controller", "service": "Service", "repository": "Repository", "entity": "Entity",
    "dto": "DTO", "config": "Configuration", "security": "Security", "context": "Database context",
    "other": "Class",
}
LAYER_FOR_KIND = {
    "controller": "Controller", "service": "Service", "repository": "Repository", "entity": "Table",
    "security": "Service", "context": "Repository", "dto": "Support", "config": "Support", "other": "Support",
}


def _join(items: list[str], limit: int = 12) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" and {len(items) - limit} more" if len(items) > limit else "") if items else "none"


def build_catalogue(kb: KnowledgeBase) -> list[dict]:
    items: list[dict] = []
    classes = [e for e in kb.evidence if e.kind == "class"]
    class_names = {c.data["name"] for c in classes}
    dependents: dict[str, set[str]] = defaultdict(set)
    for c in classes:
        for field in c.data["fields"]:
            if field["type"] in class_names:
                dependents[field["type"]].add(c.data["name"])
    flows_by_handler_file: dict[str, list[dict]] = defaultdict(list)
    for flow in kb.flows:
        flows_by_handler_file[flow["file"]].append(flow)
    entities_by_name = {e.data["name"]: e for e in kb.evidence if e.kind == "entity"}
    for c in classes:  # a JPA class the database scan did not describe still is a table, with its columns
        name = c.data["name"]
        if c.data["kind"] == "entity" and name not in entities_by_name:
            fallback = Evidence("entity", c.file, c.line, c.chain, {
                "name": name, "table": c.data.get("table") or name.lower(),
                "technology": "JPA / Hibernate" if c.data["language"] in ("Java", "Kotlin") else c.data["language"],
                "columns": [{"name": f["name"], "type": f["type"]} for f in c.data["fields"]],
                "primary_keys": [],
            })
            fallback.module_key = c.module_key
            entities_by_name[name] = fallback
    repos_by_entity: dict[str, list[str]] = defaultdict(list)
    for c in classes:
        if c.data["kind"] == "repository" and c.data["entity"]:
            repos_by_entity[c.data["entity"]].append(c.data["name"])

    for c in classes:
        d = c.data
        deps = sorted({f["type"] for f in d["fields"] if f["type"] in class_names})
        used_by = sorted(dependents.get(d["name"], set()))
        methods = [m for m in d["methods"] if not m.get("constructor")]
        served = [f"{f['title']}" for f in flows_by_handler_file.get(c.file, [])] if d["kind"] == "controller" else []
        summary = _class_summary(d, deps, used_by, methods, served, repos_by_entity)
        items.append({
            "type": KIND_LABEL.get(d["kind"], "Class"), "name": d["name"], "layer": LAYER_FOR_KIND.get(d["kind"], "Support"),
            "module": c.module_key, "file": c.file, "line": c.line, "summary": summary,
            "details": {
                "language": d["language"], "annotations": d["annotations"], "declaration": d["header"],
                "methods": [f"{m['name']}({', '.join(p['name'] for p in m['params'])})" for m in methods],
                "depends_on": deps, "used_by": used_by, "endpoints": served,
            },
        })

    for flow in kb.flows:
        items.append({
            "type": "Endpoint", "name": flow["title"], "layer": "Endpoint", "module": flow["module"],
            "file": flow["file"], "line": flow["line"],
            "summary": (f"{flow['title']} handled by {flow['handler'] or 'an anonymous handler'}. "
                        f"Access: {flow['auth']}" + (f" (roles {', '.join(flow['roles'])})" if flow["roles"] else "")
                        + f". Called from {len(flow['pages'])} page(s). Writes to: {_join(flow['tables'])}. "
                        f"{flow['completeness']}."),
            "details": {"flow": flow["id"], "auth": flow["auth"], "roles": flow["roles"],
                        "pages": flow["pages"], "tables": flow["tables"], "completeness": flow["completeness"]},
        })

    routes_by_component: dict[str, list[str]] = defaultdict(list)
    for r in kb.evidence:
        if r.kind == "route" and r.data.get("component"):
            routes_by_component[r.data["component"]].append(r.data["path"])
    frontend_files: dict[str, dict] = {}
    for e in kb.evidence:
        if e.kind in ("api_call", "field", "action", "route", "nav"):
            entry = frontend_files.setdefault(e.file, {"calls": [], "fields": [], "actions": [], "routes": []})
            if e.kind == "api_call":
                entry["calls"].append(f"{e.data['method']} {e.data['path']}")
            elif e.kind == "field":
                entry["fields"].append(e.data.get("name", ""))
            elif e.kind == "action":
                entry["actions"].append(e.data.get("label", ""))
            elif e.kind == "route":
                entry["routes"].append(e.data.get("path", ""))
    for path, info in sorted(frontend_files.items()):
        stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        routes = sorted(set(info["routes"])) or sorted(set(routes_by_component.get(stem, [])))
        if not (info["calls"] or info["fields"] or routes or info["actions"]):
            continue
        if not routes and not info["calls"]:
            continue  # shared pieces without a route or a server call are described by their parents
        items.append({
            "type": "Page", "name": stem, "layer": "Page", "module": "", "file": path, "line": 1,
            "summary": (f"Screen at {_join(routes, 3) if routes else 'no route found'}. Calls the server: "
                        f"{_join(sorted(set(info['calls'])), 6)}. Form fields: {_join(sorted(set(info['fields'])), 10)}. "
                        f"Actions: {_join(sorted(set(info['actions'])), 8)}."),
            "details": {"routes": routes, "api_calls": sorted(set(info["calls"])),
                        "fields": sorted(set(info["fields"])), "actions": sorted(set(info["actions"]))},
        })

    for name, e in sorted(entities_by_name.items()):
        columns = [f"{c['name']} {c.get('type', '')}".strip() for c in e.data.get("columns", [])]
        items.append({
            "type": "Table", "name": e.data.get("table") or name, "layer": "Table", "module": e.module_key,
            "file": e.file, "line": e.line,
            "summary": (f"Entity {name} stored in table {e.data.get('table') or name} ({e.data.get('technology') or 'database'}). "
                        f"Columns: {_join(columns, 12)}. Primary key: {_join(e.data.get('primary_keys', []))}. "
                        f"Repositories: {_join(sorted(repos_by_entity.get(name, [])))}."),
            "details": {"columns": e.data.get("columns", []), "primary_keys": e.data.get("primary_keys", []),
                        "foreign_keys": e.data.get("foreign_keys", []), "unique": e.data.get("unique_columns", []),
                        "not_null": e.data.get("not_null_columns", []), "repositories": sorted(repos_by_entity.get(name, []))},
        })

    for e in kb.evidence:
        if e.kind == "external":
            items.append({
                "type": "External service", "name": e.data["name"], "layer": "External", "module": e.module_key,
                "file": e.file, "line": e.line,
                "summary": f"{e.data.get('category', 'External service')} used from {e.file} ({e.data.get('technology', '')}).",
                "details": {"category": e.data.get("category", ""), "host": e.data.get("host", "")},
            })

    for index, item in enumerate(items, start=1):
        item["id"] = f"CMP-{index:03d}"
    return items


def _class_summary(d: dict, deps: list[str], used_by: list[str], methods: list[dict], served: list[str],
                   repos_by_entity: dict[str, list[str]]) -> str:
    names = [m["name"] for m in methods]
    kind = d["kind"]
    if kind == "controller":
        return (f"Controller exposing {len(served)} endpoint(s) and {len(methods)} method(s): {_join(names)}. "
                f"Delegates to: {_join(deps)}.")
    if kind == "service":
        return (f"Service with {len(methods)} operation(s): {_join(names)}. Uses: {_join(deps)}. "
                f"Called by: {_join(used_by)}.")
    if kind == "repository":
        return (f"Repository for entity {d['entity'] or 'not evidenced'}. Queries and methods: {_join(names)}.")
    if kind == "entity":
        return f"Entity class {d['name']} with fields {_join([f['name'] for f in d['fields']])}."
    if kind == "dto":
        return f"Data transfer object with fields {_join([f['name'] for f in d['fields']])}."
    if kind == "config":
        return f"Configuration class with {len(methods)} method(s): {_join(names)}."
    if kind == "security":
        return f"Security component with {len(methods)} method(s): {_join(names)}. Used by: {_join(used_by)}."
    if kind == "context":
        return f"Database context exposing tables: {_join(sorted(d['dbsets']))}."
    return f"Class with {len(methods)} method(s): {_join(names)}. Uses: {_join(deps)}."
