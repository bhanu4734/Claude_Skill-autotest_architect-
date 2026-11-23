"""Safety guarantees: the analysed project is left untouched, secrets never reach the outputs, and a second run
reuses completed work instead of repeating it."""
import hashlib
import shutil
from pathlib import Path

from openpyxl import load_workbook

from autotest_architect.config import OUTPUT_DIR_NAME, Config
from autotest_architect.orchestrator import Orchestrator
from conftest import FIXTURES

SECRET = "Literal-Secret-Value-9913"


def _snapshot(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and OUTPUT_DIR_NAME not in p.relative_to(root).parts}


def _copy_project(tmp_path: Path, name: str) -> Path:
    project = tmp_path / name
    shutil.copytree(FIXTURES / name, project)
    (project / "src").mkdir(exist_ok=True)
    (project / "src" / "Leaky.java").write_text(
        f'public class Leaky {{\n  String password = "{SECRET}";\n}}\n', encoding="utf-8")
    return project


def test_analysis_never_changes_the_project_it_reads(tmp_path):
    project = _copy_project(tmp_path, "spring_angular")
    before = _snapshot(project)
    Orchestrator(Config(project_root=project, output_dir=None, resume=False)).run()
    assert _snapshot(project) == before, "the analysis must not modify, add or delete project files"


def test_only_the_report_folder_is_created_inside_the_project(tmp_path):
    project = _copy_project(tmp_path, "crud_flask")
    before_dirs = {p.name for p in project.iterdir()}
    Orchestrator(Config(project_root=project, output_dir=None, resume=False)).run()
    created = {p.name for p in project.iterdir()} - before_dirs
    assert created <= {OUTPUT_DIR_NAME}


def test_secret_values_never_appear_in_any_output(tmp_path):
    project = _copy_project(tmp_path, "spring_angular")
    result = Orchestrator(Config(project_root=project, output_dir=None, resume=False)).run()
    report_dir = result.output_dir.parent
    for path in report_dir.rglob("*"):
        if path.is_file() and path.suffix in (".html", ".txt", ".json", ".mmd", ".log"):
            assert SECRET not in path.read_text(encoding="utf-8", errors="replace"), path
    workbook = load_workbook(report_dir / "AutoTest_Architect_QA_Report.xlsx")
    for ws in workbook.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                assert SECRET not in str(cell.value or ""), f"{ws.title}!{cell.coordinate}"


def test_second_run_reuses_only_completed_modules(tmp_path):
    """Completed and unchanged modules are reused. A partly analysed module is always analysed again, so an
    incomplete result is never mistaken for a finished one."""
    project = _copy_project(tmp_path, "crud_flask")
    first = Orchestrator(Config(project_root=project, output_dir=None, resume=True)).run()
    second = Orchestrator(Config(project_root=project, output_dir=None, resume=True)).run()
    status = {rec["module_key"]: rec["status"] for rec in second.kb.module_records.values()}
    assert second.reused_modules, "completed, unchanged modules must be reused"
    assert all(status[key] == "Completed" for key in second.reused_modules)
    assert all(status[key] != "Completed" for key in second.processed_modules)
    assert set(first.kb.module_records) == set(second.kb.module_records)
