"""Flows, component catalogue, module naming rules and the interactive report.

The flow tests use the Spring fixture, whose endpoint -> controller -> service -> repository -> table chain is
complete. The naming and secret rules are checked on small inline projects so each rule has a direct test."""
import json
import shutil
import subprocess

import pytest

from autotest_architect.config import OUTPUT_DIR_NAME, Config
from autotest_architect.discovery.common import chain_from_file
from autotest_architect.orchestrator import Orchestrator
from autotest_architect.reporting.html_report import build_graph
from conftest import FIXTURES

REPORT_LAYERS = ["Endpoint", "Controller", "Service", "Repository", "Table"]


@pytest.fixture(scope="module")
def spring(tmp_path_factory):
    out = tmp_path_factory.mktemp("flows_spring")
    return Orchestrator(Config(project_root=FIXTURES / "spring_angular", output_dir=out, resume=False)).run()


def _flow(result, method, path):
    return next(f for f in result.kb.flows if f["method"] == method and f["path"] == path)


def test_spring_flow_runs_from_endpoint_to_table_in_order(spring):
    flow = _flow(spring, "POST", "/api/v1/orders")
    layers = [s["layer"] for s in flow["steps"] if s["layer"] != "API call"]
    assert layers[:len(REPORT_LAYERS)] == REPORT_LAYERS, layers
    labels = [s["label"] for s in flow["steps"]]
    assert "OrderController.create()" in labels
    assert "OrderService.create()" in labels
    assert "OrderRepository.save()" in labels
    assert flow["tables"] == ["orders"]
    assert flow["completeness"].startswith("Complete from controller to table")


def test_every_step_names_a_real_file_and_line(spring):
    root = FIXTURES / "spring_angular"
    for flow in spring.kb.flows:
        for step in flow["steps"]:
            assert (root / step["file"]).exists(), step
            assert step["line"] >= 1


def test_catalogue_describes_controllers_services_and_tables(spring):
    catalogue = spring.kb.catalogue
    controller = next(c for c in catalogue if c["type"] == "Controller" and c["name"] == "OrderController")
    assert "create" in controller["summary"] and "OrderService" in controller["summary"]
    service = next(c for c in catalogue if c["type"] == "Service" and c["name"] == "OrderService")
    assert "orderRepository" in service["details"]["depends_on"] or "OrderRepository" in service["details"]["depends_on"]
    table = next(c for c in catalogue if c["type"] == "Table" and c["name"] == "orders")
    assert any(col["name"] == "reference" for col in table["details"]["columns"])


def test_graph_has_one_node_per_layer_position_and_connected_edges(spring):
    graph = build_graph(spring.kb.flows)
    keys = {n["id"] for n in graph["nodes"]}
    assert len(keys) == len(graph["nodes"])
    for edge in graph["edges"]:
        assert edge["from"] in keys and edge["to"] in keys
    columns = {n["layer"]: n["x"] for n in graph["nodes"]}
    assert columns["Endpoint"] < columns["Controller"] < columns["Service"] < columns["Repository"] < columns["Table"]


def test_output_folder_has_only_the_planned_top_level_entries(spring):
    top = sorted(p.name for p in spring.output_dir.parent.iterdir())
    assert "technical" in top and "index.html" in top and "README.txt" in top
    assert any(name.endswith(".xlsx") for name in top)
    assert not any(name.endswith((".json", ".log", ".mmd", ".png")) for name in top)


def test_report_html_embeds_flows_and_is_self_contained(spring):
    html = (spring.output_dir.parent / "index.html").read_text(encoding="utf-8")
    assert "__REPORT_DATA__" not in html
    assert "http://" not in html.replace("http://www.w3.org/2000/svg", "") and "https://" not in html
    payload = html.split('id="report-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    data = json.loads(payload.replace("<\\/", "</"))
    assert len(data["flows"]) == len(spring.kb.flows)
    assert data["summary"]["flows"] == len(spring.kb.flows)


def test_report_script_has_valid_javascript_syntax(spring, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    from autotest_architect.reporting.html_report import TEMPLATE
    html = TEMPLATE.read_text(encoding="utf-8")
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    file = tmp_path / "report.js"
    file.write_text(script, encoding="utf-8")
    result = subprocess.run([node, "--check", str(file)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_readme_explains_the_folder(spring):
    text = (spring.output_dir.parent / "README.txt").read_text(encoding="utf-8")
    assert "index.html" in text and "technical" in text
    assert "Nothing was executed" in text


# ------------------------------------------------------------------ naming rules (direct)
def test_java_package_root_never_becomes_a_module():
    assert chain_from_file("backend/src/main/java/com/hms/HospitalManagementSystemApplication.java") != ["hms"]


def test_service_class_is_named_by_its_own_file():
    assert chain_from_file("backend/src/main/java/com/hms/service/AppointmentService.java") == ["appointment"]


def test_enum_package_is_not_a_module():
    assert chain_from_file("backend/src/main/java/com/hms/entity/enums/AppointmentStatus.java")[0] == "appointment"
    assert "enum" not in chain_from_file("backend/src/main/java/com/hms/entity/enums/AppointmentStatus.java")


def test_shared_ui_component_is_not_a_module():
    assert chain_from_file("frontend/src/components/common/StatusChip.jsx") == []


def test_business_page_is_named_by_its_file():
    assert chain_from_file("frontend/src/pages/BillingPage.jsx") == ["billing"]


# ------------------------------------------------------------------ secrets and client base URLs (direct)
def test_secret_in_source_must_be_a_literal(tmp_path):
    project = tmp_path / "app"
    (project / "src").mkdir(parents=True)
    (project / "src" / "Auth.java").write_text(
        'public class Auth {\n  String password = "Literal-Secret-1";\n'
        '  String accessToken = jwtUtils.generateToken(user);\n}\n', encoding="utf-8")
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    keys = {f["key"] for f in result.kb.secret_findings}
    assert "password" in keys
    assert "accessToken" not in keys


def test_relative_api_paths_gain_the_base_url_of_the_client_they_import(tmp_path):
    project = tmp_path / "web"
    (project / "src" / "services").mkdir(parents=True)
    (project / "src" / "services" / "api.js").write_text(
        "import axios from 'axios';\nconst api = axios.create({ baseURL: '/api' });\nexport default api;\n", encoding="utf-8")
    (project / "src" / "services" / "index.js").write_text(
        "import api from './api';\nexport const orders = { list: () => api.get('/orders') };\n", encoding="utf-8")
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    calls = [e.data["path"] for e in result.kb.evidence if e.kind == "api_call"]
    assert "/api/orders" in calls


def test_cli_writes_only_the_report_folder(tmp_path):
    from autotest_architect.cli import main
    project = tmp_path / "proj"
    shutil.copytree(FIXTURES / "crud_flask", project)
    assert main(["--project", str(project), "--explanations", "no", "--fresh"]) == 0
    assert (project / OUTPUT_DIR_NAME / "index.html").exists()
    assert not (project / "autotest_architect_output").exists()
