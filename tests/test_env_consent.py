""".env files are read only when the user says yes. Their values are never written to any output."""
from pathlib import Path

import pytest
from openpyxl import load_workbook

from autotest_architect.cli import main as cli_main
from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator

SECRET = "Super-Secret-Value-7741"
ENV_TEXT = f"PORT=4000\nDATABASE_PASSWORD={SECRET}\nAPI_KEY=abc-123-key\n"
APP = "from flask import Flask\napp = Flask(__name__)\n@app.get('/health')\ndef health():\n    return {'ok': 1}\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "svc"
    root.mkdir()
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / ".env").write_text(ENV_TEXT, encoding="utf-8")
    return root


def _outputs_text(result) -> str:
    parts = []
    out = result.output_dir.parent
    for path in out.rglob("*"):
        if path.is_file() and path.suffix in (".html", ".txt", ".json", ".mmd", ".log"):
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
    workbook = load_workbook(result.kb.run["workbook"]["path"])
    for ws in workbook.worksheets:
        for row in ws.iter_rows(values_only=True):
            parts.extend(str(v) for v in row if v is not None)
    return "\n".join(parts)


def test_env_contents_are_not_read_by_default(project, tmp_path):
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert not result.kb.secret_findings
    assert SECRET not in _outputs_text(result)


def test_env_contents_are_read_only_when_allowed_and_values_stay_masked(project, tmp_path):
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False,
                                 read_env=True)).run()
    keys = {f["key"] for f in result.kb.secret_findings}
    assert "DATABASE_PASSWORD" in keys
    assert SECRET not in _outputs_text(result)


def test_skipped_env_files_are_reported_as_a_limitation(project, tmp_path):
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert any("Environment file" in lim and "not read" in lim for lim in result.kb.limitations)


def test_cli_defaults_to_not_reading_env(project, tmp_path):
    out = tmp_path / "cli_out"
    assert cli_main(["--project", str(project), "--output", str(out), "--explanations", "no", "--fresh"]) == 0
    text = " ".join(p.read_text(encoding="utf-8", errors="replace") for p in out.rglob("*.txt"))
    assert SECRET not in text
