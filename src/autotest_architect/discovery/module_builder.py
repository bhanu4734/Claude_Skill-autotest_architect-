"""Sequential module processing: builds features, fields, APIs, entities, rules and workflows for one
module from its evidence, then assigns a processing status.

A module is ``Completed`` only when every layer that exists in the project contributes evidence and
the module has at least one feature. Anything less is ``Partially Analysed`` or ``Blocked``; the
reasons are recorded in ``limitations`` so the report never implies more coverage than was inspected.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from autotest_architect.discovery.common import Evidence, table_key
from autotest_architect.discovery.module_mapper import display_name
from autotest_architect.models.api import ApiEndpoint
from autotest_architect.models.database_entity import DatabaseEntity
from autotest_architect.models.feature import BusinessRule, Feature, FormField, Workflow
from autotest_architect.models.module import Module

MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE", "ANY"})
ACTION_OPERATIONS = {"create": "Create", "update": "Update", "delete": "Delete", "approve": "Approve",
                     "reject": "Reject", "search": "Search", "export": "Export", "login": "Login",
                     "logout": "Logout", "cancel": "Cancel"}
ENDPOINT_PATH_PARAM = re.compile(r"\{[^}]*\}|:\w+|<[^>]*>|\[[^\]]*\]")


def normalise_path(path: str) -> str:
    return ENDPOINT_PATH_PARAM.sub("{}", path).rstrip("/") or "/"


API_PREFIX_SEGMENT = re.compile(r"^(api|apis|rest|v\d+(?:\.\d+)?)$", re.I)


def route_key(path: str) -> str:
    """The part of a path that names the resource, for matching a client call to an endpoint. A leading /api, /rest
    or version segment is a base address that one side may include and the other not (axios baseURL '/api',
    Spring server.servlet.context-path=/api), so it is ignored: /api/v1/orders/{id} and /orders/{x} match."""
    segments = [s for s in normalise_path(path).split("/") if s]
    while len(segments) > 1 and API_PREFIX_SEGMENT.match(segments[0]):
        segments.pop(0)
    return "/" + "/".join(segments)


def endpoint_index(entries) -> dict[tuple[str, str, str], str]:
    """An index of endpoints for endpoint_lookup, built from (method, path, value) triples. Each endpoint is kept under
    its full path, so /api/v1/users and /api/v2/users stay two endpoints, and under its route_key for client calls
    that leave out a base address. When several endpoints share a route_key, the first one keeps it."""
    index: dict[tuple[str, str, str], str] = {}
    for method, path, value in entries:
        index.setdefault(("path", method, normalise_path(path)), value)
        index.setdefault(("key", method, route_key(path)), value)
    return index


def endpoint_lookup(endpoints: dict[tuple[str, str, str], str], method: str, path: str) -> str | None:
    """The endpoint a client call reaches: the same method and full path first, then the same route without a base
    address (/api, /v1). An endpoint that accepts any method also matches."""
    full, key = normalise_path(path), route_key(path)
    for kind, target in (("path", full), ("key", key)):
        found = endpoints.get((kind, method, target)) or endpoints.get((kind, "ANY", target))
        if found:
            return found
    return None


def _title(text: str) -> str:
    return display_name(text)


@dataclass
class ModuleRecords:
    module_id: str
    module_key: str
    features: list[Feature] = field(default_factory=list)
    fields: list[FormField] = field(default_factory=list)
    apis: list[ApiEndpoint] = field(default_factory=list)
    entities: list[DatabaseEntity] = field(default_factory=list)
    rules: list[BusinessRule] = field(default_factory=list)
    workflows: list[Workflow] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    auth_mechanisms: list[str] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    external: list[dict] = field(default_factory=list)
    screens_nav: list[dict] = field(default_factory=list)
    status: str = "Pending"
    files: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    # calls this module makes to an API that is not an endpoint of this repository (the app side is tested)
    client_calls: list[dict] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return {"features": len(self.features), "fields": len(self.fields), "apis": len(self.apis),
                "entities": len(self.entities), "business_rules": len(self.rules),
                "workflows": len(self.workflows), "files": len(self.files)}

    def to_dict(self) -> dict:
        return asdict(self)


class IdAllocator:
    """Per-module, deterministic IDs (FEA-EMP-001). Module-local numbering keeps reused records valid."""

    def __init__(self) -> None:
        self._counters: dict[tuple[str, str], int] = {}

    def next(self, prefix: str, code: str) -> str:
        key = (prefix, code)
        self._counters[key] = self._counters.get(key, 0) + 1
        return f"{prefix}-{code}-{self._counters[key]:03d}"


def build_module(module: Module, items: list[Evidence], api_calls: list[Evidence],
                 project_layers: set[str], parse_limitations: list[str],
                 all_endpoints: dict[tuple[str, str, str], str] | None = None) -> ModuleRecords:
    """all_endpoints: every endpoint of the repository, as built by endpoint_index(). A call that reaches any of them is a
    call inside this repository, not a call to an outside API, even when another module owns the endpoint."""
    ids = IdAllocator()
    rec = ModuleRecords(module_id=module.module_id, module_key=module.key)
    rec.files = sorted({i.file for i in items})
    rec.limitations.extend(parse_limitations)

    by_kind: dict[str, list[Evidence]] = {}
    for item in items:
        by_kind.setdefault(item.kind, []).append(item)

    def sub_of(item: Evidence) -> str:
        return _title(item.submodule_key) if item.submodule_key else module.name

    # ---- endpoints -> APIs and API-operation features
    # one API per method and full path: /api/v1/users and /api/v2/users are two endpoints
    endpoint_ev = _unique(by_kind.get("endpoint", []), lambda e: (e.data["method"], normalise_path(e.data["path"])))
    for item in endpoint_ev:
        method, path = item.data["method"], item.data["path"]
        auth = item.data.get("auth", "Not evidenced")
        api = ApiEndpoint(
            api_id=ids.next("EP", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item), method=method, path=path, handler=item.data.get("handler", ""),
            framework=item.data.get("framework", ""), auth_required=auth,
            roles=item.data.get("roles", []), source_ref=f"{item.file}:{item.line}",
            auth_source=item.data.get("auth_source", ""), status_code=item.data.get("status_code"),
            denied=bool(item.data.get("denied")),
            crud_op=item.data.get("crud_op", ""), confidence=item.confidence,
        )
        rec.apis.append(api)
        feature_ops = [api.crud_op] if api.crud_op else []
        rec.features.append(Feature(
            feature_id=ids.next("FEA", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item), name=f"{method} {path} ({api.handler or 'anonymous handler'})",
            kind="API Operation",
            description=(f"Backend endpoint implemented with {api.framework}."
                         + (f" Declared success status: {item.data['status_code']}." if item.data.get("status_code") else "")),
            source_refs=[api.source_ref], operations=feature_ops, api_ids=[api.api_id],
            confidence=item.confidence,
        ))
        if auth == "Not evidenced" and method in MUTATING:
            rec.open_questions.append(
                f"{method} {path}: no authentication evidence in source; confirm the expected response for unauthenticated requests.")

    api_by_norm = endpoint_index((api.method, api.path, api.api_id) for api in rec.apis)
    rec.client_calls = [
        {"method": c.data["method"], "path": c.data["path"], "owner": c.data.get("owner", ""),
         "source_ref": f"{c.file}:{c.line}"}
        for c in api_calls
        if c.module_key == module.key and not endpoint_lookup(api_by_norm, c.data["method"], c.data["path"])
        and not (all_endpoints and endpoint_lookup(all_endpoints, c.data["method"], c.data["path"]))
    ]

    # consumers: frontend calls that match an endpoint of this module
    for call in api_calls:
        api_id = endpoint_lookup(api_by_norm, call.data["method"], call.data["path"])
        if api_id:
            for api in rec.apis:
                if api.api_id == api_id and call.file not in api.consumers:
                    api.consumers.append(call.file)

    # ---- frontend screens
    actions_by_file: dict[str, set[str]] = {}
    for action in by_kind.get("action", []):
        op = ACTION_OPERATIONS.get(action.data.get("action_type", ""))
        if op:
            actions_by_file.setdefault(action.file, set()).add(op)
    seen_paths: set[str] = set()
    # a route declared in the router and repeated in a menu list is one screen: the declaration with a component wins
    routes = sorted(by_kind.get("route", []), key=lambda r: (not r.data.get("component"), r.file, r.line))
    for item in routes + by_kind.get("page", []):
        path = item.data.get("path") or item.data.get("name") or item.file
        key = path if item.kind == "route" else f"{item.file}|{path}"
        if key in seen_paths:
            continue
        seen_paths.add(key)
        ops = sorted(actions_by_file.get(item.file, set()))
        linked_apis = []
        for call in api_calls:
            if call.file == item.file:
                api_id = endpoint_lookup(api_by_norm, call.data["method"], call.data["path"])
                if api_id and api_id not in linked_apis:
                    linked_apis.append(api_id)
        if item.kind == "page":
            description = f"Page in {item.file} ({item.data.get('reason', 'no declared route')})."
        else:
            description = f"Route '{path}'" + (f" rendering component '{item.data['component']}'"
                                               if item.data.get("component") else "") + "."
        is_component = item.kind == "page" and bool(item.data.get("props"))  # a reusable piece, not a screen
        rec.features.append(Feature(
            feature_id=ids.next("FEA", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item),
            name=f"{_title(item.submodule_key) if item.submodule_key else module.name} "
                 f"{'component' if is_component else 'screen'} {path}",
            kind="Component" if is_component else "Screen", description=description,
            source_refs=[f"{item.file}:{item.line}"], operations=ops, api_ids=linked_apis,
            confidence=item.confidence, component=item.data.get("component", ""),
            props=list(item.data.get("props", [])), guard=item.data.get("guard", ""),
        ))
    for item in by_kind.get("nav", []):
        rec.screens_nav.append({"label": item.data["label"], "path": item.data["path"], "source": f"{item.file}:{item.line}"})

    # ---- form fields (frontend forms, backend DTOs and schemas)
    seen_fields: set[tuple[str, str, str]] = set()
    for item in by_kind.get("field", []):
        d = item.data
        signature = (d.get("form", ""), d.get("name", ""), d.get("source", ""))
        if signature in seen_fields:
            continue
        seen_fields.add(signature)
        rec.fields.append(FormField(
            field_id=ids.next("FLD", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item), form_name=d.get("form", ""), name=d.get("name", ""),
            label=d.get("label") or d.get("name", ""), source=d.get("source", "Frontend form"),
            html_type=d.get("html_type", "text"), required=d.get("required", "Not evidenced"),
            max_length=d.get("max_length"), min_length=d.get("min_length"),
            min_value=d.get("min_value"), max_value=d.get("max_value"), pattern=d.get("pattern", "") or "",
            source_ref=f"{item.file}:{item.line}", confidence=item.confidence,
        ))

    # ---- database entities (each entity is also a data feature, so its constraint tests trace to one).
    # An ORM class and the SQL table it maps to are one entity: their constraints are merged. Two different tables
    # that share leading words (purchase_orders, purchase_order_items) stay two entities.
    by_table: dict[str, list[Evidence]] = {}
    for item in by_kind.get("entity", []):
        by_table.setdefault(table_key(item.data.get("table") or item.data["name"]), []).append(item)
    merged = [_merge_entities(group) for group in by_table.values()]
    for item in sorted(merged, key=lambda e: e.data["name"]):
        d = item.data
        entity = DatabaseEntity(
            entity_id=ids.next("DBE", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item), name=d["name"], table=d.get("table", d["name"]),
            technology=d.get("technology", ""), columns=d.get("columns", []),
            primary_keys=d.get("primary_keys", []), foreign_keys=d.get("foreign_keys", []),
            unique_columns=d.get("unique_columns", []), not_null_columns=d.get("not_null_columns", []),
            source_ref=f"{item.file}:{item.line}", confidence=item.confidence,
        )
        rec.entities.append(entity)
        rec.features.append(Feature(
            feature_id=ids.next("FEA", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item), name=f"Persist {d['name']} ({entity.table})", kind="Data entity",
            description=f"Stored in table {entity.table} ({entity.technology}).",
            source_refs=[entity.source_ref], operations=["Create", "Read", "Update", "Delete"] if entity.primary_keys else [],
            entity_names=[d["name"]], confidence=item.confidence,
        ))

    # ---- business rules
    seen_rules: set[str] = set()
    for item in by_kind.get("rule", []):
        text = item.data.get("text", "").strip()
        if not text or text.lower() in seen_rules:
            continue
        seen_rules.add(text.lower())
        rec.rules.append(BusinessRule(
            rule_id=ids.next("BR", module.code), module_id=module.module_id, module_key=module.key,
            submodule=sub_of(item), text=text, kind=item.data.get("kind", "Service logic"),
            source_ref=f"{item.file}:{item.line}", confidence=item.confidence,
        ))

    # ---- workflows and transitions
    transitions = by_kind.get("transition", [])
    transition_texts = [f"{t.data['verb']} -> {t.data['target_state']} ({t.data['method']} {t.data['path']})"
                        for t in transitions]
    for item in by_kind.get("workflow", []):
        rec.workflows.append(Workflow(
            workflow_id=ids.next("WF", module.code), module_id=module.module_id, module_key=module.key,
            name=item.data.get("name", ""), states=item.data.get("states", []),
            transitions=list(transition_texts), source_refs=[f"{item.file}:{item.line}"],
            confidence=item.confidence,
        ))
    if transitions and not rec.workflows:
        rec.workflows.append(Workflow(
            workflow_id=ids.next("WF", module.code), module_id=module.module_id, module_key=module.key,
            name=f"{module.name} lifecycle (from transition endpoints)", states=[],
            transitions=transition_texts, source_refs=[f"{transitions[0].file}:{transitions[0].line}"],
            confidence="Inferred"))
    for w in rec.workflows:
        rec.features.append(Feature(
            feature_id=ids.next("FEA", module.code), module_id=module.module_id, module_key=module.key,
            submodule=module.name, name=f"Workflow: {w.name}", kind="Workflow",
            description=f"States: {', '.join(w.states) or 'not evidenced'}. Transitions: {len(w.transitions)}.",
            source_refs=w.source_refs, operations=[], confidence=w.confidence,
        ))

    # ---- roles, auth, services, external integrations
    rec.roles = sorted({item.data["name"] for item in by_kind.get("role", [])} | {r for a in rec.apis for r in a.roles})
    rec.auth_mechanisms = sorted({i.data.get("mechanism", "") for i in by_kind.get("auth", []) if i.data.get("mechanism")})
    if any(a.auth_required == "Yes" for a in rec.apis):
        rec.auth_mechanisms = sorted(set(rec.auth_mechanisms) | {"Authentication guard on endpoints"})
    rec.services = sorted({i.data["name"] for i in by_kind.get("service", [])})
    rec.external = [dict(i.data, source=f"{i.file}:{i.line}") for i in by_kind.get("external", [])]

    # ---- status
    layers_present: set[str] = set()
    if rec.screens_nav or by_kind.get("route") or by_kind.get("action") or \
            any(f.source == "Frontend form" for f in rec.fields):
        layers_present.add("Frontend")
    if rec.apis or rec.rules or rec.services or any(f.source != "Frontend form" for f in rec.fields):
        layers_present.add("Backend")
    if rec.entities:
        layers_present.add("Database")
    missing = sorted(layer for layer in project_layers & {"Frontend", "Backend", "Database"} if layer not in layers_present)
    if not rec.features and not rec.entities:
        rec.status = "Blocked"
        rec.limitations.append("No discoverable features (no endpoints, screens, or entities with anchored evidence).")
    elif missing or parse_limitations:
        rec.status = "Partially Analysed"
        for layer in missing:
            rec.limitations.append(f"No {layer.lower()} evidence attached to this module although the project has a {layer.lower()} layer.")
    else:
        rec.status = "Completed"
    if rec.client_calls and not rec.features:
        # every generated test traces to a feature; a module that only calls outside APIs gets one for those calls
        rec.features.append(Feature(
            feature_id=ids.next("FEA", module.code), module_id=module.module_id, module_key=module.key,
            submodule="", name="Requests to an API outside this repository", kind="Client request",
            description="Requests this repository sends to an API outside it. Only the request is tested; the response belongs to that API.",
            source_refs=sorted({c["source_ref"] for c in rec.client_calls}), operations=[], api_ids=[],
            confidence="Confirmed",
        ))
    return rec


def _merge_entities(group: list[Evidence]) -> Evidence:
    """One table described in several places (the JPA class and CREATE TABLE): the description with the most columns
    is kept, and the constraints found anywhere are added to it, so no NOT NULL, UNIQUE or foreign key is lost."""
    group = sorted(group, key=lambda e: -len(e.data.get("columns", [])))
    best = group[0]
    if len(group) == 1:
        return best
    data = dict(best.data)
    for other in group[1:]:
        for key in ("primary_keys", "unique_columns", "not_null_columns"):
            data[key] = sorted(set(data.get(key, []) or []) | set(other.data.get(key, []) or []))
        known = {(fk.get("column"), table_key(fk.get("ref_table", ""))) for fk in data.get("foreign_keys", []) or []}
        data["foreign_keys"] = list(data.get("foreign_keys", []) or []) + [
            fk for fk in other.data.get("foreign_keys", []) or []
            if (fk.get("column"), table_key(fk.get("ref_table", ""))) not in known]
    # the SQL name is the real table name when the class did not say (CREATE TABLE categories vs class Category);
    # the class name is the name a developer uses for it (PurchaseRequest, not purchase_requests)
    sql = next((e for e in group if e.data.get("technology") == "SQL DDL"), None)
    if sql is not None:
        data["table"] = sql.data.get("table") or data.get("table")
    model = next((e for e in group if e.data.get("technology") != "SQL DDL"), None)
    if model is not None:
        data["name"] = model.data["name"]
        data["technology"] = model.data.get("technology", data.get("technology"))
    merged = Evidence(best.kind, best.file, best.line, best.chain, data, best.confidence)
    merged.module_key, merged.submodule_key = best.module_key, best.submodule_key
    return merged


def _unique(items: list[Evidence], key) -> list[Evidence]:
    seen = set()
    result = []
    for item in items:
        k = key(item)
        if k not in seen:
            seen.add(k)
            result.append(item)
    return result

