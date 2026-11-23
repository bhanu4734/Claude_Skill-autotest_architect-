"""Difficult cases: unusual layouts, encodings, syntax errors, nested and registered routing, environment
references, binary files, oversized files and empty projects. Each case must produce a valid workbook and
the references in tests/reference_difficult.py. Note: these cases were also used while fixing the engine,
so they are regression guards rather than a held-out accuracy measure."""
import shutil
import tempfile
from pathlib import Path

import pytest

from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator
from autotest_architect.reporting.worksheet_builder import MAX_CELL, _clean
from conftest import FIXTURES
from reference_difficult import DIFFICULT
from validate_heldout import evaluate

CASES = sorted(DIFFICULT)
RUNS: dict = {}


@pytest.fixture(scope="module")
def scored():
    with tempfile.TemporaryDirectory() as tmp:
        for name in CASES:
            RUNS[name] = evaluate(name, DIFFICULT[name], Path(tmp), FIXTURES / "difficult")
        yield RUNS


@pytest.mark.parametrize("name", CASES)
def test_every_difficult_case_produces_a_valid_workbook(scored, name):
    assert scored[name]["workbook_valid"] is True, scored[name]["workbook_issues"]


@pytest.mark.parametrize("name", CASES)
def test_expected_items_are_all_found(scored, name):
    for dimension, result in scored[name]["scores"].items():
        if dimension.endswith("forbidden") or dimension == "forbidden_paths":
            continue
        if result["expected"]:
            assert result["recall"] == 1.0, f"{name} {dimension} missed {result['missed']}"


@pytest.mark.parametrize("name", CASES)
def test_nothing_forbidden_is_reported(scored, name):
    for dimension, result in scored[name]["scores"].items():
        if dimension.endswith("forbidden") or dimension == "forbidden_paths":
            assert not result["extra"], f"{name} {dimension}: {result['extra']}"


@pytest.mark.parametrize("name", CASES)
def test_extra_items_are_not_reported_as_false_positives(scored, name):
    for dimension, result in scored[name]["scores"].items():
        if dimension.endswith("forbidden") or dimension == "forbidden_paths" or not result["found"]:
            continue
        assert result["precision"] == 1.0 or dimension in ("limitation_reported",), \
            f"{name} {dimension} has false positives: {result['extra']}"


def test_empty_project_completes_and_reports_no_source(tmp_path):
    project = tmp_path / "empty"
    project.mkdir()
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert result.workbook_valid is True
    assert result.kb.modules == []
    assert any("No frontend" in lim or "No backend" in lim for lim in result.kb.limitations)


def test_oversized_file_is_skipped_with_a_reason(tmp_path):
    project = tmp_path / "big"
    project.mkdir()
    (project / "app.py").write_text("from flask import Flask\napp = Flask(__name__)\n", encoding="utf-8")
    (project / "huge.py").write_text("X = 1\n" * 300_000, encoding="utf-8")  # about 1.8 MB
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert any("oversized" in lim and "huge.py" in lim for lim in result.kb.limitations)
    assert result.workbook_valid is True


def test_cell_text_is_stripped_of_characters_excel_refuses():
    assert _clean("ab\x0bcd\x00e") == "abcde"


def test_long_cell_text_is_truncated_within_excel_limits():
    text = _clean("x" * (MAX_CELL + 5000))
    assert len(text) <= MAX_CELL
    assert "truncated" in text


def test_a_failing_parser_does_not_stop_the_run(tmp_path, monkeypatch):
    from autotest_architect.discovery import backend_discovery

    def broken_parser(*args, **kwargs):
        raise RuntimeError("simulated parser failure")

    monkeypatch.setattr(backend_discovery, "_scan_python", broken_parser)
    project = tmp_path / "monorepo"
    shutil.copytree(FIXTURES / "difficult" / "monorepo_dist_noise", project)
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert any("backend/app.py" in lim and "simulated parser failure" in lim for lim in result.kb.limitations)
    assert result.workbook_valid is True
    assert any(e.kind == "route" for e in result.kb.evidence)  # the frontend analysis still ran


def test_cli_exit_code_is_zero_for_a_docs_only_project(tmp_path):
    from autotest_architect.cli import main
    project = tmp_path / "docs"
    shutil.copytree(FIXTURES / "difficult" / "docs_only", project)
    assert main(["--project", str(project), "--explanations", "no", "--fresh"]) == 0
