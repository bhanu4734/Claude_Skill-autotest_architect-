"""Backend discovery: API endpoints, authentication and roles, validation constraints (DTOs and
schemas), services, business-rule candidates and external integrations.

Python is parsed with ``ast`` (Flask, FastAPI, Django urls, DRF routers, pydantic schemas).
JavaScript/TypeScript (Express, NestJS), Java/Kotlin (Spring) and C# (ASP.NET Core) use disciplined
regular expressions. Every item records file and line.
"""
from __future__ import annotations

import ast
import posixpath
import re
from pathlib import Path

from autotest_architect.discovery.common import (
    Evidence, chain_from_file, chain_from_name, chain_from_path, line_at, normalize_token, read_text,
)
from autotest_architect.discovery.database_discovery import collect_dbset_names
from autotest_architect.discovery.go_backend import scan_go
from autotest_architect.discovery.repository_discovery import ProjectInventory
from autotest_architect.logger import get_logger

log = get_logger("backend")

BACKEND_LANGUAGES = frozenset({"Python", "JavaScript", "TypeScript", "Java", "Kotlin", "C#", "Go"})
HTTP_VERBS = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}
CRUD_BY_METHOD = {"GET": "Read", "POST": "Create", "PUT": "Update", "PATCH": "Update", "DELETE": "Delete", "ANY": ""}
AUTH_NAME_RE = re.compile(r"login_required|jwt_required|requires?_?auth|auth_required|token_required|authenticated|"
                          r"get_current_user|verify_token|IsAuthenticated|authenticate|isAuthenticated|verifyToken|"
                          r"requireAuth|authMiddleware|AuthGuard|JwtAuthGuard|PreAuthorize|Secured|RolesAllowed|"
                          r"\[Authorize|@Authorize|passport\.authenticate", re.I)
ROLE_PATTERNS = [
    re.compile(r"""hasRole\(\s*['"](\w+)['"]"""),
    re.compile(r"""hasAuthority\(\s*['"](\w+)['"]"""),
    re.compile(r"""@RolesAllowed\(\s*"(\w+)\""""),
    re.compile(r"""require_role\(\s*['"](\w+)['"]"""),
    re.compile(r"""roles_required\(\s*['"](\w+)['"]"""),
    re.compile(r"""\b(ROLE_[A-Z][A-Z_]{2,})\b"""),
]
# lists of roles: hasAnyRole('A','B'), hasAnyAuthority("A", "B"), [Authorize(Roles = "A,B")], @Roles('a', 'b')
ROLE_LIST_PATTERNS = [
    re.compile(r"""hasAny(?:Role|Authority)\(\s*([^)]*)\)"""),
    re.compile(r"""Authorize\(\s*Roles\s*=\s*"([^"]+)\""""),
    re.compile(r"""@Roles\(\s*([^)]*)\)"""),
    re.compile(r"""@RolesAllowed\(\s*\{([^}]*)\}"""),
]
RULE_PREFIXES = ("validate", "check", "can_", "ensure", "calculate", "is_", "enforce", "must", "verify")
ROUTER_VAR = re.compile(r"^(app|router|routes?|server|r|\w*[Rr]outes?|\w*[Rr]outer)$")  # 'api' is a common HTTP client name, not a router
EXPRESS_SIGNALS = ("express", "@nestjs/", "@Controller(")
SERVICE_SUFFIX = re.compile(r"(Service|Manager|UseCase|Handler|Processor|Validator|Rules?)$")
DTO_SUFFIX = re.compile(r"(Dto|DTO|Request|Form|Command|Input|Payload|Schema|Create|Update|Body|Model)$")
VENDOR_SIGNALS = (
    (r"\bimport\s+stripe\b|from\s+stripe\b|require\(['\"]stripe['\"]\)|\bStripe\b", "Stripe", "Payment gateway"),
    (r"\btwilio\b", "Twilio", "Messaging service"),
    (r"sendgrid", "SendGrid", "Email service"),
    (r"\bboto3\b|aws-sdk|software\.amazon", "AWS", "Cloud services"),
    (r"\bsmtplib\b|nodemailer|JavaMailSender|MailKit|SmtpClient", "SMTP email", "Email service"),
    (r"\bredis\b|ioredis|StackExchange\.Redis", "Redis", "Cache / queue"),
    (r"\bcelery\b|\bBullMQ\b|\bbull\b", "Background job queue", "Background jobs"),
    (r"\bkafka\b|KafkaProducer|KafkaTemplate", "Kafka", "Message broker"),
    (r"\bpika\b|amqplib|RabbitMQ|RabbitTemplate", "RabbitMQ", "Message broker"),
    (r"\belasticsearch\b|Elasticsearch", "Elasticsearch", "Search service"),
)
HTTP_CLIENT_CALL = re.compile(
    r"""(?:requests|httpx|axios|fetch|http|HttpClient|RestTemplate|WebClient|urllib\.request)\.?\w*\(?\s*\.?\s*"""
    r"""(?:get|post|put|patch|delete|request|urlopen|getForObject|postForObject|GetAsync|PostAsync)?\w*\(?\s*"""
    r"""[fF`'"]?(https?://[^'"`\s)]+)""")


def _join(prefix: str, path: str) -> str:
    parts = [p.strip("/") for p in (prefix, path) if p and p.strip("/")]
    return "/" + "/".join(parts)


PARAM_SEGMENT = re.compile(r"^(\{.*\}|:\w+|<.*>|\[.*\])$")


def crud_for(method: str, path: str) -> str:
    """CRUD operation for an endpoint. POST to an action path below a resource (/{id}/approve) is a
    custom action, not a create."""
    segments = [s for s in path.split("/") if s]
    has_param = any(PARAM_SEGMENT.match(s) for s in segments)
    last_is_param = bool(segments) and bool(PARAM_SEGMENT.match(segments[-1]))
    if method == "POST" and has_param and segments and not last_is_param:
        return "Custom action"
    return CRUD_BY_METHOD.get(method, "")


def _endpoint(out: list[Evidence], rel: str, line: int, method: str, path: str, handler: str,
              framework: str, auth: str = "Not evidenced", roles: list[str] | None = None,
              status_code: int | None = None, chain_hint: str = "") -> None:
    chain = chain_from_path(path) or chain_from_file(rel)
    if chain_hint and chain_hint in chain:
        # the controller's resource is the module even when the path has a namespace in front: /api/shop/carts
        chain = [chain_hint] + [token for token in chain if token != chain_hint]
    crud = crud_for(method, path)
    out.append(Evidence("endpoint", rel, line, chain, {
        "method": method, "path": path, "handler": handler, "framework": framework,
        "auth": auth, "roles": sorted(set(roles or [])), "status_code": status_code,
        "crud_op": crud, "chain_hint": chain_hint,
    }))


def _roles_in(text: str) -> list[str]:
    """Role names in access rules, without Spring's ROLE_ prefix (hasRole('ADMIN') and ROLE_ADMIN are one role)."""
    found: list[str] = []
    for pattern in ROLE_PATTERNS:
        found.extend(match.group(1) for match in pattern.finditer(text))
    for pattern in ROLE_LIST_PATTERNS:
        for match in pattern.finditer(text):  # Role.Admin (an enum member) names the role Admin
            found.extend(re.findall(r"(?:\w+\.)?([A-Za-z][\w-]*)", match.group(1)))
    return sorted({re.sub(r"^ROLE_", "", role) for role in found if role not in ("Roles", "value")})


# ----------------------------------------------------------------------------- Python (AST)
def _name_of(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_name_of(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        return _name_of(node.func)
    return ""


def _const_str(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _decorator_auth(expressions: list[ast.expr]) -> tuple[str, list[str]]:
    """Authentication/role evidence from decorators and FastAPI dependency defaults only."""
    dumped = " ".join(ast.dump(d) for d in expressions)
    roles = []
    for expr in expressions:
        if "role" in ast.dump(expr).lower():
            roles.extend(s for s in (_const_str(n) for n in ast.walk(expr)) if s and re.fullmatch(r"[A-Za-z_]+", s))
    if AUTH_NAME_RE.search(dumped):
        return "Yes", roles
    return "Not evidenced", roles


def _scan_python(rel: str, text: str, out: list[Evidence], skipped: list[str],
                 auth_map: dict[str, tuple[str, list[str]]] | None = None,
                 registrations: dict[str, str] | None = None) -> None:
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        skipped.append(f"Python syntax error, file skipped: {rel} (line {exc.lineno})")
        return
    auth_map = auth_map if auth_map is not None else {}
    registrations = registrations if registrations is not None else {}
    for node in ast.walk(tree):  # app.register_blueprint(items_bp, url_prefix="/api/items")
        if isinstance(node, ast.Call) and _name_of(node.func).endswith("register_blueprint") and node.args:
            prefix = next((_const_str(kw.value) for kw in node.keywords if kw.arg == "url_prefix"), None)
            if prefix and _name_of(node.args[0]):
                registrations[_name_of(node.args[0])] = prefix
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.decorator_list:
            found = _decorator_auth(node.decorator_list + list(node.args.defaults))
            if found[0] == "Yes":
                auth_map.setdefault(node.name, found)
    prefixes: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and \
                _name_of(node.value.func) in ("APIRouter", "Blueprint"):
            for kw in node.value.keywords:
                value = _const_str(kw.value)
                if kw.arg in ("prefix", "url_prefix") and value and node.targets and isinstance(node.targets[0], ast.Name):
                    prefixes[node.targets[0].id] = value

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                    continue
                verb = dec.func.attr.lower()
                owner = _name_of(dec.func.value)
                if verb not in HTTP_VERBS and verb not in ("route", "api_route"):
                    continue
                path = _const_str(dec.args[0]) if dec.args else ""
                if path is None:
                    continue
                full = _join(prefixes.get(owner, ""), path)
                methods = [HTTP_VERBS[verb]] if verb in HTTP_VERBS else []
                status_code = None
                for kw in dec.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                        methods = [_const_str(e).upper() for e in kw.value.elts if _const_str(e)]
                    if kw.arg == "status_code" and isinstance(kw.value, ast.Constant):
                        status_code = kw.value.value
                if not methods:
                    methods = ["GET"]
                auth, roles = _decorator_auth(node.decorator_list + list(node.args.defaults))
                framework = "Flask" if verb == "route" else "FastAPI"
                if status_code is None:  # Flask: return body, 201; otherwise both frameworks answer 200
                    returned = [n.value.elts[1].value for n in ast.walk(node) if isinstance(n, ast.Return)
                                and isinstance(n.value, ast.Tuple) and len(n.value.elts) >= 2
                                and isinstance(n.value.elts[1], ast.Constant) and isinstance(n.value.elts[1].value, int)
                                and 200 <= n.value.elts[1].value < 300]
                    status_code = returned[0] if returned else 200
                for method in methods:
                    _endpoint(out, rel, node.lineno, method, full, node.name, framework, auth, roles, status_code)
                    # the owning blueprint lets a url_prefix given at registration time be applied later
                    out[-1].data.update(owner=owner, constructor_prefix=owner in prefixes)

    if rel.endswith("urls.py") or "urlpatterns" in text:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _name_of(node.func) in ("path", "re_path", "url") and node.args:
                route = _const_str(node.args[0])
                if route is None:
                    continue
                view = _name_of(node.args[1]) if len(node.args) > 1 else ""
                if view.startswith("include") or not view:
                    continue
                _endpoint(out, rel, node.lineno, "ANY", "/" + route.lstrip("^").rstrip("$"), view, "Django URLconf")
            if isinstance(node, ast.Call) and _name_of(node.func).endswith("register") and len(node.args) >= 2:
                resource = _const_str(node.args[0])
                viewset = _name_of(node.args[1])
                if resource:
                    _endpoint(out, rel, node.lineno, "ANY", "/" + resource, viewset, "Django REST Framework ViewSet")
                    out[-1].data["crud_op"] = "CRUD"  # a ViewSet exposes create, read, update and delete

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            perms = [n for n in ast.walk(node) if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "permission_classes" for t in n.targets)]
            if SERVICE_SUFFIX.search(node.name):
                out.append(Evidence("service", rel, node.lineno, chain_from_file(rel) or [normalize_token(node.name)],
                                    {"name": node.name}))
            if any(_name_of(b) in ("BaseModel", "BaseSettings") for b in node.bases) or DTO_SUFFIX.search(node.name):
                _python_schema_fields(rel, node, out)
            if perms:
                names = ast.dump(perms[0].value)
                if "IsAuthenticated" in names:
                    auth_map[node.name] = ("Yes", [])
                elif "AllowAny" in names:
                    auth_map[node.name] = ("No", [])
                if "AllowAny" in names:
                    out.append(Evidence("auth", rel, node.lineno, chain_from_file(rel),
                                        {"mechanism": "permission_classes AllowAny", "class": node.name}))
                elif "IsAuthenticated" in names:
                    out.append(Evidence("auth", rel, node.lineno, chain_from_file(rel),
                                        {"mechanism": "permission_classes IsAuthenticated", "class": node.name}))

    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
            message = _const_str(node.exc.args[0])
            if message and 3 <= len(message) <= 200:
                out.append(Evidence("rule", rel, node.lineno, chain_from_file(rel), {
                    "text": message, "kind": "Exception", "exception": _name_of(node.exc.func)}))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(RULE_PREFIXES) \
                and not node.name.startswith("_"):
            doc = ast.get_docstring(node) or ""
            text_value = doc.strip().splitlines()[0] if doc.strip() else node.name.replace("_", " ")
            out.append(Evidence("rule", rel, node.lineno, chain_from_file(rel), {
                "text": text_value, "kind": "Service logic", "function": node.name}))

    _scan_external(rel, text, out)


def _python_schema_fields(rel: str, node: ast.ClassDef, out: list[Evidence]) -> None:
    # the package folder is the module (sales/schemas.py -> sales); the class name is the fallback
    chain = chain_from_file(rel) or chain_from_name(node.name)
    for stmt in node.body:
        if not (isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)):
            continue
        annotation = ast.unparse(stmt.annotation) if hasattr(ast, "unparse") else ""
        constraints: dict = {}
        required = "No" if "Optional" in annotation or "None" in annotation else "Yes"
        value = stmt.value
        if isinstance(value, ast.Call) and _name_of(value.func) in ("Field", "pydantic.Field"):
            if value.args and isinstance(value.args[0], ast.Constant) and value.args[0].value is None:
                required = "No"
            elif value.args and isinstance(value.args[0], ast.Constant) and value.args[0].value is Ellipsis:
                required = "Yes"
            for kw in value.keywords:
                if isinstance(kw.value, ast.Constant):
                    constraints[kw.arg] = kw.value.value
                if kw.arg == "default" and isinstance(kw.value, ast.Constant) and kw.value.value is None:
                    required = "No"
        elif value is not None:
            required = "No"
        out.append(Evidence("field", rel, stmt.lineno, chain, {
            "form": node.name, "name": stmt.target.id, "label": stmt.target.id,
            "html_type": "email" if "EmailStr" in annotation else ("number" if annotation in ("int", "float") else "text"),
            "tag": "pydantic", "required": required,
            "max_length": constraints.get("max_length"), "min_length": constraints.get("min_length"),
            "min_value": float(constraints["ge"]) if isinstance(constraints.get("ge"), (int, float)) else None,
            "max_value": float(constraints["le"]) if isinstance(constraints.get("le"), (int, float)) else None,
            "pattern": constraints.get("pattern") or constraints.get("regex") or "",
            "source": "Backend schema",
        }))


def _scan_external(rel: str, text: str, out: list[Evidence]) -> None:
    seen: set[str] = set()
    for match in HTTP_CLIENT_CALL.finditer(text):
        host = re.sub(r"^https?://", "", match.group(1)).split("/")[0].split("?")[0]
        if host and host not in seen and "localhost" not in host and not host.startswith("127."):
            seen.add(host)
            out.append(Evidence("external", rel, line_at(text, match.start()), chain_from_file(rel), {
                "name": host, "technology": "HTTP API", "host": host, "category": "External API"}))
    for pattern, name, category in VENDOR_SIGNALS:
        match = re.search(pattern, text)
        if match and name not in seen:
            seen.add(name)
            out.append(Evidence("external", rel, line_at(text, match.start()), chain_from_file(rel), {
                "name": name, "technology": name, "host": "", "category": category}))


# ----------------------------------------------------------------------------- JavaScript / TypeScript
EXPRESS_ROUTE_RE = re.compile(r"""\b(\w+)\.(get|post|put|patch|delete|all)\(\s*['"`]([^'"`]*)['"`]""")
NEST_CONTROLLER_RE = re.compile(r"""@Controller\(\s*['"`]?([^'"`)]*)['"`]?\s*\)""")
NEST_METHOD_RE = re.compile(r"""@(Get|Post|Put|Patch|Delete)\(\s*(?:['"`]([^'"`]*)['"`])?\s*\)""")
EXPRESS_MOUNT_RE = re.compile(r"""\b\w+\.use\(\s*['"`](/[^'"`]*)['"`]\s*,\s*(\w+)""")
REQUIRE_RE = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*require\(\s*['"](\.{1,2}/[^'"]+)['"]\s*\)""")
IMPORT_DEFAULT_RE = re.compile(r"""import\s+(\w+)\s+from\s+['"](\.{1,2}/[^'"]+)['"]""")


def _collect_express_mounts(texts: dict[str, str]) -> dict[str, str]:
    """Full URL prefix of every router file, following nested mounts. In index.js, app.use('/api', api) mounts
    routes/api.js; api.js mounts ./v2 at '/v2'; v2.js mounts ./orders at '/orders'. So orders.js lives under
    /api/v2/orders. A file keeps the first prefix it receives."""
    edges: list[tuple[str, str, str]] = []  # (mounting file, mounted file, mount path)
    for rel, text in texts.items():
        imports: dict[str, str] = {}
        for regex in (REQUIRE_RE, IMPORT_DEFAULT_RE):
            for match in regex.finditer(text):
                imports[match.group(1)] = match.group(2)
        for match in EXPRESS_MOUNT_RE.finditer(text):
            prefix, var = match.group(1), match.group(2)
            if var not in imports:
                continue
            base = posixpath.normpath(posixpath.join(posixpath.dirname(rel), imports[var]))
            for candidate in (base, base + ".js", base + ".ts", base + "/index.js", base + "/index.ts"):
                if candidate in texts:
                    edges.append((rel, candidate, prefix))
                    break
    mounted = {child for _, child, _ in edges}
    prefixes: dict[str, str] = {parent: "" for parent, _, _ in edges if parent not in mounted}
    queue = list(prefixes)
    while queue:  # breadth-first over the mount graph
        parent = queue.pop(0)
        for mounting, child, prefix in edges:
            if mounting == parent and child not in prefixes:
                prefixes[child] = _join(prefixes[parent], prefix)
                queue.append(child)
    return prefixes


GLOBAL_PREFIX_RE = re.compile(r"""setGlobalPrefix\(\s*['"`]([^'"`]+)['"`]""")
NEST_GUARD_RE = re.compile(r"UseGuards\([^)]*(Auth|Jwt|auth|jwt)")


def _nest_handler(text: str, pos: int) -> tuple[str, int]:
    """Method name and end position of the handler after a Nest verb decorator. Decorator lines (which may
    contain parentheses, such as @UseGuards(...)) are skipped; the first real signature line wins."""
    match = re.search(r"^[ \t]*(?!@)(?:async\s+)?(\w+)\s*\(", text[pos:pos + 600], re.M)
    if not match:
        return "", pos
    return match.group(1), pos + match.end()


def _scan_js(rel: str, text: str, out: list[Evidence], mount_prefix: str, global_prefix: str = "") -> None:
    framework = "NestJS" if "@nestjs" in text or "@Controller(" in text else "Express"
    if "@Controller(" in text:
        previous_end = 0
        for ctrl in NEST_CONTROLLER_RE.finditer(text):
            class_prefix = ctrl.group(1)
            # class-level guards sit in the decorators around the class declaration (before or after @Controller)
            class_decl = re.search(r"\bclass\s+\w+", text[ctrl.end():])
            class_block_end = ctrl.end() + (class_decl.start() if class_decl else 0)
            class_auth = bool(NEST_GUARD_RE.search(text[max(0, ctrl.start() - 200):class_block_end]))
            for method_match in NEST_METHOD_RE.finditer(text, ctrl.end()):
                # decorators of this handler sit between the previous handler and its signature, before or after the verb
                handler, handler_end = _nest_handler(text, method_match.end())
                segment = text[max(previous_end, ctrl.end(), method_match.start() - 300):handler_end]
                previous_end = handler_end
                method = HTTP_VERBS[method_match.group(1).lower()]
                guarded = class_auth or bool(NEST_GUARD_RE.search(segment))
                public = bool(re.search(r"@Public\(\)|@SkipAuth\(\)|@AllowAnonymous\(\)", segment))
                auth = "No" if public else ("Yes" if guarded else "Not evidenced")
                roles = _roles_in(segment)
                # NestJS answers 201 to POST and 200 to the others, unless @HttpCode(...) says otherwise
                http_code = re.search(r"@HttpCode\(\s*(?:HttpStatus\.(\w+)|(\d{3}))", segment)
                status = (HTTP_STATUS_CODES.get(http_code.group(1) or "") or int(http_code.group(2) or 0) or None) \
                    if http_code else (201 if method == "POST" else 200)
                path = _join(global_prefix, _join(mount_prefix, _join(class_prefix, method_match.group(2) or "")))
                _endpoint(out, rel, line_at(text, method_match.start()), method, path, handler, framework, auth, roles,
                          status_code=status)
        return

    file_level_auth = bool(re.search(r"\.use\(\s*(authenticate|verifyToken|authMiddleware|requireAuth|passport\.authenticate|jwt)", text))
    routes = [m for m in EXPRESS_ROUTE_RE.finditer(text) if m.group(2) != "all" and ROUTER_VAR.match(m.group(1))]
    for index, match in enumerate(routes):
        var, verb, path = match.group(1), match.group(2), match.group(3)
        line_text = text[text.rfind("\n", 0, match.start()) + 1:text.find("\n", match.end())]
        method = HTTP_VERBS[verb]
        has_auth = bool(AUTH_NAME_RE.search(line_text))
        auth = "Yes" if (has_auth or file_level_auth) else "Not evidenced"
        roles = re.findall(r"(?:authorize|requireRole|hasRole|checkRole)\(\s*['\"](\w+)", line_text)
        handler_match = re.search(r"(\w+)\s*\)?\s*;?\s*$", line_text)
        handler = handler_match.group(1) if handler_match else ""
        # an inline handler answers in the code up to the next route: res.status(201).json(...), res.sendStatus(204)
        body = text[match.end():routes[index + 1].start() if index + 1 < len(routes) else len(text)][:4000]
        code = re.search(r"res\.(?:status|sendStatus)\(\s*(2\d\d)\s*\)", body)
        status = int(code.group(1)) if code else (200 if re.search(r"res\.(?:json|send)\(", body) else None)
        _endpoint(out, rel, line_at(text, match.start()), method, _join(mount_prefix, path), handler,
                  framework, auth, roles, status)
    _scan_js_common(rel, text, out)


def _scan_js_common(rel: str, text: str, out: list[Evidence]) -> None:
    for match in re.finditer(r"""throw\s+new\s+(\w+)\(\s*['"`]([^'"`]{3,160})['"`]""", text):
        out.append(Evidence("rule", rel, line_at(text, match.start()), chain_from_file(rel), {
            "text": match.group(2), "kind": "Exception", "exception": match.group(1)}))
    for match in re.finditer(r"""(?:export\s+)?(?:async\s+)?function\s+(validate|check|can|ensure|calculate|is)(\w+)\s*\(""", text):
        name = match.group(1) + match.group(2)
        out.append(Evidence("rule", rel, line_at(text, match.start()), chain_from_file(rel), {
            "text": re.sub(r"(?<!^)([A-Z])", r" \1", name).lower(), "kind": "Service logic", "function": name}))
    for match in re.finditer(r"""class\s+(\w+(?:Service|Manager|UseCase|Repository))\b""", text):
        out.append(Evidence("service", rel, line_at(text, match.start()), chain_from_file(rel) or [normalize_token(match.group(1))],
                            {"name": match.group(1)}))
    _scan_external(rel, text, out)


# ----------------------------------------------------------------------------- Java / Kotlin (Spring)
JAVA_CLASS_RE = re.compile(r"^\s*(?:@\w+(?:\([^)]*\))?\s*)*(?:public\s+|abstract\s+|final\s+)*(?:class|record|interface)\s+(\w+)")
SPRING_METHOD_RE = re.compile(r"@(Get|Post|Put|Patch|Delete|Request)Mapping\s*(?:\((.*?)\))?", re.S)
SPRING_HANDLER_RE = re.compile(r"(?:public|private|protected|fun)?\s*[\w<>\[\]?,. ]+\s+(\w+)\s*\(")
JAVA_FIELD_RE = re.compile(r"^\s*(?:private\s+|protected\s+|public\s+)?(?:final\s+)?([A-Za-z][\w<>\[\],.? ]*?)\s+(\w+)\s*(?:=[^;]*)?;\s*$")
TS_FIELD_RE = re.compile(r"^\s*(?:public\s+|private\s+|readonly\s+)*(\w+)\??\s*:\s*([\w<>\[\]|. ]+?);\s*$")
CSHARP_PROP_RE = re.compile(r"^\s*public\s+([\w<>\[\],.?]+)\s+(\w+)\s*\{\s*get;")
JAVA_KEYWORDS = {"return", "throw", "new", "else", "case", "import", "package"}


def _constraints_from_annotations(annotations: str) -> dict:
    result: dict = {"required": "No", "html_type": "text", "max_length": None, "min_length": None,
                    "min_value": None, "max_value": None, "pattern": ""}
    if re.search(r"NotNull|NotBlank|NotEmpty|@Required|\[Required|IsNotEmpty|IsDefined|IsNotEmpty", annotations):
        result["required"] = "Yes"
    if re.search(r"Email|IsEmail", annotations):
        result["html_type"] = "email"
    size = re.search(r"(?:Size|Length)\(([^)]*)\)", annotations)
    if size:
        body = size.group(1)
        mx = re.search(r"max\s*=\s*(\d+)", body)
        mn = re.search(r"min\s*=\s*(\d+)", body)
        if mx:
            result["max_length"] = int(mx.group(1))
        if mn:
            result["min_length"] = int(mn.group(1))
    for name, key in (("MaxLength", "max_length"), ("StringLength", "max_length"), ("MinLength", "min_length")):
        m = re.search(rf"{name}\(\s*(\d+)", annotations)
        if m:
            result[key] = int(m.group(1))
    sl_min = re.search(r"MinimumLength\s*=\s*(\d+)", annotations)
    if sl_min:
        result["min_length"] = int(sl_min.group(1))
    rng = re.search(r"Range\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", annotations)
    if rng:
        result["min_value"], result["max_value"] = float(rng.group(1)), float(rng.group(2))
    for name, key in (("Min", "min_value"), ("Max", "max_value")):
        m = re.search(rf"@{name}\(\s*(-?\d+(?:\.\d+)?)", annotations) or re.search(rf"\b{name}\(\s*(-?\d+(?:\.\d+)?)\s*\)", annotations)
        if m and result[key] is None:
            result[key] = float(m.group(1))
    pat = re.search(r"(?:Pattern|RegularExpression|Matches)\(\s*(?:regexp\s*=\s*)?\"([^\"]+)\"", annotations)
    if pat:
        result["pattern"] = pat.group(1)
    return result


JPA_ENTITY_CLASS = re.compile(r"@Entity[^\n]*\n(?:\s*@[^\n]*\n)*\s*(?:public\s+)?(?:abstract\s+)?class\s+(\w+)")


def _scan_annotated_classes(rel: str, text: str, out: list[Evidence], language: str,
                            skip: set[str] | None = None) -> None:
    """Validation constraints on DTO-like classes (Java/Kotlin/C#/TypeScript decorator style).
    Entity classes (JPA @Entity, EF Core DbSet) are skipped here because the database engine reports their columns."""
    current_class = ""
    pending: list[str] = []
    entity_classes = set(JPA_ENTITY_CLASS.findall(text)) | (skip or set())
    for index, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        class_match = JAVA_CLASS_RE.match(line) if language != "TypeScript" else re.match(r"\s*export\s+class\s+(\w+)|\s*class\s+(\w+)", line)
        if class_match:
            current_class = next(g for g in class_match.groups() if g)
            pending = []
            continue
        if current_class in entity_classes:
            continue
        if not stripped:
            continue
        if stripped.startswith(("@", "[")):
            pending.append(stripped)
            continue
        field = None
        if language == "TypeScript":
            field = TS_FIELD_RE.match(line)
            if field:
                name, type_name = field.group(1), field.group(2)
        elif language == "C#":
            field = CSHARP_PROP_RE.match(line)
            if field:
                type_name, name = field.group(1), field.group(2)
        else:
            field = JAVA_FIELD_RE.match(line)
            if field and field.group(1).split()[0] not in JAVA_KEYWORDS:
                type_name, name = field.group(1), field.group(2)
            else:
                field = None
        if field and current_class and (pending or DTO_SUFFIX.search(current_class)):
            annotations = " ".join(pending)
            constraints = _constraints_from_annotations(annotations)
            if not pending and DTO_SUFFIX.search(current_class):
                constraints["required"] = "Not evidenced"
            html_type = constraints.pop("html_type")
            if html_type == "text" and type_name.strip() in ("int", "Integer", "long", "Long", "number", "double", "float", "BigDecimal", "decimal"):
                html_type = "number"
            out.append(Evidence("field", rel, index, chain_from_file(rel) or chain_from_name(current_class), {
                "form": current_class, "name": name, "label": name, "html_type": html_type,
                "tag": "annotation", "source": "Backend DTO", **constraints,
            }))
        pending = []


SPRING_SIGNATURE = re.compile(r"(?:(?:public|private|protected|static|final)\s+)*(?:[\w<>\[\]?,.]+\s+)+(\w+)\s*\(")


def _spring_handler(text: str, pos: int) -> tuple[str, int]:
    """Method name and end position of the handler whose annotations end at pos. Annotation lines are skipped,
    so text inside @Operation(summary = "...") is never mistaken for a method signature."""
    # start at the beginning of the line: the annotation pattern may already have consumed the newline after it
    position = text.rfind("\n", 0, pos) + 1
    for line in text[position:position + 2000].splitlines(keepends=True):
        # a handler may share its line with its annotations: @GetMapping("/{id}") public Item one(...) { ... }
        stripped = line[_annotations_end(line):].strip()
        if stripped:
            match = SPRING_SIGNATURE.match(stripped)
            if match:
                return match.group(1), position + len(line)
        position += len(line)
    return "", pos


def _annotations_end(line: str) -> int:
    """Where the annotations at the start of a line end: @A @B("x(y)") @C(v = {1, 2}) int f() gives the place of 'int'.
    A line made only of annotations gives its length."""
    index = len(line) - len(line.lstrip())
    while index < len(line) and line[index] == "@":
        name = re.match(r"@[\w.]+\s*", line[index:])
        index += name.end()
        if index < len(line) and line[index] == "(":
            index += len(_balanced_args(line, index)) + 2
        while index < len(line) and line[index] in " \t":
            index += 1
    return min(index, len(line))


# At the start of a line (never a word inside a comment), after any annotations on the same line:
# "@RestController public class X {" or "@RestController class X(". Group 1 is the keyword: use start(1) for its place.
TYPE_DECL = re.compile(r"^[ \t]*(?:@[\w.]+(?:\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\))?[ \t]+)*"
                       r"(?:(?:public|protected|private|abstract|final|open|internal|data|sealed|static|inner)[ \t]+)*"
                       r"(class|interface|record|enum)[ \t]+(\w+)", re.M)
CONTROLLER_ANNOTATION = re.compile(r"@(?:RestController|Controller)\b")


def _controller_type(text: str) -> re.Match | None:
    """The controller's class declaration: the first type declared after @RestController/@Controller, else the first
    type of the file. An enum or record declared above the controller is not the controller."""
    annotation = CONTROLLER_ANNOTATION.search(text)
    if annotation:
        for match in TYPE_DECL.finditer(text):
            if match.start(1) > annotation.start():
                return match
    return TYPE_DECL.search(text)
SECURED_ANNOTATIONS = ("PreAuthorize", "PostAuthorize", "Secured", "RolesAllowed")
HTTP_STATUS_CODES = {"OK": 200, "CREATED": 201, "ACCEPTED": 202, "NO_CONTENT": 204, "RESET_CONTENT": 205,
                     "PARTIAL_CONTENT": 206}
STRING_OR_ARRAY = re.compile(r"\{(?:\"[^\"]*\"|'[^']*'|[^{}\"'])*\}|\"[^\"]*\"")  # {"/{id}", "/a"} or "/{id}"


def _balanced_args(text: str, open_pos: int) -> str:
    """Text between the parenthesis at open_pos and its match, ignoring parentheses inside quoted strings:
    @PreAuthorize("hasRole('A') and isAuthenticated()") gives the whole quoted expression."""
    depth, quote = 0, ""
    for index in range(open_pos, min(len(text), open_pos + 4000)):
        char = text[index]
        if quote:
            if char == quote and text[index - 1] != "\\":
                quote = ""
            continue
        if char in "\"'":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[open_pos + 1:index]
    return text[open_pos + 1:open_pos + 4000]


def _annotation_arguments(text: str, names: tuple[str, ...]) -> list[str]:
    found = []
    for match in re.finditer(r"@(" + "|".join(names) + r")\s*\(", text):
        found.append(_balanced_args(text, match.end() - 1))
    return found


def _mapping_paths(args: str) -> list[str]:
    """Paths of a Spring mapping annotation: @GetMapping("/a"), @GetMapping(value = {"/a", "/b/{id}"}),
    @RequestMapping(path = "/a", produces = "application/json"). A produces/consumes value is never a path."""
    named = re.search(r"\b(?:value|path)\s*=\s*(" + STRING_OR_ARRAY.pattern + ")", args)
    if named:
        return re.findall(r"\"([^\"]*)\"", named.group(1)) or [""]
    positional = re.match(r"\s*(" + STRING_OR_ARRAY.pattern + ")", args)
    if positional:
        return re.findall(r"\"([^\"]*)\"", positional.group(1)) or [""]
    return [""]


def _spring_access(annotations: str) -> tuple[str, list[str]]:
    """Access declared on a handler or a class: @PreAuthorize("hasAnyRole('A','B')"), @Secured({"ROLE_A"}),
    @RolesAllowed("A"). permitAll() and isAnonymous() mean no login is needed."""
    found = _annotation_arguments(annotations, SECURED_ANNOTATIONS)
    if not found:
        return "Not evidenced", []
    body = " ".join(found)
    if re.search(r"permitAll\(\)|isAnonymous\(\)", body) and not re.search(r"has\w*(?:Role|Authority)|isAuthenticated", body):
        return "No", []
    roles = _roles_in(body)
    if not roles:  # @Secured("ROLE_ADMIN") or @RolesAllowed({"ADMIN", "USER"}): every quoted name is a role
        roles = sorted({r.replace("ROLE_", "") for r in re.findall(r"[\"']([A-Za-z][\w-]*)[\"']", body)
                        if not re.search(r"\(", r)})
    return "Yes", roles


# the start of the next class member: an annotation, a closing brace, a function or a declaration with a modifier
NEXT_MEMBER = re.compile(r"\n[ \t]*(?:@\w|\}|(?:(?:override|open|suspend|inline)\s+)*fun\b|"
                         r"(?:public|private|protected|internal|static|override)\s)")


def _handler_body(text: str, signature_end: int) -> str:
    """The method body of the handler whose signature ends on the line before signature_end (brace matched), or ''
    when it cannot be found. The search starts at the signature line: its '{' may share the line."""
    line_start = text.rfind("\n", 0, max(0, signature_end - 1)) + 1
    line_start += _annotations_end(text[line_start:signature_end])  # @DeleteMapping("/{id}") on the same line
    paren = text.find("(", line_start)
    if paren < 0:
        return ""
    after_params = line_start + len(_balanced_args(text, paren)) + (paren - line_start) + 2
    open_pos = text.find("{", after_params)
    between = text[after_params:open_pos] if open_pos >= 0 else text[after_params:after_params + 400]
    expression = re.search(r"(?<![=!<>])=(?![=>])", between)
    if expression:  # Kotlin expression body, fun get(id: Long) = service.find(id): it ends where the next member starts
        start = after_params + expression.end()
        end = NEXT_MEMBER.search(text, start)
        return text[start:end.start() if end else min(len(text), start + 2000)]
    if open_pos < 0 or ";" in between or open_pos - after_params > 400 or NEXT_MEMBER.search(between):
        return ""  # an abstract or interface method: the next '{' belongs to another member
    depth = 0
    for index in range(open_pos, min(len(text), open_pos + 20000)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            return text[open_pos:index + 1]
    return text[open_pos:open_pos + 20000]


def _spring_status(annotations: str, body: str) -> int | None:
    """The success status a Spring handler declares: @ResponseStatus(HttpStatus.CREATED), ResponseEntity.created(...),
    ResponseEntity.noContent(), ResponseEntity.status(HttpStatus.X) or ResponseEntity.ok(...)."""
    declared = re.search(r"@ResponseStatus\s*\(\s*(?:code\s*=\s*|value\s*=\s*)?HttpStatus\.(\w+)", annotations)
    if declared and declared.group(1) in HTTP_STATUS_CODES:
        return HTTP_STATUS_CODES[declared.group(1)]
    if re.search(r"ResponseEntity\s*\.\s*created\s*\(", body):
        return 201
    if re.search(r"ResponseEntity\s*\.\s*noContent\s*\(", body):
        return 204
    explicit = re.search(r"ResponseEntity\s*\.\s*status\s*\(\s*(?:HttpStatus\.(\w+)|(\d{3}))", body)
    if explicit:
        code = HTTP_STATUS_CODES.get(explicit.group(1) or "") or (int(explicit.group(2)) if explicit.group(2) else None)
        if code and 200 <= code < 300:
            return code
    if re.search(r"ResponseEntity\s*\.\s*ok\s*\(|ResponseEntity\s*\.\s*accepted\s*\(|new\s+ResponseEntity<[^>]*>\s*\([^)]*HttpStatus\.OK", body):
        return 202 if re.search(r"ResponseEntity\s*\.\s*accepted\s*\(", body) else 200
    return None


def _scan_jvm(rel: str, text: str, out: list[Evidence]) -> None:
    class_prefix = ""
    type_decl = _controller_type(text)
    type_start = type_decl.start(1) if type_decl else 0  # the class keyword: annotations may share its line
    cls = re.search(r"@RequestMapping\s*\(([^)]*)\)", text)
    if cls and type_decl and cls.start() < type_start and ("@RestController" in text or "@Controller" in text):
        class_prefix = _mapping_paths(cls.group(1))[0]
    class_name = re.match(r"(\w+?)(?:Controller|Resource|Api)?$", type_decl.group(2)) if type_decl else None
    resource = normalize_token(class_name.group(1)) if class_name else ""
    previous_end = type_decl.end() if type_decl else 0
    class_annotations = text[:type_start] if type_decl else ""
    class_access = _spring_access(class_annotations)
    if "@RestController" in text or "@Controller" in text:
        for match in SPRING_METHOD_RE.finditer(text):
            if type_decl and match.start() < type_start:
                continue  # class-level @RequestMapping is the prefix, not an endpoint
            if match.group(1) == "Request" and "RequestMapping" not in match.group(0):
                continue
            args = match.group(2) or ""
            verb = match.group(1).upper()
            method = HTTP_VERBS.get(verb.lower(), "ANY")
            if method == "ANY":
                req = re.search(r"RequestMethod\.(\w+)", args)
                method = req.group(1).upper() if req else "ANY"
            handler, signature_end = _spring_handler(text, match.end())
            # annotations of this handler lie between the previous handler and its signature
            window_end = signature_end or match.end()
            annotation_text = text[max(previous_end, match.start() - 300):window_end]
            previous_end = window_end
            auth, roles = _spring_access(annotation_text)
            if auth == "Not evidenced":  # a class-level @PreAuthorize applies to every handler of the class
                auth, roles = class_access
            status = _spring_status(annotation_text, _handler_body(text, signature_end) if signature_end else "")
            signature = text[text.rfind("\n", 0, max(0, signature_end - 1)) + 1:signature_end] if signature_end else ""
            if status is None and signature and "ResponseEntity" not in signature and "HttpServletResponse" not in signature:
                status = 200  # Spring answers 200 for a handler that returns a body (or nothing) without ResponseEntity
            for path in _mapping_paths(args):
                _endpoint(out, rel, line_at(text, match.start()), method, _join(class_prefix, path), handler,
                          "Spring MVC", auth, roles, status_code=status, chain_hint=resource)
    _scan_annotated_classes(rel, text, out, "Java")
    _scan_js_common_jvm(rel, text, out)


def _scan_js_common_jvm(rel: str, text: str, out: list[Evidence]) -> None:
    for match in re.finditer(r"""throw\s+new\s+(\w+(?:Exception|Error))\(\s*"([^"]{3,160})\"""", text):
        out.append(Evidence("rule", rel, line_at(text, match.start()), chain_from_file(rel), {
            "text": match.group(2), "kind": "Exception", "exception": match.group(1)}))
    for match in re.finditer(r"class\s+(\w+(?:Service|Manager))\b", text):
        out.append(Evidence("service", rel, line_at(text, match.start()), chain_from_file(rel) or [normalize_token(match.group(1))],
                            {"name": match.group(1)}))
    _scan_external(rel, text, out)


# ----------------------------------------------------------------------------- C# (ASP.NET Core)
CS_CONTROLLER_RE = re.compile(r"class\s+(\w+)Controller\b")
CS_ROUTE_RE = re.compile(r"\[Route\(\s*\"([^\"]*)\"\s*\)\]")
CS_HTTP_RE = re.compile(r"\[Http(Get|Post|Put|Patch|Delete)(?:\(\s*\"([^\"]*)\"\s*\))?\]")
CS_METHOD_RE = re.compile(r"(?:public|private|protected|internal)\s+(?:async\s+)?[\w<>\[\],?. ]+\s+(\w+)\s*\(")


def _scan_csharp(rel: str, text: str, out: list[Evidence], dbsets: set[str] | None = None) -> None:
    controller = CS_CONTROLLER_RE.search(text)
    if controller:
        name = controller.group(1)
        route = CS_ROUTE_RE.search(text[:controller.start()])
        prefix = route.group(1).replace("[controller]", name.lower()) if route else name.lower()
        class_level_auth = bool(re.search(r"\[Authorize", text[:controller.start()]))
        previous_end = controller.end()
        for match in CS_HTTP_RE.finditer(text):
            method = HTTP_VERBS[match.group(1).lower()]
            sub = match.group(2) or ""
            handler_m = CS_METHOD_RE.search(text, match.end())
            handler = handler_m.group(1) if handler_m else ""
            # attributes belong to the action that follows them: those before the HTTP attribute (after the
            # previous action) and those between the HTTP attribute and the method signature
            window_end = handler_m.end() if handler_m else match.end()
            annotations = text[max(previous_end, match.start() - 250):window_end]
            previous_end = window_end
            if "[AllowAnonymous]" in annotations:
                auth = "No"
            elif "[Authorize" in annotations or class_level_auth:
                auth = "Yes"
            else:
                auth = "Not evidenced"
            roles = _roles_in(annotations)
            body = _handler_body(text, handler_m.end()) if handler_m else ""
            status = (201 if re.search(r"\bCreated(?:AtAction|AtRoute)?\s*\(", body) else
                      204 if re.search(r"\bNoContent\s*\(", body) else
                      202 if re.search(r"\bAccepted(?:AtAction)?\s*\(", body) else
                      200 if re.search(r"\bOk\s*\(", body) else None)
            _endpoint(out, rel, line_at(text, match.start()), method, _join(prefix, sub), handler,
                      "ASP.NET Core", auth, roles, status_code=status)
    _scan_annotated_classes(rel, text, out, "C#", skip=dbsets)
    for match in re.finditer(r"throw\s+new\s+(\w+Exception)\(\s*\"([^\"]{3,160})\"", text):
        out.append(Evidence("rule", rel, line_at(text, match.start()), chain_from_file(rel), {
            "text": match.group(2), "kind": "Exception", "exception": match.group(1)}))
    for match in re.finditer(r"class\s+(\w+(?:Service|Manager))\b", text):
        out.append(Evidence("service", rel, line_at(text, match.start()), chain_from_file(rel) or [normalize_token(match.group(1))],
                            {"name": match.group(1)}))
    _scan_external(rel, text, out)


def scan_backend(root: Path, inventory: ProjectInventory, max_bytes: int) -> tuple[list[Evidence], list[str], list[str]]:
    """Return (evidence, files inspected, limitations found while parsing)."""
    evidence: list[Evidence] = []
    inspected: list[str] = []
    limitations: list[str] = []
    texts: dict[str, str] = {}
    for source in inventory.files:
        if source.category != "source" or source.language not in BACKEND_LANGUAGES:
            continue
        text = read_text(root / source.rel, max_bytes)
        if text is not None:
            texts[source.rel] = text
    mounts = _collect_express_mounts(texts)
    auth_map: dict[str, tuple[str, list[str]]] = {}
    registrations: dict[str, str] = {}
    languages = {f.rel: f.language for f in inventory.files}
    global_prefix = ""
    for text in texts.values():
        found = GLOBAL_PREFIX_RE.search(text)
        if found:  # app.setGlobalPrefix('api') in main.ts applies to every Nest route
            global_prefix = found.group(1).strip("/")
            break
    dbsets = collect_dbset_names(texts)
    for rel, text in texts.items():
        inspected.append(rel)
        language = languages.get(rel, "")
        if language == "TypeScript" and ("@angular/" in text or "@Component(" in text):
            continue  # Angular client code: its HTTP calls are frontend evidence, not server routes
        if language in ("JavaScript", "TypeScript") and not any(signal in text for signal in EXPRESS_SIGNALS):
            # A browser client (axios, fetch): its calls are frontend evidence, not server routes. Its validation
            # decorators and, in server folders, its business rules are still backend evidence.
            if language == "TypeScript":
                _scan_annotated_classes(rel, text, evidence, "TypeScript")
            if {part.lower() for part in rel.split("/")} & {"server", "backend"}:
                _scan_js_common(rel, text, evidence)
            continue
        try:
            if language == "Python":
                _scan_python(rel, text, evidence, limitations, auth_map, registrations)
            elif language in ("JavaScript", "TypeScript"):
                _scan_js(rel, text, evidence, mounts.get(rel, ""), global_prefix)
                if language == "TypeScript":
                    _scan_annotated_classes(rel, text, evidence, "TypeScript")
            elif language in ("Java", "Kotlin"):
                _scan_jvm(rel, text, evidence)
            elif language == "C#":
                _scan_csharp(rel, text, evidence, dbsets)
            elif language == "Go":
                scan_go(rel, text, evidence)
            _record_roles(rel, text, evidence)
        except Exception as exc:  # one unusual file must not stop the analysis of the rest of the project
            log.exception("Backend analysis failed for %s", rel)
            limitations.append(f"Could not analyse {rel} ({type(exc).__name__}: {exc}); its evidence is missing.")
    _apply_blueprint_prefixes(evidence, registrations)
    _propagate_view_auth(evidence, auth_map)
    for place in _apply_spring_security(evidence, texts):
        limitations.append(f"A Spring Security rule at {place} names its paths in a way that could not be read; "
                           "endpoints it covers may show the wrong access rule.")
    _add_mount_notes(evidence, mounts)
    log.info("Backend discovery: %d files inspected, %d evidence items", len(inspected), len(evidence))
    return evidence, inspected, limitations


def _record_roles(rel: str, text: str, out: list[Evidence]) -> None:
    for name in _roles_in(text):
        out.append(Evidence("role", rel, 1, chain_from_file(rel), {"name": name}))


def _apply_blueprint_prefixes(evidence: list[Evidence], registrations: dict[str, str]) -> None:
    """A blueprint registered with url_prefix in another file gets that prefix, unless its own constructor set one."""
    for item in evidence:
        if item.kind != "endpoint" or item.data.get("constructor_prefix"):
            continue
        prefix = registrations.get(item.data.get("owner", ""))
        if prefix:
            item.data["path"] = _join(prefix, item.data["path"])
            item.chain = chain_from_path(item.data["path"]) or item.chain


def _propagate_view_auth(evidence: list[Evidence], auth_map: dict[str, tuple[str, list[str]]]) -> None:
    """URLconf and ViewSet entries point at view functions or classes; take their auth from there."""
    for item in evidence:
        if item.kind != "endpoint" or not item.data.get("framework", "").startswith("Django"):
            continue
        handler = item.data.get("handler", "").split(".")[-1]  # hr_views.DepartmentViewSet -> DepartmentViewSet
        found = auth_map.get(handler)
        if found and item.data.get("auth") == "Not evidenced":
            item.data["auth"], item.data["roles"] = found[0], sorted(set(item.data.get("roles", []) + found[1]))


ARGS = r"((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)"  # call arguments, allowing two levels of nested parentheses
ACTIONS = r"(permitAll|authenticated|denyAll|fullyAuthenticated|anonymous|rememberMe|hasRole|hasAnyRole|hasAuthority|" \
          r"hasAnyAuthority|hasIpAddress|access)"
SPRING_MATCHER_RE = re.compile(r"\.(?:requestMatchers|antMatchers|mvcMatchers|regexMatchers)\(" + ARGS + r"\)\s*\."
                               + ACTIONS + r"\(" + ARGS + r"\)")
SPRING_ANY_RE = re.compile(r"\.anyRequest\(\)\s*\." + ACTIONS + r"\(" + ARGS + r"\)")
# WebSecurityCustomizer: web.ignoring().requestMatchers("/public/**") bypasses security entirely
SPRING_IGNORING_RE = re.compile(r"\.ignoring\(\)\s*\.(?:requestMatchers|antMatchers|mvcMatchers)\(" + ARGS + r"\)")
# Kotlin DSL: authorize("/admin/**", hasRole("ADMIN")), authorize(HttpMethod.GET, "/x", permitAll), authorize(anyRequest, authenticated)
KOTLIN_AUTHORIZE_RE = re.compile(r"\bauthorize\(\s*(?:HttpMethod\.(\w+)\s*,\s*)?(\"[^\"]*\"|anyRequest)\s*,\s*"
                                 r"(permitAll|authenticated|denyAll|fullyAuthenticated|anonymous|"
                                 r"hasRole\([^)]*\)|hasAnyRole\([^)]*\)|hasAuthority\([^)]*\)|hasAnyAuthority\([^)]*\))\s*\)")


def _ant_regex(pattern: str) -> re.Pattern:
    """Spring's ant-style path pattern as a regex: /** matches any rest (or nothing), * one segment, {x} one segment."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("/**", i):
            out += "(?:/.*)?"; i += 3
        elif pattern.startswith("**", i):
            out += ".*"; i += 2
        elif pattern[i] == "*":
            out += "[^/]*"; i += 1
        elif pattern[i] == "{":
            end = pattern.find("}", i)
            out += "[^/]+"; i = end + 1 if end > 0 else len(pattern)
        else:
            out += re.escape(pattern[i]); i += 1
    return re.compile(out + "/?$")


# String constants that hold matcher paths: String[] PUBLIC = {"/a", "/b"}; static final String LOGIN = "/login";
# val PUBLIC = arrayOf("/a"); List.of("/a"), Arrays.asList("/a"), listOf("/a")
PATH_CONSTANT_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*(?::\s*[\w<>\[\]?]+\s*)?=\s*(?:new\s+String\s*\[\s*\]\s*)?"
    r"(\{[^{}]*\}|(?:arrayOf|listOf|setOf|mutableListOf|List\.of|Set\.of|Arrays\.asList)\s*\([^()]*\)|\"[^\"]*\")")
# matchers for things that are not the app's own endpoints (static files, the H2 console, Actuator): never "every path"
NON_ENDPOINT_MATCHERS = re.compile(r"\b(?:PathRequest|EndpointRequest|toStaticResources|toH2Console|toAnyEndpoint)\b")
# words that wrap a quoted path and add nothing: new AntPathRequestMatcher("/x"), antMatcher("/x"), mvc.pattern("/x")
MATCHER_WRAPPERS = {"new", "AntPathRequestMatcher", "antMatcher", "mvcMatcher", "regexMatcher", "RegexRequestMatcher",
                    "MvcRequestMatcher", "mvc", "pattern", "Builder", "servletPath"}


def _path_constants(texts: dict[str, str]) -> dict[str, list[str]]:
    """Path lists and strings assigned to names anywhere in the project, for matchers written with a constant:
    requestMatchers(PUBLIC_URLS). A name assigned twice with different values is ambiguous and left out."""
    found: dict[str, list[str]] = {}
    ambiguous: set[str] = set()
    for text in texts.values():
        if '"/' not in text:
            continue
        for match in PATH_CONSTANT_RE.finditer(text):
            values = re.findall(r"\"([^\"]*)\"", match.group(2))
            if not values or not all(v.startswith("/") for v in values):
                continue
            name = match.group(1)
            if name in found and found[name] != values:
                ambiguous.add(name)
            found.setdefault(name, values)
    return {name: values for name, values in found.items() if name not in ambiguous}


def _matcher_patterns(args: str, constants: dict[str, list[str]]) -> tuple[list[str], str]:
    """The path patterns of a matcher's arguments, with constants replaced by their values, and how they were read:
    "ok" (every argument understood: no pattern then means every path, as in requestMatchers(HttpMethod.GET)),
    "other" (static resources or Actuator: not the app's endpoints) or "unknown" (a name that could not be resolved,
    requestMatchers(UNKNOWN), which must never be read as every path)."""
    if NON_ENDPOINT_MATCHERS.search(args):
        return [], "other"
    patterns = re.findall(r"\"([^\"]+)\"", args)
    residue = re.sub(r"\"[^\"]*\"|HttpMethod\.\w+", " ", args)
    status = "ok"
    for name in re.findall(r"\b([A-Za-z_][\w.]*)\b", residue):
        short = name.rsplit(".", 1)[-1]  # SecurityConstants.PUBLIC_URLS
        if short in constants:
            patterns.extend(constants[short])
        elif name not in MATCHER_WRAPPERS and short not in MATCHER_WRAPPERS:
            status = "unknown"
    return patterns, status


def _spring_rules(texts: dict[str, str], unresolved: list[str] | None = None) -> list[dict]:
    """The authorizeHttpRequests rules in the order Spring applies them: the first match decides. A rule whose matcher
    paths cannot be read (a constant from a library, a computed list) is left out and its place is added to
    unresolved: reading it as 'every path' would decide every endpoint."""
    rules: list[dict] = []
    ignored: list[dict] = []
    constants = _path_constants(texts)
    for rel, text in texts.items():
        if "anyRequest" not in text and "Matchers(" not in text and "authorize(" not in text:
            continue
        found = [(m.start(), m.group(1), m.group(2), m.group(3)) for m in SPRING_MATCHER_RE.finditer(text)]
        found += [(m.start(), "", m.group(1), m.group(2)) for m in SPRING_ANY_RE.finditer(text)]
        for m in KOTLIN_AUTHORIZE_RE.finditer(text):
            verb, target, action = m.group(1), m.group(2), m.group(3)
            name, _, rest = action.partition("(")
            args = ("HttpMethod." + verb + ", " if verb else "") + ("" if target == "anyRequest" else target)
            found.append((m.start(), args, name, rest))
        for pos, args, action, action_args in sorted(found):
            verb = re.search(r"HttpMethod\.(\w+)", args)
            patterns, status = _matcher_patterns(args, constants)
            if status == "other" or (status == "unknown" and not patterns):
                if status == "unknown" and unresolved is not None:
                    unresolved.append(f"{rel}:{line_at(text, pos)}")
                continue
            roles =re.findall(r"[\"']([\w-]+)[\"']", action_args) if action != "access" else _roles_in(action_args)
            if action == "access" and re.search(r"permitAll", action_args) and not roles:
                action = "permitAll"
            rules.append({"method": verb.group(1).upper() if verb else "", "patterns": [_ant_regex(p) for p in patterns],
                          "any": not patterns and not verb, "action": action,
                          "roles": sorted({r.replace("ROLE_", "") for r in roles}),
                          "source": f"{rel}:{line_at(text, pos)}"})
        for m in SPRING_IGNORING_RE.finditer(text):
            patterns, status = _matcher_patterns(m.group(1), constants)
            if not patterns:  # web.ignoring() of static files or of something unreadable never means every path
                if status == "unknown" and unresolved is not None:
                    unresolved.append(f"{rel}:{line_at(text, m.start())}")
                continue
            verb = re.search(r"HttpMethod\.(\w+)", m.group(1))
            ignored.append({"method": verb.group(1).upper() if verb else "", "patterns": [_ant_regex(p) for p in patterns],
                            "any": False, "action": "permitAll", "roles": [], "source": f"{rel}:{line_at(text, m.start())}"})
    return ignored + rules  # an ignored path never reaches the authorization rules


def _apply_spring_security(evidence: list[Evidence], texts: dict[str, str]) -> list[str]:
    """Spring Security's central rules (SecurityFilterChain) decide access for every endpoint they match.
    An annotation on the handler (@PreAuthorize) is more specific and is kept. Returns the places of rules whose
    paths could not be read."""
    unresolved: list[str] = []
    rules = _spring_rules(texts, unresolved)
    if not rules:
        return unresolved
    for item in evidence:
        if item.kind != "endpoint" or item.data.get("framework") != "Spring MVC":
            continue
        path = re.sub(r"\{[^}]+\}", "x", item.data["path"]) or "/"
        for rule in rules:
            if rule["method"] and rule["method"] != item.data["method"]:
                continue
            # no pattern: anyRequest(), or requestMatchers(HttpMethod.GET) for every path of that method
            if rule["patterns"] and not any(p.match(path) for p in rule["patterns"]):
                continue
            if item.data.get("auth") == "Not evidenced":
                item.data["auth"] = "No" if rule["action"] in ("permitAll", "anonymous") else "Yes"
                if rule["action"] == "denyAll":
                    item.data["denied"] = True  # nobody may call it: the test expects 403 for every user
                if rule["roles"]:
                    item.data["roles"] = sorted(set(item.data.get("roles", []) + rule["roles"]))
                item.data["auth_source"] = rule["source"]
            break
    return unresolved


def _add_mount_notes(evidence: list[Evidence], mounts: dict[str, str]) -> None:
    """Keep the Express mount resolution visible in the evidence trail."""
    for rel, prefix in mounts.items():
        evidence.append(Evidence("mount", rel, 1, chain_from_path(prefix), {"prefix": prefix}))
