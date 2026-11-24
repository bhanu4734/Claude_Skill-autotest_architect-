"""Plain-language descriptions of endpoints and business areas, for users who do not read the code.

Each sentence is built only from evidence: the HTTP method, the path, the access rule found in the code, and the
tables the flow reads or writes. Nothing is guessed. Where a fact is missing, the sentence says so.
"""
from __future__ import annotations

import re
from typing import Any

from autotest_architect.discovery.common import singular, split_words

# path words that name an action rather than a resource, with the sentence used for them
KNOWN_ACTIONS = {
    "login": "Signs a user in", "signin": "Signs a user in", "logout": "Signs the user out",
    "signout": "Signs the user out", "register": "Registers a new account", "signup": "Registers a new account",
    "refresh": "Renews the login session", "me": "Reads the signed-in user's own details",
    "approve": "Approves", "reject": "Rejects", "cancel": "Cancels", "submit": "Submits", "complete": "Completes",
    "close": "Closes", "activate": "Activates", "deactivate": "Deactivates", "archive": "Archives",
    "publish": "Publishes", "ship": "Ships", "pay": "Pays", "refund": "Refunds", "search": "Searches",
    "export": "Exports", "import": "Imports", "upload": "Uploads", "download": "Downloads",
}
ACCESS_WORDS = {"R": "Reads", "W": "Writes", "R/W": "Reads and writes", "R?": "Reads (one method unclear)", "?": "Uses"}


def _literal_segments(path: str) -> list[str]:
    return [s for s in path.split("/") if s and not s.startswith(("{", ":", "<", "$")) and s.lower() not in ("api", "v1", "v2", "v3")]


def _words(segment: str) -> str:
    return " ".join(split_words(segment))


def _action_phrase(api: dict[str, Any]) -> str:
    """What the endpoint does, in a few words: Lists categories, Reads one category, Signs a user in."""
    method = api.get("method", "")
    path = api.get("path", "")
    literals = _literal_segments(path)
    if not literals:
        return {"GET": "Reads data", "POST": "Sends data", "PUT": "Replaces data", "PATCH": "Updates data",
                "DELETE": "Deletes data"}.get(method, "Calls the server")
    resource = _words(literals[0])
    one = singular(resource.split()[-1]) if resource else "record"
    one = " ".join(resource.split()[:-1] + [one]) if resource else one
    last = literals[-1]
    ends_with_id = bool(re.search(r"/[{:<$][^/]*$", path))
    if len(literals) > 1 and not ends_with_id:  # /products/low-stock, /auth/login, /inventory/stock-in
        key = last.lower().replace("-", "").replace("_", "")
        if key in KNOWN_ACTIONS:
            phrase = KNOWN_ACTIONS[key]
            return f"{phrase} a {one}" if " " not in phrase else phrase  # Approves -> Approves a leave request
        action = _words(last)
        if method == "GET":
            return f"Reads {action} for {resource}"
        return f"Runs '{action}' on {resource}"
    if len(literals) > 1 and ends_with_id and method == "GET" and literals[-1] != literals[0]:
        return f"Reads one {one} by {_words(literals[-1])}"  # /products/barcode/{barcode}
    if len(literals) == 1 and literals[0].lower() in KNOWN_ACTIONS:
        return KNOWN_ACTIONS[literals[0].lower()]
    if method == "GET":
        if ends_with_id:
            return f"Reads one {one}"
        return f"Lists {resource}" if resource.endswith("s") else f"Reads the {resource}"
    if method == "POST":
        return f"Creates a {one}" if not ends_with_id else f"Sends data for one {one}"
    if method in ("PUT", "PATCH"):
        return f"Updates a {one}"
    if method == "DELETE":
        return f"Deletes a {one}"
    return f"Calls {resource}"


def access_rule(auth: str, roles: list[str] | None) -> str:
    roles = roles or []
    if auth == "No":
        return "Public: no login is needed."
    if auth == "Yes":
        if roles:
            return "Login needed, role " + " or ".join(roles) + "."
        return "Login needed (any signed-in user)."
    return "Login rule not found in the code."


def _access(api: dict[str, Any]) -> str:
    return access_rule(api.get("auth_required", api.get("auth", "Not evidenced")), api.get("roles"))


def table_use(flow: dict[str, Any] | None) -> str:
    """Reads users / Writes products / Reads and writes sales_orders, from the repository methods of the flow."""
    tables = (flow or {}).get("tables") or []
    if not tables:
        return "No table access was found."
    from autotest_architect.architecture.diagram_generator import table_access
    by_kind: dict[str, list[str]] = {}
    for table, kind in sorted(table_access(flow).items()):
        by_kind.setdefault(kind, []).append(table)
    order = ["R", "W", "R/W", "R?", "?"]
    parts = [f"{ACCESS_WORDS.get(k, 'Uses')} {', '.join(by_kind[k])}" for k in order if k in by_kind]
    text = "; ".join(parts)
    return text[0].upper() + text[1:].replace("; Reads", "; reads").replace("; Writes", "; writes").replace("; Uses", "; uses") + "."


def describe_endpoint(api: dict[str, Any], flow: dict[str, Any] | None) -> str:
    """One sentence for what the endpoint does, what it touches and who may call it."""
    return f"{_action_phrase(api)}. {table_use(flow)} {_access(api)}"


def _callers(api: dict[str, Any], flow: dict[str, Any] | None) -> str:
    """The screens that call the endpoint. A service file that wraps the call is named only when no screen is found."""
    pages = [p.split("/")[-1].rsplit(".", 1)[0] for p in (flow or {}).get("pages", [])]
    if pages:
        return ", ".join(sorted(set(pages)))
    if (flow or {}).get("automatic"):
        return "the API client, automatically (an interceptor, for example when a token expires)"
    services = [c.split("/")[-1] for c in api.get("consumers", [])]
    return ("called from " + ", ".join(sorted(set(services)))) if services else "no calling screen found"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def module_purpose(module_name: str, apis: list[dict[str, Any]], used: list[dict[str, Any]] | None = None,
                   screens: list[str] | None = None) -> str:
    """A purpose built only from the area's own endpoints, or, for a screen-only area, from the requests its screens
    send to other areas. Repository documentation is not used, because a README describes the whole application."""
    if apis:
        phrases: list[str] = []
        for api in apis:
            phrase = _action_phrase(api)
            if phrase not in phrases:
                phrases.append(phrase)
        shown = phrases[:4]
        text = "; ".join(p[0].lower() + p[1:] for p in shown)
        more = f" and {len(phrases) - 4} more" if len(phrases) > 4 else ""
        return f"{text[0].upper()}{text[1:]}{more}. {_plural(len(apis), 'endpoint')}."
    if used:
        calls = sorted({f"{f['method']} {f['path']}" for f in used})
        owners = sorted({f.get("module_name", "") for f in used} - {""})
        where = f" ({', '.join(owners)})" if owners else ""
        screen_text = f"Screen {', '.join(screens)}" if screens else "A screen"
        return (f"{screen_text} with no endpoint of its own. It uses {_plural(len(calls), 'request')} of other "
                f"areas{where}: {', '.join(calls[:4])}{' and more' if len(calls) > 4 else ''}.")
    if screens:
        return f"Screen {', '.join(screens)}. It sends no request to the server that the analysis could find."
    return f"{module_name}: the code gives no endpoint or screen for it, so its purpose is not described."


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


def screens_of(rec: dict[str, Any]) -> list[str]:
    """The real routes of an area's screens (/products), without file names."""
    out: list[str] = []
    for feature in rec.get("features", []):
        if feature.get("kind") == "Screen":
            route = feature["name"].split(" screen ")[-1]
            if route.startswith("/") and route not in out:
                out.append(route)
    return out


def page_files(module, evidence=None) -> set[str]:
    """The files that are this area's screens: the components its routes render (the /low-stock route renders
    LowStock.jsx, wherever that file sits) and files recognised as its pages. A file that only shows a Logout
    button is not one of its screens."""
    if evidence is None:
        return set(module.source_files)
    components = {e.data.get("component") for e in evidence
                  if e.kind == "route" and e.module_key == module.key and e.data.get("component")}
    files = {e.file for e in evidence if e.kind == "page" and e.module_key == module.key}
    if components:
        files |= {e.file for e in evidence if e.file.rsplit("/", 1)[-1].rsplit(".", 1)[0] in components
                  and not e.file.endswith((".java", ".kt", ".cs", ".py", ".go"))}
    return files


def used_flows(module, flows: list[dict[str, Any]], names: dict[str, str] | None = None,
               evidence=None) -> list[dict[str, Any]]:
    """Request paths of other areas that this area's screens send (a Reports screen reading /dashboard)."""
    files = page_files(module, evidence)
    names = names or {}
    return [dict(f, module_name=names.get(f["module"], f["module"])) for f in flows
            if f["module"] != module.key and files & set(f.get("pages", []))]


def area_purpose(module, rec: dict[str, Any], flows: list[dict[str, Any]], names: dict[str, str] | None = None,
                 evidence=None) -> str:
    return module_purpose(module.name, rec.get("apis", []), used_flows(module, flows, names, evidence), screens_of(rec))


def access_summary(apis: list[dict[str, Any]]) -> str:
    """Who may use an area, in one line: the same rule once, or reading and changing separately when they differ."""
    if not apis:
        return "no endpoint, so no access rule applies."
    def rules(items):
        out: list[str] = []
        for api in items:
            rule = access_rule(api.get("auth_required", "Not evidenced"), api.get("roles")).rstrip(".")
            if rule not in out:
                out.append(rule)
        return out
    reading = rules([a for a in apis if a.get("method") == "GET"])
    changing = rules([a for a in apis if a.get("method") != "GET"])
    if not reading or not changing or reading == changing:
        return "; ".join(reading or changing) + "."
    lower = lambda items: "; ".join(r[0].lower() + r[1:] for r in items)
    return f"Reading: {lower(reading)}. Changing: {lower(changing)}."


def clean_rules(rec: dict[str, Any]) -> list[str]:
    """Rule messages as sentences. A fragment of one word (a message built from variables, such as "Category") is not
    a rule a reader can check, so it is left out here; the workbook keeps every rule with its source line."""
    out: list[str] = []
    for rule in rec.get("rules", []):
        text = (rule.get("text", "") or "").strip().rstrip(":. ").strip()
        if len(text.split()) >= 2 and text not in out:
            out.append(text)
    return out
