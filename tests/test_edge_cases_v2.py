"""Edge cases found in the code review: naming, matching, access rules, success codes, tables, secrets and resume."""
import json
from pathlib import Path

from autotest_architect.config import Config
from autotest_architect.discovery.backend_discovery import _apply_spring_security, _scan_jvm
from autotest_architect.discovery.common import import_resolves_to, singular, table_key
from autotest_architect.discovery.database_discovery import _parse_jvm, _parse_sql, _resolve_class_references
from autotest_architect.discovery.frontend_discovery import _anchor_page, _scan_api_calls, _scan_routes
from autotest_architect.discovery.go_backend import normalize_table
from autotest_architect.discovery.module_builder import endpoint_index, endpoint_lookup, route_key
from autotest_architect.discovery.repository_discovery import ProjectInventory, _record_secrets, _record_yaml_secrets
from autotest_architect.discovery.structure_analysis import CLASS_DECL, _parse_class
from autotest_architect.discovery.workflow_analysis import _enum_candidates
from autotest_architect.orchestrator import Orchestrator


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ----------------------------------------------------------------------------- names and matching
def test_table_key_merges_one_table_and_keeps_different_tables_apart():
    assert table_key("categories") == table_key("Category") == table_key("category")
    assert table_key("sales_order_items") == table_key("SalesOrderItem")
    assert table_key("purchase_orders") != table_key("purchase_order_items")


def test_singular_handles_words_ending_in_s():
    assert [singular(w) for w in ("statuses", "series", "addresses", "categories", "orders")] == \
        ["status", "series", "address", "category", "order"]


def test_imports_with_an_extension_resolve():
    assert import_resolves_to("src/services/api.js", "src/services/api.js")
    assert import_resolves_to("src/services/api", "src/services/api.js")


def test_routes_match_across_api_prefixes_and_any_method():
    assert route_key("/api/v1/orders/{id}") == route_key("/orders/:x") == "/orders/{}"
    endpoints = endpoint_index([("ANY", "/orders", "EP-1")])
    assert endpoint_lookup(endpoints, "POST", "/api/orders") == "EP-1"


def test_gorm_tables_are_pluralised_like_gorm():
    assert [normalize_table(n) for n in ("Category", "Address", "Box", "OrderItem")] == \
        ["categories", "addresses", "boxes", "order_items"]


# ----------------------------------------------------------------------------- Spring
CONTROLLER = '''
/** This class handles products. A record of changes is kept. */
@RestController
@RequestMapping(value = "/products", produces = "application/json")
@PreAuthorize("hasAnyRole('ADMIN','MANAGER')")
public class ProductController {
    @GetMapping(produces = "application/json")
    public List<Product> all() { return ResponseEntity.ok(service.all()); }

    @GetMapping(value = {"/{id}", "/by-id/{id}"})
    @PreAuthorize("permitAll()")
    public Product one(@PathVariable Long id) { return service.one(id); }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public Product create(@RequestBody ProductRequest r) { return service.create(r); }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@PathVariable Long id) {
        service.delete(id);
        return ResponseEntity.noContent().build();
    }
}
'''
SECURITY = '''
http.authorizeHttpRequests(auth -> auth
    .requestMatchers(new AntPathRequestMatcher("/public/health")).permitAll()
    .requestMatchers(HttpMethod.POST, "/public/**").access(new WebExpressionAuthorizationManager("hasRole('UPLOADER')"))
    .requestMatchers("/admin/**").denyAll()
    .anyRequest().authenticated());
web.ignoring().requestMatchers("/public/docs");
'''
PUBLIC = '''
@RestController
@RequestMapping("/public")
public class InfoController {
    @GetMapping("/health") public String health() { return "ok"; }
    @GetMapping("/docs") public String docs() { return "x"; }
    @PostMapping("/upload") public ResponseEntity<String> upload() { return ResponseEntity.status(HttpStatus.CREATED).body("x"); }
}
'''


def _spring():
    out = []
    _scan_jvm("ProductController.java", CONTROLLER, out)
    _scan_jvm("InfoController.java", PUBLIC, out)
    _apply_spring_security(out, {"SecurityConfig.java": SECURITY})
    return {(e.data["method"], e.data["path"]): e.data for e in out if e.kind == "endpoint"}


def test_spring_paths_ignore_produces_and_keep_every_path():
    found = _spring()
    assert ("GET", "/products") in found
    assert ("GET", "/products/{id}") in found and ("GET", "/products/by-id/{id}") in found


def test_spring_access_from_annotations_and_security_rules():
    found = _spring()
    assert found[("GET", "/products")]["roles"] == ["ADMIN", "MANAGER"]  # class-level hasAnyRole
    assert found[("GET", "/products/{id}")]["auth"] == "No"            # permitAll() on the handler
    assert found[("GET", "/public/health")]["auth"] == "No"            # nested AntPathRequestMatcher
    assert found[("GET", "/public/docs")]["auth"] == "No"              # web.ignoring()
    assert found[("POST", "/public/upload")]["roles"] == ["UPLOADER"]  # access(...)


def test_spring_success_status_is_read_from_the_code():
    found = _spring()
    assert found[("GET", "/products")]["status_code"] == 200
    assert found[("POST", "/products")]["status_code"] == 201
    assert found[("DELETE", "/products/{id}")]["status_code"] == 204
    assert found[("POST", "/public/upload")]["status_code"] == 201


# ----------------------------------------------------------------------------- tables
JPA = '''
@Entity
@Table(name = "sales_orders")
public class SalesOrder {
    @Id private Long id;
    @Column(nullable = false, unique = true) private String orderNumber;
    private String notes;
    @ManyToOne @JoinColumn(name = "customer_id", nullable = false) private Customer customer;
    @OneToMany(mappedBy = "order") private List<SalesOrderItem> items;
    @Transient private BigDecimal total;
}
@Entity
data class Customer(@Id val id: Long? = null, @Column(nullable = false) val fullName: String)
'''
SQL = '''
CREATE TABLE customers (id BIGINT PRIMARY KEY, full_name VARCHAR(100) NOT NULL, email VARCHAR(100));
ALTER TABLE customers ADD UNIQUE (email);
'''


def test_jpa_columns_tables_and_foreign_keys():
    out = []
    _parse_jvm("SalesOrder.java", JPA, out)
    _parse_sql("schema.sql", SQL, out)
    _resolve_class_references(out)
    order = next(e.data for e in out if e.data["name"] == "SalesOrder")
    assert order["table"] == "sales_orders"
    assert [c["name"] for c in order["columns"]] == ["id", "order_number", "notes", "customer_id"]
    assert order["foreign_keys"][0]["ref_table"] == "customers"  # the SQL name of class Customer's table
    customer = next(e.data for e in out if e.data["name"] == "Customer")
    assert customer["table"] == "customer" and "full_name" in customer["not_null_columns"]
    sql = next(e.data for e in out if e.data["technology"] == "SQL DDL")
    assert sql["unique_columns"] == ["email"]


def test_enums_with_constructor_arguments():
    java = 'enum OrderStatus implements X { PENDING("Pending"), PAID("Paid"); OrderStatus(String l) {} }'
    kotlin = 'enum class LeaveStatus(val label: String) { DRAFT("d"), APPROVED("a") }'
    assert _enum_candidates("A.java", java)[0][1] == ["PENDING", "PAID"]
    assert _enum_candidates("B.kt", kotlin)[0][1] == ["DRAFT", "APPROVED"]


# ----------------------------------------------------------------------------- frontend
def test_services_file_is_not_a_page_and_client_names_are_found():
    api = ("const api = axios.create({ baseURL: '/api' });\n"
           "export const ordersAPI = { list: () => api.get('/orders'), one: (id) => apiClient.get(`/orders/${id}`) };\n")
    out = []
    _scan_api_calls("src/services/api.js", api, out)
    _anchor_page("app_shell", "src/services/api.js", out, out, api)
    assert not any(e.kind == "page" for e in out)
    assert {e.data["path"] for e in out if e.kind == "api_call"} == {"/orders", "/orders/{param}"}
    server = []
    _scan_api_calls("server/routes.js", "apiRouter.get('/health', h); router.post('/x', h);", server)
    assert not server


def test_route_guards_are_recorded():
    out = []
    _scan_routes("src/App.jsx", '<Routes><Route path="/admin" element={<RequireAuth><AdminPanel /></RequireAuth>} />'
                 '<Route path="/login" element={<PublicRoute><Login /></PublicRoute>} /></Routes>', out)
    found = {e.data["path"]: (e.data["component"], e.data["guard"]) for e in out}
    assert found["/admin"] == ("AdminPanel", "RequireAuth")
    assert found["/login"] == ("Login", "PublicRoute")


def test_constructor_injection_in_kotlin_and_nestjs():
    kotlin = "class OrderService(private val orderRepository: OrderRepository) { fun all() { orderRepository.findAll() } }"
    nest = "export class UsersService { constructor(private readonly usersRepository: UsersRepository) {} }"
    for lang, text in (("Kotlin", kotlin), ("TypeScript", nest)):
        info = _parse_class(text, "x", lang, next(CLASS_DECL.finditer(text)))
        assert info["fields"][0]["type"] in ("OrderRepository", "UsersRepository")


# ----------------------------------------------------------------------------- secrets
def test_secrets_keep_their_full_names():
    inv = ProjectInventory(name="x", root=".")
    _record_yaml_secrets(inv, "spring:\n  datasource:\n    password: s3cret\njwt:\n  secret: ${JWT}\n", "application.yml")
    _record_secrets(inv, '{"ApiKey": "k-123"}', "appsettings.json")
    assert {s["key"] for s in inv.secret_findings} == {"spring.datasource.password", "ApiKey"}
    assert all(s["value"] == "********" for s in inv.secret_findings)


# ----------------------------------------------------------------------------- end to end
SERVICE_INTERFACE_APP = {
    "src/main/java/app/controller/OrderController.java": '''package app.controller;
@RestController
@RequestMapping("/orders")
public class OrderController {
    private final OrderService orderService;
    public OrderController(OrderService orderService) { this.orderService = orderService; }
    @GetMapping
    public List<Order> all() { return orderService.all(); }
}''',
    "src/main/java/app/service/OrderService.java": "package app.service;\npublic interface OrderService { List<Order> all(); }",
    "src/main/java/app/service/OrderServiceImpl.java": '''package app.service;
@Service
public class OrderServiceImpl implements OrderService {
    private final OrderRepository orderRepository;
    public OrderServiceImpl(OrderRepository orderRepository) { this.orderRepository = orderRepository; }
    public List<Order> all() { return orderRepository.findAll(); }
}''',
    "src/main/java/app/repository/OrderRepository.java":
        "package app.repository;\npublic interface OrderRepository extends JpaRepository<Order, Long> {}",
    "src/main/java/app/entity/Order.java":
        "package app.entity;\n@Entity\n@Table(name = \"orders\")\npublic class Order {\n  @Id private Long id;\n  private String code;\n}",
}


def test_flow_goes_through_a_service_interface_to_the_table(tmp_path):
    for rel, text in SERVICE_INTERFACE_APP.items():
        _write(tmp_path / "app", rel, text)
    result = Orchestrator(Config(project_root=tmp_path / "app", output_dir=tmp_path / "out", resume=False)).run()
    flow = next(f for f in result.kb.flows if f["title"] == "GET /orders")
    assert flow["tables"] == ["orders"]
    assert any(s["label"] == "OrderServiceImpl.all()" for s in flow["steps"])


def test_resume_reanalyses_when_the_tool_changed(tmp_path):
    for rel, text in SERVICE_INTERFACE_APP.items():
        _write(tmp_path / "app", rel, text)
    config = dict(project_root=tmp_path / "app", output_dir=tmp_path / "out")
    Orchestrator(Config(**config, resume=False)).run()
    second = Orchestrator(Config(**config, resume=True)).run()
    assert second.reused_modules  # nothing changed: completed modules are reused
    inventory = tmp_path / "out" / "technical" / "discovery_inventory.json"
    data = json.loads(inventory.read_text(encoding="utf-8"))
    data["run"]["analysis_fingerprint"] = "older-version"
    inventory.write_text(json.dumps(data), encoding="utf-8")
    third = Orchestrator(Config(**config, resume=True)).run()
    assert not third.reused_modules  # records made by other code are never reused
