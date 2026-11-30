"""Tests for the fixes from the code review of 2026-11-30: one or more tests per finding."""
from pathlib import Path

from autotest_architect.config import Config
from autotest_architect.discovery.backend_discovery import (
    _apply_spring_security, _handler_body, _roles_in, _scan_jvm, _spring_rules)
from autotest_architect.discovery.common import Evidence
from autotest_architect.discovery.dart_discovery import _scan_forms
from autotest_architect.discovery.frontend_discovery import _scan_routes
from autotest_architect.discovery.module_builder import endpoint_index, endpoint_lookup
from autotest_architect.discovery.workflow_analysis import _is_state_like, _workflow_subject
from autotest_architect.orchestrator import Orchestrator


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _endpoints(files: dict[str, str], security: dict[str, str]) -> dict[tuple[str, str], dict]:
    out: list[Evidence] = []
    for rel, text in files.items():
        _scan_jvm(rel, text, out)
    _apply_spring_security(out, security)
    return {(e.data["method"], e.data["path"]): e.data for e in out if e.kind == "endpoint"}


# ----------------------------------------------------------------------------- 1. constant whitelists
ORDERS = '''
@RestController
@RequestMapping("/api/orders")
public class OrderController {
    @GetMapping public List<Order> all() { return service.all(); }
    @PostMapping public Order create(@RequestBody Order o) { return service.save(o); }
}'''
AUTH = '''
@RestController
@RequestMapping("/api/auth")
public class AuthController {
    @PostMapping("/login") public Token login(@RequestBody Login l) { return service.login(l); }
}'''
SECURITY_WITH_CONSTANT = '''
public class SecurityConfig {
    private static final String[] AUTH_WHITELIST = { "/api/auth/**", "/swagger-ui/**" };
    @Bean SecurityFilterChain chain(HttpSecurity http) throws Exception {
        http.authorizeHttpRequests(a -> a
            .requestMatchers(AUTH_WHITELIST).permitAll()
            .anyRequest().authenticated());
        return http.build();
    }
}'''
SECURITY_WITH_UNKNOWN = '''
public class SecurityConfig {
    @Bean SecurityFilterChain chain(HttpSecurity http) throws Exception {
        http.authorizeHttpRequests(a -> a
            .requestMatchers(LibraryPaths.PUBLIC).permitAll()
            .requestMatchers(PathRequest.toStaticResources().atCommonLocations()).permitAll()
            .anyRequest().authenticated());
        return http.build();
    }
}'''


def test_a_whitelist_constant_is_resolved_and_does_not_open_every_endpoint():
    found = _endpoints({"OrderController.java": ORDERS, "AuthController.java": AUTH},
                       {"SecurityConfig.java": SECURITY_WITH_CONSTANT})
    assert found[("POST", "/api/auth/login")]["auth"] == "No"
    assert found[("GET", "/api/orders")]["auth"] == "Yes"
    assert found[("POST", "/api/orders")]["auth"] == "Yes"


def test_an_unknown_constant_or_static_resources_never_means_every_path():
    unresolved: list[str] = []
    rules = _spring_rules({"SecurityConfig.java": SECURITY_WITH_UNKNOWN}, unresolved)
    assert [r["action"] for r in rules] == ["authenticated"]  # only anyRequest() is kept
    assert unresolved == ["SecurityConfig.java:5"]               # the unknown constant is reported, the static one not
    found = _endpoints({"OrderController.java": ORDERS}, {"SecurityConfig.java": SECURITY_WITH_UNKNOWN})
    assert found[("GET", "/api/orders")]["auth"] == "Yes"


def test_a_method_only_matcher_still_covers_every_path_of_that_method():
    security = '''http.authorizeHttpRequests(a -> a.requestMatchers(HttpMethod.GET).permitAll().anyRequest().authenticated());'''
    found = _endpoints({"OrderController.java": ORDERS}, {"SecurityConfig.java": security})
    assert found[("GET", "/api/orders")]["auth"] == "No"
    assert found[("POST", "/api/orders")]["auth"] == "Yes"


def test_an_unreadable_rule_is_reported_as_a_limitation(tmp_path):
    _write(tmp_path / "app", "src/main/java/app/OrderController.java", "package app;\n" + ORDERS)
    _write(tmp_path / "app", "src/main/java/app/SecurityConfig.java", "package app;\n" + SECURITY_WITH_UNKNOWN)
    result = Orchestrator(Config(project_root=tmp_path / "app", output_dir=tmp_path / "out", resume=False)).run()
    assert any("SecurityConfig.java" in lim and "could not be read" in lim for lim in result.kb.limitations)


# ----------------------------------------------------------------------------- 2. versioned endpoints
VERSIONED = '''
@RestController
public class UserController {
    @GetMapping("/api/v1/users") public List<UserV1> v1() { return service.v1(); }
    @GetMapping("/api/v2/users") public List<UserV2> v2() { return service.v2(); }
}'''


def test_lookup_prefers_the_full_path_and_falls_back_to_the_route():
    index = endpoint_index([("GET", "/api/v1/users", "EP-1"), ("GET", "/api/v2/users", "EP-2")])
    assert endpoint_lookup(index, "GET", "/api/v1/users") == "EP-1"
    assert endpoint_lookup(index, "GET", "/api/v2/users") == "EP-2"
    assert endpoint_lookup(index, "GET", "/users") == "EP-1"  # a call without a base address still finds one
    assert endpoint_lookup(index, "POST", "/users") is None


def test_versions_of_one_route_stay_two_endpoints(tmp_path):
    _write(tmp_path / "app", "src/main/java/app/user/UserController.java", "package app.user;\n" + VERSIONED)
    result = Orchestrator(Config(project_root=tmp_path / "app", output_dir=tmp_path / "out", resume=False)).run()
    paths = sorted(api["path"] for rec in result.kb.module_records.values() for api in rec["apis"])
    assert paths == ["/api/v1/users", "/api/v2/users"]
    tested = {tc["related_api"] for tc in result.kb.test_cases}
    assert {"GET /api/v1/users", "GET /api/v2/users"} <= tested


# ----------------------------------------------------------------------------- 3. one-line controller declarations
def test_a_controller_declared_on_one_line_keeps_its_prefix_and_handlers():
    java = '''
@RequestMapping("/api/items")
@RestController public class ItemController {
    @GetMapping("/{id}") public Item one(@PathVariable Long id) { return service.one(id); }
    public record CreateRequest(String name) {}
}'''
    kotlin = '''
@RestController @RequestMapping("/api/tags") class TagController(private val service: TagService) {
    @GetMapping fun all(): List<Tag> = service.all()
}'''
    found = _endpoints({"ItemController.java": java, "TagController.kt": kotlin}, {})
    assert ("GET", "/api/items/{id}") in found
    assert ("GET", "/api/tags") in found


def test_an_inner_record_after_the_handlers_does_not_hide_them():
    java = '''
@RestController
@RequestMapping("/api/notes")
@PreAuthorize("hasRole('USER')")
public class NoteController {
    @GetMapping public List<Note> all() { return service.all(); }
    @DeleteMapping("/{id}") @PreAuthorize("hasRole('ADMIN')") public void delete(@PathVariable Long id) { service.delete(id); }
    public record CreateNote(String text) {}
}'''
    found = _endpoints({"NoteController.java": java}, {})
    assert found[("GET", "/api/notes")]["roles"] == ["USER"]
    assert found[("DELETE", "/api/notes/{id}")]["roles"] == ["ADMIN"]


# ----------------------------------------------------------------------------- 4. denyAll endpoints
DENIED_APP = {
    "src/main/java/app/admin/AdminController.java": '''package app.admin;
@RestController
@RequestMapping("/admin")
public class AdminController {
    @PostMapping("/purge") public void purge() { service.purge(); }
}''',
    "src/main/java/app/SecurityConfig.java": '''package app;
public class SecurityConfig {
    @Bean SecurityFilterChain chain(HttpSecurity http) throws Exception {
        http.authorizeHttpRequests(a -> a.requestMatchers("/admin/purge").denyAll().anyRequest().authenticated());
        return http.build();
    }
}''',
}


def test_a_denied_endpoint_gets_only_refusal_tests(tmp_path):
    for rel, text in DENIED_APP.items():
        _write(tmp_path / "app", rel, text)
    result = Orchestrator(Config(project_root=tmp_path / "app", output_dir=tmp_path / "out", resume=False)).run()
    tests = [tc for tc in result.kb.test_cases if tc["related_api"] == "POST /admin/purge"]
    scenarios = " | ".join(tc["test_scenario"] for tc in tests)
    assert "is refused to every user" in scenarios
    assert "accepts a valid request" not in scenarios
    assert "invalid payload" not in scenarios
    api = next(a for rec in result.kb.module_records.values() for a in rec["apis"] if a["path"] == "/admin/purge")
    assert api["coverage_status"] == "Covered"


# ----------------------------------------------------------------------------- 5 and 6. workflows
def test_pascal_case_status_enums_are_workflows():
    assert _is_state_like("InvoiceStatus", ["Draft", "Issued", "PartiallyPaid", "Settled", "Voided"])
    assert _is_state_like("OrderStatus", ["DRAFT", "SUBMITTED", "IN_REVIEW"])
    assert not _is_state_like("Columns", ["code", "name", "Active", "Inactive", "flex", "center"])
    assert not _is_state_like("InvoiceStatus", ["Alpha", "beta", "GAMMA"])  # mixed styles are not an enum


def test_workflow_subjects():
    assert _workflow_subject("OrderStatus", []) == _workflow_subject("ORDER_STATUS", []) == "order"
    assert _workflow_subject("orders", []) == "order"
    assert _workflow_subject("PaymentStatus", []) == "payment"
    assert _workflow_subject("Status", ["invoice"]) == "invoice"
    assert _workflow_subject("STATUS_OPTIONS", ["project"]) == "project"  # a frontend list of the enum's values


WORKFLOW_APP = {
    "src/main/java/app/order/OrderStatus.java": "package app.order;\npublic enum OrderStatus { PENDING, PAID, CANCELLED }",
    "src/main/java/app/payment/PaymentStatus.java": "package app.payment;\npublic enum PaymentStatus { PENDING, PAID, CANCELLED }",
    "frontend/src/order/orderStatus.ts": "export enum OrderStatus { Pending = 'PENDING', Paid = 'PAID', Cancelled = 'CANCELLED' }",
    "frontend/src/order/OrderForm.jsx": "const STATUS_OPTIONS = ['PENDING', 'PAID', 'CANCELLED'];\nexport default function OrderForm() {}",
}


def test_same_states_of_different_subjects_stay_two_workflows(tmp_path):
    for rel, text in WORKFLOW_APP.items():
        _write(tmp_path / "app", rel, text)
    result = Orchestrator(Config(project_root=tmp_path / "app", output_dir=tmp_path / "out", resume=False)).run()
    names = sorted(e.data["name"] for e in result.kb.evidence if e.kind == "workflow")
    assert names == ["OrderStatus", "PaymentStatus"]  # the frontend copy of OrderStatus is the same workflow


# ----------------------------------------------------------------------------- 7. NestJS enum roles
def test_enum_role_decorators_do_not_add_the_enum_name():
    assert _roles_in("@Roles(Role.Admin)") == ["Admin"]
    assert _roles_in("@Roles(Role.Admin, Role.Manager)") == ["Admin", "Manager"]
    assert _roles_in("@Roles('admin', 'user')") == ["admin", "user"]
    assert _roles_in("@Roles(ADMIN)") == ["ADMIN"]


# ----------------------------------------------------------------------------- 8. Kotlin expression bodies
KOTLIN_ITEMS = '''
@RestController
@RequestMapping("/items")
class ItemController(private val repo: ItemRepository) {
    @GetMapping("/{id}")
    fun get(@PathVariable id: Long): ResponseEntity<Item> = ResponseEntity.ok(repo.findById(id).get())

    @PostMapping
    fun create(@RequestBody item: Item): ResponseEntity<Item> {
        val saved = repo.save(item)
        return ResponseEntity.created(URI("/items/${saved.id}")).body(saved)
    }

    @DeleteMapping("/{id}")
    fun delete(@PathVariable id: Long): ResponseEntity<Void> =
        ResponseEntity.noContent().build()
}'''


def test_kotlin_expression_bodies_keep_their_own_status():
    found = _endpoints({"ItemController.kt": KOTLIN_ITEMS}, {})
    assert found[("GET", "/items/{id}")]["status_code"] == 200
    assert found[("POST", "/items")]["status_code"] == 201
    assert found[("DELETE", "/items/{id}")]["status_code"] == 204


def test_an_interface_method_has_no_body():
    text = "interface Api {\n    fun list(): List<Item>\n\n    @GetMapping\n    fun other() { return 1 }\n}"
    assert _handler_body(text, text.index("\n", text.index("fun list")) + 1) == ""


# ----------------------------------------------------------------------------- 9. Suspense fallbacks
def test_a_suspense_fallback_is_not_the_page():
    out: list[Evidence] = []
    _scan_routes("src/App.jsx",
                 '<Routes>'
                 '<Route path="/orders" element={<Suspense fallback={<Spinner />}><Orders /></Suspense>} />'
                 '<Route path="/admin" element={<RequireAuth redirect={<Login />}><AdminPanel /></RequireAuth>} />'
                 '<Route path="/profile" element={<RequireAuth><Suspense fallback={<Spinner size="lg" />}><Profile /></Suspense></RequireAuth>} />'
                 '</Routes>', out)
    found = {e.data["path"]: (e.data["component"], e.data["guard"]) for e in out}
    assert found["/orders"] == ("Orders", "")
    assert found["/admin"] == ("AdminPanel", "RequireAuth")
    assert found["/profile"] == ("Profile", "RequireAuth")


# ----------------------------------------------------------------------------- 10. Flutter fields
def test_a_flutter_field_reads_only_its_own_settings():
    dart = '''
class SignUpForm extends StatelessWidget {
  Widget build(BuildContext context) => Column(children: [
    TextField(controller: nameController),
    TextFormField(
      decoration: InputDecoration(labelText: 'Email (work)'),
      keyboardType: TextInputType.emailAddress,
      validator: (v) => v == null ? 'Required' : null,
    ),
    TextField(decoration: InputDecoration(labelText: 'Nickname'), maxLength: 20),
  ]);
}'''
    out: list[Evidence] = []
    _scan_forms("lib/sign_up.dart", dart, out)
    fields = {e.data["label"]: e.data for e in out if e.kind == "field"}
    assert sorted(fields) == ["Email (work)", "Nickname"]  # the field without a label is not given the next one's
    assert fields["Email (work)"]["required"] == "Yes" and fields["Email (work)"]["html_type"] == "email"
    assert fields["Nickname"]["required"] == "Not evidenced" and fields["Nickname"]["max_length"] == 20
