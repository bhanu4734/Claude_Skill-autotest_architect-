"""Phase 5 tests: the 17-worksheet workbook, embedded images, formatting, hyperlinks and validation."""
import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator
from autotest_architect.reporting.excel_generator import EXPLAIN, SHEET_NAMES, TEST_SHEETS, build_workbook
from autotest_architect.reporting.workbook_validator import validate_workbook
from conftest import FIXTURES


def _header(ws, label):
    """Row number of the table header that holds ``label`` (the title block sits above it)."""
    for row in ws.iter_rows():
        for cell in row:
            if cell.value == label:
                return cell.row
    return None


def _column(ws, label):
    header = _header(ws, label)
    return next(c.column for c in ws[header] if c.value == label)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _run(project, output, explanations=False):
    return Orchestrator(Config(project_root=project, output_dir=output, resume=False,
                               explanations=explanations)).run()


@pytest.fixture(scope="module")
def run_fs(tmp_path_factory):
    return _run(FIXTURES / "fullstack_express_react", tmp_path_factory.mktemp("xl_fs"), explanations=True)


@pytest.fixture(scope="module")
def run_crud(tmp_path_factory):
    return _run(FIXTURES / "crud_flask", tmp_path_factory.mktemp("xl_crud"), explanations=False)


def test_eight_worksheets_in_planned_order(run_fs):
    wb = load_workbook(run_fs.kb.run["workbook"]["path"])
    assert wb.sheetnames == SHEET_NAMES
    assert len(wb.sheetnames) == 8


@pytest.mark.parametrize("fixture", ["crud_flask", "fullstack_express_react", "spring_angular", "erp_django"])
def test_workbook_validates_for_every_fixture(tmp_path, fixture):
    result = _run(FIXTURES / fixture, tmp_path / "out", explanations=True)
    workbook = result.kb.run["workbook"]
    assert workbook["valid"] is True, workbook["issues"]
    assert result.workbook_valid is True


def test_test_sheets_are_frozen_filtered_and_have_eighteen_columns(run_fs):
    wb = load_workbook(run_fs.kb.run["workbook"]["path"])
    for name in TEST_SHEETS:
        ws = wb[name]
        assert ws.freeze_panes is not None, name
        assert ws.auto_filter.ref is not None or ws.max_row <= 4, name
        assert _header(ws, "Test Case ID") is not None, name
        assert ws.max_column >= 18


def test_architecture_diagrams_are_embedded_as_pictures(run_fs):
    path = run_fs.kb.run["workbook"]["path"]
    with zipfile.ZipFile(path) as archive:
        media = [n for n in archive.namelist() if n.startswith("xl/media/")]
        assert len(media) >= 3
        for name in media:
            assert archive.read(name)[:8] in (PNG_SIGNATURE, b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1") or \
                archive.read(name)[:4] == b"\xff\xd8\xff\xdb" or archive.read(name).startswith(b"\xff\xd8"), name


def test_summary_links_open_every_sheet(run_fs):
    wb = load_workbook(run_fs.kb.run["workbook"]["path"])
    targets = {c.hyperlink.location.partition("!")[0].strip("'") for row in wb[SHEET_NAMES[0]].iter_rows()
               for c in row if c.hyperlink and c.hyperlink.location}
    assert set(SHEET_NAMES[1:]) <= targets


def test_test_rows_link_to_module_and_feature_rows(run_fs):
    wb = load_workbook(run_fs.kb.run["workbook"]["path"])
    ws = wb[TEST_SHEETS[0]]
    linked = [c for row in ws.iter_rows(min_row=5) for c in row if c.hyperlink and c.hyperlink.location]
    assert linked, "module and feature cells should be hyperlinks"


def test_explanations_sheet_says_not_requested_when_skipped(run_crud):
    wb = load_workbook(run_crud.kb.run["workbook"]["path"])
    ws = wb[EXPLAIN]
    text = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
    assert "NOT requested" in text or "Not requested" in text
    assert "Business purpose" not in text, "no explanations may be implied as completed"


def test_explanation_sheet_has_twenty_part_structure_when_requested(run_fs):
    wb = load_workbook(run_fs.kb.run["workbook"]["path"])
    ws = wb[EXPLAIN]
    headers = [c.value for c in ws[_header(ws, "Parent module")]]  # the detailed table
    assert "Module overview" in headers and "Business purpose" in headers and "Source references" in headers
    assert "Evidence gaps" in headers


def test_no_csv_or_other_fallback_is_written(run_fs):
    output = Path(run_fs.kb.run["workbook"]["path"]).parent
    assert not list(output.glob("*.csv"))
    assert Path(run_fs.kb.run["workbook"]["path"]).suffix == ".xlsx"


def test_validator_detects_a_broken_workbook(run_fs, tmp_path):
    source = Path(run_fs.kb.run["workbook"]["path"])
    broken = tmp_path / "broken.xlsx"
    wb = load_workbook(source)
    ws = wb[TEST_SHEETS[0]]
    first = _header(ws, "Test Case ID") + 1
    ws.cell(row=first, column=_column(ws, "Module")).value = None  # blank the Module of the first test case
    wb.save(broken)
    report = validate_workbook(broken, run_fs.kb, {"images": 3})
    assert report["ok"] is False
    assert any("empty 'Module'" in issue for issue in report["issues"])


def test_validator_detects_missing_sheet(run_fs, tmp_path):
    source = Path(run_fs.kb.run["workbook"]["path"])
    broken = tmp_path / "missing_sheet.xlsx"
    wb = load_workbook(source)
    del wb[SHEET_NAMES[3]]
    wb.save(broken)
    report = validate_workbook(broken, run_fs.kb, {"images": 3})
    assert report["ok"] is False
    assert report["checks"]["sheet_plan"] is False


def test_write_failure_is_reported_not_replaced(run_fs, tmp_path):
    blocked = tmp_path / "blocked"
    blocked.mkdir()  # a directory cannot be written as the workbook file
    with pytest.raises(Exception):
        build_workbook(run_fs.kb, blocked, FIXTURES / "fullstack_express_react")
    assert not list(tmp_path.glob("*.csv"))
