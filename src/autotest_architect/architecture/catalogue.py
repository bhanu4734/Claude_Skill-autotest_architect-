"""Component catalogue: one record for every class, page, endpoint, table and external service in the project.

Each record has a summary written from facts found in the code (methods, injected dependencies, endpoints,
columns, call sites). Nothing in a summary is guessed; when a fact is missing the summary says so.
"""
from __future__ import annotations

from collections import defaultdict

from autotest_architect.discovery.common import Evidence, snake_case, table_key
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
                "name": name, "table": c.data.get("table") or snake_case(name),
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

    from autotest_architect.reporting.plain_language import access_rule, table_use
    for flow in kb.flows:
        pages = len(flow["pages"])
        items.append({
            "type": "Endpoint", "name": flow["title"], "layer": "Endpoint", "module": flow["module"],
            "file": flow["file"], "line": flow["line"],
            "summary": (f"{flow['title']} handled by {flow['handler'] or 'an anonymous handler'}. "
                        f"{access_rule(flow.get('auth', 'Not evidenced'), flow.get('roles'))} "
                        f"Called from {pages} page{'s' if pages != 1 else ''}. {table_use(flow)} "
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
    page_files = {e.file for e in kb.evidence if e.kind == "page" and not e.data.get("props")}
    for path, info in sorted(frontend_files.items()):
        stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        own_routes = sorted(set(info["routes"]))
        rendered_at = sorted(set(routes_by_component.get(stem, [])))
        calls, fields, actions = sorted(set(info["calls"])), sorted(set(info["fields"])), sorted(set(info["actions"]))
        if rendered_at or path in page_files or (fields and not own_routes):
            kind, summary = "Page", (f"Screen at {_join(rendered_at, 3) if rendered_at else 'no route found'}. "
                                     f"Calls the server: {_join(calls, 6)}. Form fields: {_join(fields, 10)}. "
                                     f"Actions: {_join(actions, 8)}.")
        elif own_routes:  # App.jsx, router.js: declares the screens, is not one of them
            kind, summary = "Router", f"Declares {len(own_routes)} route(s): {_join(own_routes, 12)}."
        elif calls:  # services/api.js: the client the screens use to call the server
            kind, summary = "API client", f"Sends {len(calls)} request(s) to the server: {_join(calls, 12)}."
        else:
            continue  # shared pieces without a route or a server call are described by their parents
        items.append({
            "type": kind, "name": stem, "layer": "Page" if kind == "Page" else "Support", "module": "", "file": path,
            "line": 1, "summary": summary,
            "details": {"routes": rendered_at or own_routes, "api_calls": calls, "fields": fields, "actions": actions},
        })

    for name, e in _one_per_table(entities_by_name, repos_by_entity):
        columns = [f"{c['name']} {c.get('type', '')}".strip() for c in e.data.get("columns", [])]
        items.append({
            "type": "Table", "name": e.data.get("table") or name, "layer": "Table", "module": e.module_key,
            "file": e.file, "line": e.line,
            "summary": (f"Entity {name} stored in table {e.data.get('table') or name} ({e.data.get('technology') or 'database'}). "
                        f"Columns: {_join(columns, 12)}. Primary key: {_join(e.data.get('primary_keys', []))}. "
                        f"Repositories: {_join(sorted(repos_by_entity.get(name, [])))}."),
            "details": {"columns": e.data.get("columns", []), "primary_keys": e.data.get("primary_keys", []),
                        "foreign_keys": e.data.get("foreign_keys", []), "unique": e.data.get("unique_columns", []),
                        "not_null": e.data.get("not_null_columns", []), "repositories": sorted(repos_by_entity.get(name, [])),
                        "also_defined_in": e.data.get("also_defined_in", [])},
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


def _one_per_table(entities_by_name: dict, repos_by_entity: dict) -> list[tuple[str, Evidence]]:
    """One entry per database table. A table described both by a class (JPA entity Category) and by SQL
    (CREATE TABLE categories) is one table: the class is kept, the SQL constraints are added to it."""
    by_table: dict[str, list[tuple[str, Evidence]]] = {}
    for name, e in sorted(entities_by_name.items()):
        by_table.setdefault(table_key(e.data.get("table") or name), []).append((name, e))
    out: list[tuple[str, Evidence]] = []
    for table, group in sorted(by_table.items()):
        group.sort(key=lambda pair: (not repos_by_entity.get(pair[0]), not pair[1].file.endswith((".java", ".kt", ".cs", ".py", ".ts"))))
        name, keep = group[0]
        if len(group) > 1:
            data = dict(keep.data)
            sql = next((e for _, e in group if e.data.get("technology") == "SQL DDL"), None)
            if sql is not None:  # the name the database uses
                data["table"] = sql.data.get("table") or data.get("table")
            for _, other in group[1:]:
                for key in ("primary_keys", "unique_columns", "not_null_columns"):
                    data[key] = sorted(set(data.get(key, []) or []) | set(other.data.get(key, []) or []))
                known = {(fk.get("column"), fk.get("ref_table")) for fk in data.get("foreign_keys", []) or []}
                data["foreign_keys"] = list(data.get("foreign_keys", []) or []) + [
                    fk for fk in other.data.get("foreign_keys", []) or [] if (fk.get("column"), fk.get("ref_table")) not in known]
                if not data.get("columns"):
                    data["columns"] = other.data.get("columns", [])
                data["also_defined_in"] = sorted(set(data.get("also_defined_in", [])) | {f"{other.file}:{other.line}"})
            keep = Evidence(keep.kind, keep.file, keep.line, keep.chain, data)
            keep.module_key = group[0][1].module_key
        out.append((name, keep))
    return out
