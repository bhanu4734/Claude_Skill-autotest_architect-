"""Use-case flows: the exact path of every endpoint, from the page that calls it down to the table it writes.

    Page (route) -> API call -> Endpoint -> Controller method -> Service method -> Repository method -> Table
                                                                 (and Service -> External service)

Each step names the file and line it came from. Steps are only created from evidence: a call that cannot
be resolved to a class in the project stops the chain at that point, and the flow says so.
"""
from __future__ import annotations

from pathlib import Path

from autotest_architect.discovery.common import Evidence, import_resolves_to
from autotest_architect.discovery.module_builder import normalise_path
from autotest_architect.logger import get_logger

log = get_logger("flows")

MAX_DEPTH = 5
WALKED_KINDS = frozenset({"service", "other", "security"})
SKIPPED_RECEIVERS = frozenset({"log", "logger", "system", "objects", "collections", "arrays", "math"})


def _stem(path: str) -> str:
    return Path(path).stem


class _Flows:
    def __init__(self, evidence: list[Evidence]) -> None:
        self.evidence = evidence
        self.classes = [e for e in evidence if e.kind == "class"]
        self.by_name: dict[str, Evidence] = {}
        for item in self.classes:
            self.by_name.setdefault(item.data["name"], item)
        self.by_file: dict[str, list[Evidence]] = {}
        for item in self.classes:
            self.by_file.setdefault(item.file, []).append(item)
        self.entities: dict[str, Evidence] = {}
        for item in evidence:
            if item.kind == "entity":
                self.entities.setdefault(item.data["name"], item)
        for item in self.classes:  # a JPA class the database scan did not describe still has a table and columns
            name = item.data["name"]
            if item.data["kind"] == "entity" and name not in self.entities:
                self.entities[name] = Evidence("entity", item.file, item.line, item.chain, {
                    "name": name, "table": item.data.get("table") or name.lower(),
                    "technology": "JPA / Hibernate" if item.data["language"] in ("Java", "Kotlin") else item.data["language"],
                    "columns": [{"name": f["name"], "type": f["type"]} for f in item.data["fields"]],
                    "primary_keys": [],
                })
        self.routes = [e for e in evidence if e.kind == "route"]
        self.api_calls = [e for e in evidence if e.kind == "api_call"]
        self.imports = [e for e in evidence if e.kind == "import"]
        self.externals: dict[str, list[Evidence]] = {}
        for item in evidence:
            if item.kind == "external":
                self.externals.setdefault(item.file, []).append(item)

    # ------------------------------------------------------------------ frontend side
    def matching_calls(self, endpoint: Evidence) -> list[Evidence]:
        target = normalise_path(endpoint.data["path"])
        found = []
        for call in self.api_calls:
            if call.data.get("method") != endpoint.data["method"]:
                continue
            called = normalise_path(call.data["path"])
            if called == target or (target.startswith(called.rstrip("/") + "/") and
                                    "/" not in target[len(called.rstrip("/")) + 1:]):
                found.append(call)
        return found

    def importers(self, file: str, owner: str = "") -> list[str]:
        """Files importing this file. With an owner (the exported service object that holds the call), only files
        that import that object or everything from the module are counted: a page that imports only another
        service does not call this endpoint."""
        found = set()
        for imp in self.imports:
            if not import_resolves_to(imp.data["target"], file):
                continue
            names = imp.data.get("names") or []
            if not owner or not names or "*" in names or owner in names:
                found.add(imp.file)
        return sorted(found)

    def route_for(self, page_file: str) -> Evidence | None:
        stem = _stem(page_file)
        return next((r for r in self.routes if r.data.get("component") == stem), None)

    def entry_pages(self, endpoint: Evidence) -> list[tuple[str, Evidence | None]]:
        """Pages that reach the endpoint: the files importing the API client, or a file importing it that is a routed page."""
        pages: list[tuple[str, Evidence | None]] = []
        seen: set[str] = set()
        for call in self.matching_calls(endpoint):
            for importer in self.importers(call.file, call.data.get("owner", "")):
                found = None
                if self.route_for(importer):
                    found = (importer, self.route_for(importer))
                else:  # a component the page is built from: look one level further up for the routed page
                    for upper in self.importers(importer)[:6]:
                        if self.route_for(upper):
                            found = (upper, self.route_for(upper))
                            break
                if found is None:
                    found = (importer, None)
                if found[0] not in seen:
                    seen.add(found[0])
                    pages.append(found)
        return pages

    # ------------------------------------------------------------------ backend side
    def handler_class(self, endpoint: Evidence) -> tuple[Evidence, dict] | None:
        handler = endpoint.data.get("handler", "")
        if not handler:
            return None
        candidates = [(c, m) for c in self.by_file.get(endpoint.file, []) for m in c.data["methods"]
                      if m["name"] == handler and not m.get("constructor")]
        controllers = [pair for pair in candidates if pair[0].data["kind"] == "controller"]
        chosen = controllers or candidates
        return chosen[0] if chosen else None

    def resolve_target(self, cls: Evidence, receiver: str) -> Evidence | None:
        fields = {f["name"].lstrip("_").lower(): f["type"] for f in cls.data["fields"]}
        key = receiver.lstrip("_").lower()
        if key in SKIPPED_RECEIVERS:
            return None
        if key in fields:
            return self.by_name.get(fields[key])
        if receiver[:1].isupper():
            return self.by_name.get(receiver)
        return None

    def walk(self, cls: Evidence, method: dict, steps: list[dict], depth: int, visited: set) -> None:
        if depth >= MAX_DEPTH:
            return
        for call in method["calls"]:
            target = self.resolve_target(cls, call["receiver"])
            if target is None or target is cls:
                continue
            kind = target.data["kind"]
            if kind == "repository":
                steps.append(_step("Repository", f"{target.data['name']}.{call['method']}()",
                                   target.file, call["line"],
                                   detail=f"entity {target.data['entity'] or 'not evidenced'}"))
                entity = self.entities.get(target.data["entity"])
                if entity:
                    columns = ", ".join(c["name"] for c in entity.data.get("columns", [])[:12])
                    steps.append(_step("Table", f"{entity.data.get('table') or entity.data['name']}",
                                       entity.file, entity.line, detail=f"entity {entity.data['name']}: {columns}"))
                continue
            if kind not in WALKED_KINDS:
                continue
            key = (target.data["name"], call["method"])
            if key in visited:
                continue
            visited.add(key)
            member = next((m for m in target.data["methods"] if m["name"] == call["method"]), None)
            steps.append(_step("Service", f"{target.data['name']}.{call['method']}()", target.file,
                               member["line"] if member else call["line"],
                               detail=f"{kind} class {target.data['name']}"))
            for ext in self.externals.get(target.file, []):
                steps.append(_step("External", ext.data["name"], ext.file, ext.line,
                                   detail=ext.data.get("category", "external service")))
            if member:
                self.walk(target, member, steps, depth + 1, visited)

    # ------------------------------------------------------------------ flows
    def build(self, endpoint: Evidence) -> dict:
        steps: list[dict] = []
        pages = self.entry_pages(endpoint)
        for page_file, route in pages:
            label = route.data["path"] if route else _stem(page_file)
            detail = f"page {_stem(page_file)}" + ("" if route else " (no route found)")
            steps.append(_step("Page", label, page_file, route.line if route else 1, detail=detail,
                               route_file=route.file if route else ""))
        calls = self.matching_calls(endpoint)
        if calls:
            call = calls[0]
            client = call.data.get("receiver") or call.data.get("client", "client")
            steps.append(_step("API call", f"{client}.{endpoint.data['method'].lower()}('{call.data['path']}')",
                               call.file, call.line,
                               detail=f"in {call.data.get('owner') or _stem(call.file)}"))
        steps.append(_step("Endpoint", f"{endpoint.data['method']} {endpoint.data['path']}", endpoint.file,
                           endpoint.line, detail=f"auth: {endpoint.data.get('auth', 'Not evidenced')}"))
        handler = self.handler_class(endpoint)
        if handler:
            cls, method = handler
            steps.append(_step("Controller", f"{cls.data['name']}.{method['name']}()", cls.file, method["line"],
                               detail=f"controller class {cls.data['name']}"))
            self.walk(cls, method, steps, 0, {(cls.data["name"], method["name"])})
        return _flow_record(endpoint, steps, pages, calls)

    def all_flows(self) -> list[dict]:
        endpoints = [e for e in self.evidence if e.kind == "endpoint"]
        endpoints.sort(key=lambda e: (e.module_key, e.data["path"], e.data["method"]))
        flows = []
        for index, endpoint in enumerate(endpoints, start=1):
            flow = self.build(endpoint)
            flow["id"] = f"FLOW-{index:03d}"
            flows.append(flow)
        log.info("Flows: %d endpoint flows", len(flows))
        return flows


def _step(layer: str, label: str, file: str, line: int, detail: str = "", **extra) -> dict:
    return {"layer": layer, "label": label, "file": file, "line": line, "detail": detail, **extra}


def _flow_record(endpoint: Evidence, steps: list[dict], pages, calls) -> dict:
    unique: list[dict] = []
    seen: set[tuple] = set()
    for step in steps:  # the same call can be reached twice through different paths
        key = (step["layer"], step["label"], step["file"], step["line"])
        if key not in seen:
            seen.add(key)
            unique.append(step)
    tables = [s["label"] for s in unique if s["layer"] == "Table"]
    has_backend = any(s["layer"] == "Controller" for s in unique)
    if not has_backend:
        completeness = "Endpoint only: the controller method could not be located"
    elif not tables and any(s["layer"] == "Service" for s in unique):
        completeness = "Ends at a service: no repository call could be resolved"
    elif not tables:
        completeness = "Ends at the controller: no further calls were resolved"
    elif not pages:
        completeness = "Complete from controller to table; no calling page was found"
    else:
        completeness = "Complete: page to table"
    return {
        "title": f"{endpoint.data['method']} {endpoint.data['path']}",
        "method": endpoint.data["method"],
        "path": endpoint.data["path"],
        "module": endpoint.module_key,
        "handler": endpoint.data.get("handler", ""),
        "auth": endpoint.data.get("auth", "Not evidenced"),
        "roles": endpoint.data.get("roles", []),
        "file": endpoint.file,
        "line": endpoint.line,
        "tables": tables,
        "completeness": completeness,
        "steps": unique,
        "pages": [p for p, _ in pages],
        "api_calls": len(calls),
    }


def build_flows(evidence: list[Evidence]) -> list[dict]:
    return _Flows(evidence).all_flows()
