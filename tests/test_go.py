"""Go backend: net/http and router routes, GORM entities, and the modules and tests they produce."""
import pytest

from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator
from conftest import FIXTURES


@pytest.fixture(scope="module")
def go_run(tmp_path_factory):
    return Orchestrator(Config(project_root=FIXTURES / "go_gorm_api", output_dir=tmp_path_factory.mktemp("go"),
                               resume=False)).run()


def _endpoints(run):
    return {(e.data["method"], e.data["path"]): e for e in run.kb.evidence if e.kind == "endpoint"}


def test_go_1_22_and_net_http_routes_are_found(go_run):
    endpoints = _endpoints(go_run)
    assert ("POST", "/api/orders") in endpoints
    assert ("GET", "/api/orders/{id}") in endpoints or ("GET", "/api/orders/{id}") in endpoints or \
        any(m == "GET" and p.startswith("/api/orders") for m, p in endpoints)


def test_router_style_routes_are_found_with_their_methods(go_run):
    endpoints = _endpoints(go_run)
    assert ("DELETE", "/api/items/:id") in endpoints
    assert ("GET", "/api/items") in endpoints


def test_handler_names_are_recorded_without_package_prefix(go_run):
    endpoints = _endpoints(go_run)
    assert endpoints[("POST", "/api/orders")].data["handler"] == "CreateOrder"


def test_gorm_struct_becomes_a_table_with_its_columns(go_run):
    entities = {e.data["name"]: e for e in go_run.kb.evidence if e.kind == "entity"}
    assert "Order" in entities and "OrderItem" in entities
    order = entities["Order"].data
    assert order["table"] == "orders"
    assert {c["name"] for c in order["columns"]} >= {"id", "reference", "total"}
    assert order["primary_keys"] == ["id"]
    assert entities["OrderItem"].data["table"] == "order_items"


def test_go_endpoints_produce_modules_and_api_tests(go_run):
    assert go_run.kb.modules
    api_tests = [t for t in go_run.kb.test_cases if t["test_category"] == "API"]
    assert api_tests, "endpoints found in Go must produce API test cases"
    assert go_run.workbook_valid
