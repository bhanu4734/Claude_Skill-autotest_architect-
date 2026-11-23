"""The interactive report and the workbook must report the same numbers."""
import json

import pytest
from openpyxl import load_workbook

from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator
from autotest_architect.reporting.excel_generator import TESTS
from conftest import FIXTURES


@pytest.fixture(scope="module", params=["crud_flask", "spring_angular"])
def run(request, tmp_path_factory):
    out = tmp_path_factory.mktemp(f"consistency_{request.param}")
    return Orchestrator(Config(project_root=FIXTURES / request.param, output_dir=out, resume=False)).run()


def _report_summary(run):
    html = (run.output_dir.parent / "index.html").read_text(encoding="utf-8")
    payload = html.split('id="report-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    return json.loads(payload.replace("<\\/", "</"))


def test_report_and_workbook_count_the_same_tests_and_flows(run):
    data = _report_summary(run)
    wb = load_workbook(run.kb.run["workbook"]["path"])
    ws = wb[TESTS]
    header = next(r for r in ws.iter_rows() if any(c.value == "Test Case ID" for c in r))[0].row
    test_rows = sum(1 for r in range(header + 1, ws.max_row + 1) if ws.cell(row=r, column=1).value not in (None, "—"))
    assert data["summary"]["tests"] == test_rows == len(run.kb.test_cases)
    assert data["summary"]["flows"] == len(run.kb.flows)


def test_report_and_workbook_agree_on_coverage_gaps(run):
    data = _report_summary(run)
    assert data["summary"]["gaps"] == len(run.kb.coverage.get("gaps", []))
    assert data["summary"]["open_questions"] == len(run.kb.open_questions)
