"""Frontend discovery: routes/screens, navigation, forms, input fields and constraints, buttons,
client-side API calls, relative imports and role checks.

Supports HTML, Vue templates, React/JSX/TSX, Angular (TypeScript and templates) and plain JavaScript.
Parsing is regex-based and every item carries its file and line so the reviewer can verify it.
"""
from __future__ import annotations

import posixpath
import re
from pathlib import Path
from urllib.parse import urlparse

from autotest_architect.discovery.common import (split_words,
    Evidence, chain_from_file, chain_from_name, chain_from_path, clean_label, import_resolves_to, line_at, read_text,
    strip_placeholders,
)
from autotest_architect.discovery.repository_discovery import ProjectInventory
from autotest_architect.discovery.dart_discovery import collect_base_urls, scan_dart
from autotest_architect.logger import get_logger

log = get_logger("frontend")

FRONTEND_LANGUAGES = frozenset({"HTML", "Vue", "TypeScript", "JavaScript"})

ROUTING_HINT = re.compile(r"\b(Route|routes|router|RouterModule|createBrowserRouter|createRouter|useRoutes)\b")
ROUTE_PATH_RE = re.compile(r"""\bpath\s*[:=]\s*\{?\s*["'`]([^"'`\s]{0,160})["'`]""")
ROUTE_WRAPPER = re.compile(r"(?:Route|Guard|Layout|Provider|Boundary|Suspense|Wrapper)$|^(?:Require|Protected|Private|Authenticated|WithAuth)\w*")
# component: lazy import (group 1 = module path), JSX element (group 2) or a bare identifier (group 3)
COMPONENT_RE = re.compile(
    r"""(?:component|element)\s*[:=]\s*\{?\s*(?:\(\)\s*=>\s*import\(\s*['"`]([^'"`]+)['"`]|<\s*([A-Z]\w*)|([A-Z]\w*))""")
NAV_RE = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["'](/[^"'#?\s]*)["'][^>]*>(.*?)</a>""", re.S | re.I)
ROUTER_LINK_RE = re.compile(r"""(?:\brouterLink|:to|(?<![\w-])to)\s*=\s*["'](/?[^"'\s]+)["'][^>]*>(.*?)</""", re.S)
# a route guard wraps the page: <PrivateRoute>, <RequireAuth>, <StaffRoute>; Public/Guest guards mean no sign-in
GUARD_NAME = re.compile(r"(Private|Protected|Require|Auth|Guard|Staff|Admin|Customer|Role|Secure|Public|Guest|Anonymous)",
                        re.I)
# markup that only a screen has: closing tags, or tags with attributes (TypeScript generics such as Promise<void> are not)
UI_MARKUP = re.compile(r"</[A-Za-z][\w.:-]*>|<[A-Za-z][\w.:-]*\s+[@:\w.-]+=|<[A-Z]\w*\s*/>|\btemplate\s*:\s*[`'\"]")
FORM_RE = re.compile(r"<form\b([^>]*)>", re.I)
FIELD_TAG_RE = re.compile(
    r"<(input|select|textarea|TextField|TextArea|Select|Input|InputNumber|InputText|DatePicker|Autocomplete|"
    r"Checkbox|RadioGroup|mat-select|p-dropdown|p-inputNumber|p-calendar|el-input|el-select|v-text-field|v-select|"
    r"b-form-input|ion-input|ion-select)\b((?:[^>\"']|\"[^\"]*\"|'[^']*'|\{[^}]*\})*)>",
    re.I | re.S)
ATTR_RE = re.compile(r"""([:@#\[\]\w\-\.\(\)]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|\{([^}]*)\}|([^\s"'>]+)))?""")
BUTTON_RE = re.compile(r"<(button|Button|v-btn|el-button|mat-button|mat-raised-button|b-button)\b([^>]*)>(.*?)</\1>", re.S | re.I)
SUBMIT_INPUT_RE = re.compile(r"""<input\b[^>]*type\s*=\s*["']submit["'][^>]*>""", re.I)
API_CALL_RES = [
    # fetch('/x'), fetch(`${BASE}/x`), fetch(API_URL + '/x', { method: 'POST' })
    re.compile(r"""\bfetch\(\s*(?:[\w.]+\s*\+\s*)?[`'"]([^`'"]+)[`'"](?:[^{)]*,\s*\{[^}]*?method\s*:\s*['"`](\w+)['"`])?""", re.S),
    re.compile(r"""\baxios\.(get|post|put|patch|delete)\(\s*(?:[\w.]+\s*\+\s*)?[`'"]([^`'"]+)[`'"]"""),
    # any client object: api, http, client, apiClient, axiosInstance, request, $http, this.httpClient
    re.compile(r"""(?<![\w$])(?:this\.)?(\$?\w*(?:[Hh]ttp|[Cc]lient|[Aa]pi|API|[Aa]xios|[Rr]equest|[Ii]nstance|[Ss]ervice)\w*)"""
               r"""\.(get|post|put|patch|delete)(?:<[^>()]*>)?\(\s*(?:[\w.]+\s*\+\s*)?[`'"]([^`'"]+)[`'"]"""),
    # axios({ method: 'post', url: '/x' }) and axios.request({ url: '/x', method: 'post' })
    re.compile(r"""\baxios(?:\.request)?\(\s*\{([^{}]*)\}"""),
]
NOT_CLIENTS = re.compile(r"^(?:\w*router\w*|app|server|express|fastify|routes?|map|params|searchParams|headers|cache|"
                         r"localStorage|sessionStorage|formData|form|res)$", re.I)
IMPORT_RE = re.compile(r"""(?:from\s+|import\s*\(\s*|require\(\s*)['"](\.{1,2}/[^'"]+)['"]""")
ROLE_RES = [
    re.compile(r"""hasRole\(\s*['"](\w+)['"]"""),
    re.compile(r"""\brole(?:s)?\s*(?:===|==|!==|!=)\s*['"](\w+)['"]"""),
    re.compile(r"""\brole(?:s)?\.includes\(\s*['"](\w+)['"]"""),
    re.compile(r"""\brole\s*:\s*['"](ROLE_\w+|admin|manager|user|viewer|employee|customer|owner)['"]"""),
]
VALIDATOR_GROUP_RE = re.compile(r"""(\w+)\s*:\s*\[\s*(?:['"`][^'"`]*['"`]|null|\w+|\{[^}]*\})?\s*,\s*\[([^\]]*)\]""")
ACTION_KEYWORDS = {
    "create": ("create", "add", "new", "register", "sign up", "submit"),
    "update": ("save", "update", "edit", "confirm"),
    "delete": ("delete", "remove", "destroy"),
    "approve": ("approve", "accept"),
    "reject": ("reject", "decline", "deny"),
    "search": ("search", "filter", "find"),
    "export": ("export", "download", "print"),
    "login": ("login", "log in", "sign in"),
    "logout": ("logout", "log out", "sign out"),
    "cancel": ("cancel", "close", "back"),
}
FRONTEND_IGNORE_PATH = re.compile(r"(\.(js|css|png|jpg|svg|ico|woff2?)$|^/(assets|static|public)/)", re.I)


def _action_type(label: str) -> str:
    lowered = label.lower()
    for action, words in ACTION_KEYWORDS.items():
        if any(word in lowered for word in words):
            return action
    return "other"


def _attrs(attr_text: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in ATTR_RE.finditer(attr_text):
        name = match.group(1)
        value = next((g for g in match.groups()[1:] if g is not None), "")
        attrs[name.lower()] = value
    return attrs


def _to_number(value: str) -> int | float | None:
    value = value.strip()
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    return None


def _required_state(attrs: dict[str, str]) -> str:
    keys = set(attrs)
    if "required" in keys or "aria-required" in keys or "[required]" in keys or ":required" in keys \
            or "[attr.required]" in keys or "v-bind:required" in keys:
        for key in ("required", "aria-required", "[required]", ":required", "[attr.required]", "v-bind:required"):
            if key in keys and attrs[key].lower() in ("", "true", "required", "true ", "1"):
                return "Yes"
        if "required" in keys and attrs["required"].lower() in ("false",):
            return "No"
        return "Yes"
    return "No"


def _label_for(text: str, pos: int, field_id: str, placeholder: str, aria: str, name: str) -> str:
    if field_id:
        match = re.search(rf"<label[^>]*\bfor\s*=\s*[\"']{re.escape(field_id)}[\"'][^>]*>(.*?)</label>", text, re.S | re.I)
        if match:
            return clean_label(match.group(1))
    before = text[max(0, pos - 300):pos]
    label_matches = re.findall(r"<label[^>]*>(.*?)</label>", before, re.S | re.I)
    if label_matches and "</label>" not in before[before.rfind("<label"):]:
        candidate = clean_label(label_matches[-1])
        if candidate:
            return candidate
    return aria or placeholder or name


def _opening_tag_end(text: str, position: int) -> tuple[int, bool]:
    """Where the JSX opening tag that started before position ends, skipping attribute values ({...} and quoted
    strings, which may hold JSX of their own), and whether the tag closes itself (<Guard />, no children)."""
    depth, quote, index = 0, "", position
    while index < len(text):
        char = text[index]
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'`":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            if depth == 0:
                return index, True  # the element={...} expression ended: the tag was cut off, treat it as childless
            depth -= 1
        elif depth == 0 and char == ">":
            return index + 1, text[index - 1] == "/"
        index += 1
    return len(text), True


def _scan_routes(rel: str, text: str, out: list[Evidence]) -> None:
    if not ROUTING_HINT.search(text):
        return
    matches = list(ROUTE_PATH_RE.finditer(text))
    for index, match in enumerate(matches):
        path = match.group(1)
        if not path or path.startswith(("http", "//")) or "/" not in path and not path[:1].isalpha():
            continue
        if path.startswith("*") or ("." in path and "/" not in path):
            continue
        window_end = matches[index + 1].start() if index + 1 < len(matches) else min(len(text), match.end() + 260)
        window = text[match.end():min(window_end, match.end() + 260)]
        component = ""
        guards: list[str] = []
        comp = COMPONENT_RE.search(window)
        if comp:
            if comp.group(1):  # ./views/InvoiceList.vue -> InvoiceList
                component = Path(comp.group(1)).stem
            else:
                component = comp.group(2) or comp.group(3) or ""
                # element={<PublicRoute><Login /></PublicRoute>}: the guard wraps the page; the page is inside it
                position = comp.end()
                while comp.group(2) and ROUTE_WRAPPER.search(component):
                    # the page is a child of the wrapper, never JSX inside one of its attributes:
                    # <Suspense fallback={<Spinner />}><Orders /></Suspense> wraps Orders, not Spinner
                    position, self_closing = _opening_tag_end(window, position)
                    if self_closing:
                        break
                    inner = re.compile(r"<\s*([A-Z]\w*)").search(window, position)
                    if not inner or "}" in window[position:inner.start()]:
                        break
                    if GUARD_NAME.search(component) and not re.search(r"Layout|Provider|Boundary|Suspense", component):
                        guards.append(component)
                    component, position = inner.group(1), inner.end()
        # Angular and Vue declare guards next to the route: canActivate: [AuthGuard], meta: { requiresAuth: true }
        declared = re.search(r"canActivate\s*:\s*\[\s*(\w+)|beforeEnter\s*:\s*(\w+)|meta\s*:\s*\{[^}]*requiresAuth\s*:\s*true",
                             window[:200])
        if declared:
            guards.append(declared.group(1) or declared.group(2) or "requiresAuth")
        chain = chain_from_path(path) or chain_from_file(rel)
        out.append(Evidence("route", rel, line_at(text, match.start()), chain,
                            {"path": path if path.startswith("/") else "/" + path, "component": component,
                             "guard": guards[0] if guards else ""}))


def _scan_navigation(rel: str, text: str, out: list[Evidence]) -> None:
    for regex in (NAV_RE, ROUTER_LINK_RE):
        for match in regex.finditer(text):
            path, label = match.group(1), clean_label(match.group(2))
            if not label or len(label) > 80 or FRONTEND_IGNORE_PATH.search(path):
                continue
            if not path.startswith("/"):
                path = "/" + path
            out.append(Evidence("nav", rel, line_at(text, match.start()), chain_from_path(path),
                                {"path": path, "label": label}))


def _scan_forms_and_fields(rel: str, text: str, out: list[Evidence]) -> None:
    stem = Path(rel).stem
    forms: list[tuple[int, str, str]] = []  # (position, form name, action path)
    for match in FORM_RE.finditer(text):
        attrs = _attrs(match.group(1))
        forms.append((match.start(),
                      attrs.get("id") or attrs.get("name") or attrs.get("formgroup") or f"{stem} form",
                      attrs.get("action", "")))
    for match in FIELD_TAG_RE.finditer(text):
        tag = match.group(1).lower()
        attrs = _attrs(match.group(2))
        vmodel = next((v for k, v in attrs.items() if k.startswith("v-model")), "")  # v-model.number is also v-model
        name = attrs.get("name") or attrs.get("formcontrolname") or vmodel or \
            attrs.get("ngmodel") or attrs.get("[(ngmodel)]") or attrs.get("id") or ""
        name = re.sub(r"[\[\]()\"']", "", name).split(".")[-1].strip()
        if not name:
            continue
        html_type = (attrs.get("type") or "").lower()
        if not html_type:
            html_type = {"select": "select", "textarea": "textarea", "textfield": "text", "inputnumber": "number",
                         "datepicker": "date", "checkbox": "checkbox", "radiogroup": "radio",
                         "autocomplete": "select", "mat-select": "select", "p-dropdown": "select",
                         "p-inputnumber": "number", "p-calendar": "date", "el-select": "select",
                         "v-select": "select"}.get(tag, "text")
        if html_type == "submit":
            continue
        field_id = attrs.get("id", "")
        label = _label_for(text, match.start(), field_id, attrs.get("placeholder", ""), attrs.get("aria-label", ""), name)
        owner = next(((fname, action) for fpos, fname, action in reversed(forms) if fpos < match.start()), None)
        form_name, form_action = owner if owner else (f"{stem} form", "")
        # a form belongs to the resource it submits to: <form action="/api/orders"> -> order
        field_chain = chain_from_path(form_action) if form_action.startswith("/") else []
        max_len = _to_number(attrs.get("maxlength", "")) if "maxlength" in attrs else None
        min_len = _to_number(attrs.get("minlength", "")) if "minlength" in attrs else None
        min_v = _to_number(attrs.get("min", "")) if "min" in attrs else None
        max_v = _to_number(attrs.get("max", "")) if "max" in attrs else None
        pattern = attrs.get("pattern", "")
        required = _required_state(attrs)
        out.append(Evidence("field", rel, line_at(text, match.start()), field_chain or chain_from_file(rel), {
            "form": form_name, "name": name, "label": label, "html_type": html_type, "tag": tag,
            "required": required,
            "max_length": max_len if isinstance(max_len, int) else None,
            "min_length": min_len if isinstance(min_len, int) else None,
            "min_value": float(min_v) if min_v is not None else None,
            "max_value": float(max_v) if max_v is not None else None,
            "pattern": pattern, "source": "Frontend form",
        }))


def _scan_reactive_validators(rel: str, text: str, out: list[Evidence]) -> None:
    if "Validators." not in text:
        return
    for match in VALIDATOR_GROUP_RE.finditer(text):
        name, body = match.group(1), match.group(2)
        if "Validators." not in body:
            continue
        max_len = re.search(r"maxLength\(\s*(\d+)\s*\)", body)
        min_len = re.search(r"minLength\(\s*(\d+)\s*\)", body)
        min_v = re.search(r"Validators\.min\(\s*(-?\d+(?:\.\d+)?)\s*\)", body)
        max_v = re.search(r"Validators\.max\(\s*(-?\d+(?:\.\d+)?)\s*\)", body)
        pattern = re.search(r"Validators\.pattern\(\s*(/[^/]+/\w*|['\"][^'\"]+['\"])", body)
        html_type = "email" if "Validators.email" in body else "text"
        out.append(Evidence("field", rel, line_at(text, match.start()), chain_from_file(rel), {
            "form": f"{Path(rel).stem} reactive form", "name": name, "label": name, "html_type": html_type,
            "tag": "formcontrol", "required": "Yes" if "Validators.required" in body else "No",
            "max_length": int(max_len.group(1)) if max_len else None,
            "min_length": int(min_len.group(1)) if min_len else None,
            "min_value": float(min_v.group(1)) if min_v else None,
            "max_value": float(max_v.group(1)) if max_v else None,
            "pattern": pattern.group(1) if pattern else "", "source": "Frontend form",
        }))


def _scan_buttons(rel: str, text: str, out: list[Evidence]) -> None:
    for match in BUTTON_RE.finditer(text):
        label = clean_label(match.group(3))
        if not label:
            label = _attrs(match.group(2)).get("aria-label", "")
        if not label or len(label) > 80:
            continue
        out.append(Evidence("action", rel, line_at(text, match.start()), chain_from_file(rel),
                            {"label": label, "action_type": _action_type(label), "element": match.group(1)}))
    for match in SUBMIT_INPUT_RE.finditer(text):
        label = _attrs(match.group(0)[len("<input"):]).get("value", "Submit")
        out.append(Evidence("action", rel, line_at(text, match.start()), chain_from_file(rel),
                            {"label": label, "action_type": _action_type(label), "element": "input[type=submit]"}))


def _scan_api_calls(rel: str, text: str, out: list[Evidence]) -> None:
    for index, regex in enumerate(API_CALL_RES):
        for match in regex.finditer(text):
            receiver = ""
            if index == 0:
                raw = match.group(1)
                method = (match.group(2) or "GET").upper()
            elif index == 1:
                method = match.group(1).upper()
                raw = match.group(2)
            elif index == 2:
                receiver = match.group(1)
                if NOT_CLIENTS.match(receiver.lstrip("$")):
                    continue  # router.get('/x', handler) is a server route; map.get('x') is not a call
                method = match.group(2).upper()
                raw = match.group(3)
            else:
                url = re.search(r"\burl\s*:\s*(?:[\w.]+\s*\+\s*)?[`'\"]([^`'\"]+)[`'\"]", match.group(1))
                verb = re.search(r"\bmethod\s*:\s*[`'\"](\w+)[`'\"]", match.group(1))
                if not url:
                    continue
                raw, method = url.group(1), (verb.group(1) if verb else "GET").upper()
            # `/products/${id}` keeps the id as a parameter, so it matches GET /products/{id} and not GET /products;
            # a leading `${API_BASE}` is the base address and is removed
            cleaned = strip_placeholders(re.sub(r"(?<=/)\$\{[^}]*\}", "{param}", raw))
            if "://" in cleaned:
                cleaned = urlparse(cleaned).path
            if not cleaned or "/" not in cleaned or FRONTEND_IGNORE_PATH.search(cleaned):
                continue
            path = cleaned[cleaned.index("/"):].split("?")[0]
            if path.startswith("/assets") or len(path) > 200:
                continue
            if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                continue
            client = "fetch" if index == 0 else ("http client" if index == 2 else "axios")
            exports = EXPORT_NAME.findall(text[:match.start()])
            out.append(Evidence("api_call", rel, line_at(text, match.start()), chain_from_path(path),
                                {"method": method, "path": path, "client": client, "receiver": receiver,
                                 "owner": exports[-1] if exports else "",  # the exported service object
                                 "member": _wrapping_member(text, match.start()),
                                 # inside an interceptor: sent by the client itself (token refresh), not by a page
                                 "automatic": bool(re.search(r"interceptors\.(?:request|response)\.use",
                                                             text[max(0, match.start() - 1500):match.start()]))
                                 and not _wrapping_member(text, match.start())}))


MEMBER_ARROW = re.compile(r"(\w+)\s*[:=]\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>")
MEMBER_FUNCTION = re.compile(r"(?:async\s+)?(?:function\s+)?(\w+)\s*\([^)]*\)\s*\{")
NOT_MEMBERS = frozenset({"if", "for", "while", "switch", "catch", "function", "return", "then"})


def _wrapping_member(text: str, pos: int) -> str:
    """The function or property that holds a client call, on the same or the previous line:
    `login: (data) => api.post('/auth/login', data)` gives "login". Empty when it cannot be told."""
    start = text.rfind("\n", 0, pos)
    before = text.rfind("\n", 0, max(start, 0))
    for prefix in (text[start + 1:pos], text[before + 1:pos]):
        for regex in (MEMBER_ARROW, MEMBER_FUNCTION):
            names = [m for m in regex.findall(prefix) if m not in NOT_MEMBERS]
            if names:
                return names[-1]
    return ""


AXIOS_CREATE = re.compile(r"axios\.create\(\s*\{[^}]*?baseURL\s*:\s*([^,}\n]+)", re.S)
STRING_CONSTANT = re.compile(r"(?:const|let|var)\s+(\w+)\s*=\s*['\"`]([^'\"`]*)['\"`]")


def _instance_base(text: str) -> str | None:
    """Base URL of an axios instance defined in this file: axios.create({ baseURL: API_BASE_URL })."""
    match = AXIOS_CREATE.search(text)
    if not match:
        return None
    value = match.group(1).strip()
    if value[:1] in ("'", '"', "`"):
        return value.strip("'\"`")
    return dict(STRING_CONSTANT.findall(text)).get(value)


def _apply_base_urls(evidence: list[Evidence], bases: dict[str, str]) -> None:
    """A call such as api.post('/auth/login') is served under the base URL of the api instance it imports
    (services/index.js imports ./api, which sets baseURL '/api'). The full path is what the server receives."""
    imports_by_file: dict[str, list[str]] = {}
    for item in evidence:
        if item.kind == "import":
            imports_by_file.setdefault(item.file, []).append(item.data["target"])
    for item in evidence:
        if item.kind != "api_call" or not item.data.get("receiver") or not item.data["path"].startswith("/"):
            continue  # fetch() and axios.get() do not use an instance's base URL
        instance_file = item.file if item.file in bases else next(
            (f for target in imports_by_file.get(item.file, []) for f in bases if import_resolves_to(target, f)), None)
        if instance_file is None:
            continue
        raw = bases[instance_file]
        base = (urlparse(raw).path if "://" in raw else raw).rstrip("/")  # http://localhost:8080/api -> /api
        if base and base.startswith("/") and not item.data["path"].startswith(base + "/"):
            item.data["path"] = base + item.data["path"]
            item.data["base_url"] = base
            item.chain = chain_from_path(item.data["path"])


EXPORT_NAME = re.compile(r"export\s+(?:default\s+)?(?:async\s+)?(?:const|let|var|function|class)\s+(\w+)")
IMPORT_CLAUSE = re.compile(r"import\s+([^;]*?)\s*$")


def _imported_names(clause: str) -> list[str]:
    """Names a clause brings in: 'api' -> [api]; '{ a, b as c }' -> [a, c]; '* as s' -> [*]."""
    names = []
    for part in re.split(r"[,{}]", clause):
        part = part.strip()
        if part.startswith("*"):
            names.append("*")
        elif part:
            names.append(part.split(" as ")[-1].split()[-1])
    return names


def _scan_imports(rel: str, text: str, out: list[Evidence]) -> None:
    base = posixpath.dirname(rel)
    for match in IMPORT_RE.finditer(text):
        target = posixpath.normpath(posixpath.join(base, match.group(1)))
        if target.startswith(".."):
            continue
        clause = IMPORT_CLAUSE.search(text[:match.start()])
        names = _imported_names(clause.group(1)) if clause else []
        out.append(Evidence("import", rel, line_at(text, match.start()), chain_from_file(target),
                            {"target": target, "names": names}))


def _scan_roles(rel: str, text: str, out: list[Evidence]) -> None:
    seen: set[str] = set()
    for regex in ROLE_RES:
        for match in regex.finditer(text):
            name = match.group(1)
            if name in seen:
                continue
            seen.add(name)
            out.append(Evidence("role", rel, line_at(text, match.start()), chain_from_file(rel), {"name": name}))


# a button alone is not a page; a page needs a form field or a call to the server
PAGE_KINDS = frozenset({"field", "api_call"})


APP_SHELL_KEY = "app_shell"


def _project_key(root: Path) -> str:
    """Module key for pages whose file name says nothing about the business area (index.html, App.jsx). It is named
    'Application shell', not after the folder: the folder name is not a business area."""
    return APP_SHELL_KEY


COMPONENT_DEF = re.compile(
    r"export\s+(?:default\s+)?function\s+([A-Z]\w*)\s*\(\s*\{([^}]*)\}"
    r"|export\s+const\s+([A-Z]\w*)\s*=\s*\(\s*\{([^}]*)\}\s*\)\s*=>")


def _scan_components(rel: str, text: str, project_key: str, evidence: list[Evidence]) -> None:
    """An exported component that receives props is a unit of the interface: its props are what a test checks."""
    for match in COMPONENT_DEF.finditer(text):
        name = match.group(1) or match.group(3)
        raw_props = match.group(2) if match.group(1) else match.group(4)
        props = [p.split("=")[0].split(":")[0].strip() for p in raw_props.split(",") if p.strip()]
        if not props:
            continue
        evidence.append(Evidence("page", rel, line_at(text, match.start()), chain_from_file(rel) or [project_key], {
            "name": name, "reason": f"UI component receiving props {', '.join(props)}", "props": props}))


def _anchor_page(project_key: str, rel: str, items: list[Evidence], evidence: list[Evidence], text: str = "") -> None:
    """A file with user-facing evidence (form fields, actions or API calls) is a page. It anchors a module even when no
    route is declared, so a frontend without a router (plain HTML, a single component tree) still gets modules and tests.
    A file with API calls but no screen markup (services/api.js) is the client the pages use, not a page."""
    own = [e for e in items if e.file == rel]
    if not any(e.kind in PAGE_KINDS for e in own):
        return
    has_markup = rel.endswith((".html", ".htm", ".vue")) or bool(UI_MARKUP.search(text)) if text else True
    if not has_markup and not any(e.kind == "field" for e in own):
        return
    page_chain = chain_from_file(rel) or next((e.chain for e in own if e.kind in PAGE_KINDS and e.chain), None) or [project_key]
    if not any(e.kind == "route" for e in own):
        evidence.append(Evidence("page", rel, 1, page_chain, {
            "name": Path(rel).stem, "reason": "form fields, actions or API calls, with no declared route"}))
    for e in own:
        if not e.chain:
            e.chain = page_chain


def scan_frontend(root: Path, inventory: ProjectInventory, max_bytes: int,
                  limitations: list[str]) -> tuple[list[Evidence], list[str]]:
    """Return frontend evidence and the list of repository files that were inspected."""
    evidence: list[Evidence] = []
    inspected: list[str] = []
    bases: dict[str, str] = {}
    dart_bases = collect_base_urls(root, inventory, max_bytes)
    project_key = _project_key(root)
    for source in inventory.files:
        if source.category != "source":
            continue
        if source.language == "Dart":
            text = read_text(root / source.rel, max_bytes)
            if text is not None:
                inspected.append(source.rel)
                try:
                    scan_dart(source.rel, text, dart_bases, evidence)
                except Exception as exc:  # one unusual file must not stop the rest of the project
                    log.exception("Dart analysis failed for %s", source.rel)
                    limitations.append(f"Could not analyse {source.rel} ({type(exc).__name__}: {exc}); its evidence is missing.")
            continue
        if source.language not in FRONTEND_LANGUAGES:
            continue
        if source.rel.endswith(".d.ts"):
            continue
        text = read_text(root / source.rel, max_bytes)
        if text is None:
            continue
        inspected.append(source.rel)
        before = len(evidence)
        base = _instance_base(text)
        if base is not None:
            bases[source.rel] = base
        try:
            _scan_routes(source.rel, text, evidence)
            _scan_navigation(source.rel, text, evidence)
            _scan_forms_and_fields(source.rel, text, evidence)
            _scan_reactive_validators(source.rel, text, evidence)
            _scan_buttons(source.rel, text, evidence)
            _scan_api_calls(source.rel, text, evidence)
            _scan_imports(source.rel, text, evidence)
            _scan_roles(source.rel, text, evidence)
            _scan_components(source.rel, text, project_key, evidence)
        except Exception as exc:  # one unusual file must not stop the analysis of the rest of the project
            log.exception("Frontend analysis failed for %s", source.rel)
            limitations.append(f"Could not analyse {source.rel} ({type(exc).__name__}: {exc}); its evidence is missing.")
        _anchor_page(project_key, source.rel, evidence[before:], evidence, text)
        if len(evidence) > before:
            log.debug("%s: %d frontend evidence items", source.rel, len(evidence) - before)
    _apply_base_urls(evidence, bases)
    log.info("Frontend discovery: %d files inspected, %d evidence items", len(inspected), len(evidence))
    return evidence, inspected
