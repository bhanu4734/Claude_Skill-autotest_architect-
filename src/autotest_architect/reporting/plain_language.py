"""Plain-language descriptions of endpoints, for users who do not read the code.

Each sentence is built only from evidence: the HTTP method, the path, the handler's name, the access rule found in the
code, the services and tables the flow reaches. Nothing is guessed. Where a fact is missing, the sentence says so.
"""
from __future__ import annotations

from typing import Any

ACTION = {"Create": "Creates", "Read": "Reads", "Update": "Updates", "Delete": "Deletes"}
METHOD_ACTION = {"GET": "Reads", "POST": "Creates or runs", "PUT": "Replaces", "PATCH": "Updates",
                 "DELETE": "Deletes"}


def _access(api: dict[str, Any]) -> str:
    auth = api.get("auth_required", "Not evidenced")
    roles = api.get("roles") or []
    if auth == "No":
        return "Public: no login is needed."
    if auth == "Yes":
        if roles:
            return "Login needed, role " + " or ".join(roles) + "."
        return "Login needed (no role rule found)."
    return "Login rule not found in the code."


def describe_endpoint(api: dict[str, Any], flow: dict[str, Any] | None) -> str:
    """One sentence for what the endpoint does, then who may call it and what it touches."""
    verb = ACTION.get(api.get("crud_op", ""), METHOD_ACTION.get(api.get("method", ""), "Calls"))
    handler = api.get("handler") or "its handler"
    what = f"{verb} data, handled by {handler}."
    tables = (flow or {}).get("tables") or []
    touches = (f" Uses table {', '.join(tables)}." if len(tables) == 1 else
               f" Uses tables {', '.join(tables)}." if tables else " No table access was found.")
    return f"{what}{touches} {_access(api)}"


def _callers(api: dict[str, Any], flow: dict[str, Any] | None) -> str:
    """The screens that call the endpoint. A service file that wraps the call is named only when no screen is found."""
    pages = [p.split("/")[-1].rsplit(".", 1)[0] for p in (flow or {}).get("pages", [])]
    if pages:
        return ", ".join(sorted(set(pages)))
    services = [c.split("/")[-1] for c in api.get("consumers", [])]
    return ("called from " + ", ".join(sorted(set(services)))) if services else "no calling screen found"


def module_purpose(module_name: str, apis: list[dict[str, Any]]) -> str:
    """A purpose built only from the module's own endpoints. Repository documentation is not used here, because a
    README often describes the whole application and would be repeated for every module."""
    if not apis:
        return f"A business area named {module_name}; the code gives no endpoints for it, so its purpose is not described."
    word_for = {"Create": "create", "Read": "read", "Update": "update", "Delete": "delete"}
    verbs = sorted({word_for.get(a.get("crud_op", ""), "") for a in apis} - {""})
    actions = ", ".join(verbs) if verbs else "use"
    return f"Lets users {actions} {module_name.lower()} records through {len(apis)} endpoint(s)."


def endpoints_for_module(rec: dict[str, Any], flows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Each endpoint of a module with its plain-language description and the screens that call it."""
    by_key = {(f["method"], f["path"]): f for f in flows}
    rows = []
    for api in rec.get("apis", []):
        flow = by_key.get((api["method"], api["path"]))
        rows.append({
            "endpoint": f"{api['method']} {api['path']}",
            "description": describe_endpoint(api, flow),
            "called_by": _callers(api, flow),
        })
    return rows
