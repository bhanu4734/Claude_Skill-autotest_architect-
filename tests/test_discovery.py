"""Phase 2 tests: discovery quality against hand-written reference inventories, read-only safety,
secret masking and resumability."""
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from autotest_architect.config import OUTPUT_DIR_NAME, Config
from autotest_architect.orchestrator import Orchestrator
from reference_inventory import REFERENCE
from conftest import FIXTURES, norm_path

FIXTURE_NAMES = sorted(REFERENCE)


def _run(project: Path, output: Path, resume: bool = False):
    return Orchestrator(Config(project_root=project, output_dir=output, resume=resume)).run()


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    base = tmp_path_factory.mktemp("discovery")
    out = {}
    for name in FIXTURE_NAMES:
        out[name] = _run(FIXTURES / name, base / name)
    return out


def _endpoints(kb):
    return {(a["method"], norm_path(a["path"])) for rec in kb.module_records.values() for a in rec["apis"]}


def _recall(expected: set, actual: set) -> float:
    return len(expected & actual) / len(expected) if expected else 1.0


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_module_discovery_matches_reference(results, name):
    kb = results[name].kb
    found = {m.key for m in kb.modules}
    assert found == REFERENCE[name]["modules"], f"modules differ: found {found}"


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_endpoint_recall_and_precision(results, name):
    expected = {(m, norm_path(p)) for m, p in REFERENCE[name]["endpoints"]}
    found = _endpoints(results[name].kb)
    assert _recall(expected, found) == 1.0, f"missing endpoints: {expected - found}"
    assert found <= expected, f"unexpected endpoints (false positives): {found - expected}"


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_authentication_evidence(results, name):
    expected = {(m, norm_path(p)) for m, p in REFERENCE[name]["auth_yes"]}
    kb = results[name].kb
    found = {(a["method"], norm_path(a["path"])) for rec in kb.module_records.values()
             for a in rec["apis"] if a["auth_required"] == "Yes"}
    assert expected <= found, f"auth not detected for {expected - found}"


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_entity_and_rule_recall(results, name):
    kb = results[name].kb
    entities = {e["table"] for rec in kb.module_records.values() for e in rec["entities"]} | \
               {e["name"] for rec in kb.module_records.values() for e in rec["entities"]}
    assert _recall(REFERENCE[name]["entities"], entities) >= 0.99, \
        f"missing entities: {REFERENCE[name]['entities'] - entities}"
    rules = {r["text"] for rec in kb.module_records.values() for r in rec["rules"]}
    assert REFERENCE[name]["rules"] <= rules, f"missing rules: {REFERENCE[name]['rules'] - rules}"


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_field_recall(results, name):
    kb = results[name].kb
    fields = {(f["form_name"], f["name"]) for rec in kb.module_records.values() for f in rec["fields"]}
    expected = REFERENCE[name]["fields"]
    if expected:
        assert _recall(expected, fields) >= 0.9, f"missing fields: {expected - fields}"


def test_workflow_states_from_enum_and_check_constraint(results):
    kb = results["spring_angular"].kb
    states = {s for rec in kb.module_records.values() for w in rec["workflows"] for s in w["states"]}
    assert REFERENCE["spring_angular"]["workflow_states"] <= states
    kb2 = results["crud_flask"].kb
    states2 = {s for rec in kb2.module_records.values() for w in rec["workflows"] for s in w["states"]}
    assert REFERENCE["crud_flask"]["workflow_states"] <= states2


def test_secrets_are_reported_masked_and_values_never_stored(results):
    kb = results["spring_angular"].kb
    assert kb.secret_findings, "password in application.yml should be detected"
    assert all(f["value"] == "********" for f in kb.secret_findings)
    serialised = json.dumps(kb.to_dict())
    assert "Sup3rSecret-example" not in serialised
    crud = results["crud_flask"].kb
    assert {f["key"] for f in crud.secret_findings} == REFERENCE["crud_flask"]["secrets"]
    assert "dev-only-not-for-production" not in json.dumps(crud.to_dict())


def test_frontend_absent_is_reported_as_limitation(results):
    kb = results["erp_django"].kb
    assert any("frontend" in lim.lower() for lim in kb.limitations)


def test_unanalysed_languages_are_reported():
    # fixtures contain no Go/Ruby/PHP; add one in a temp project to confirm the limitation is reported
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "proj"
        project.mkdir()
        (project / "main.go").write_text("package main\nfunc main(){}\n", encoding="utf-8")
        result = _run(project, Path(tmp) / "out")
        assert any("Go" in lim for lim in result.kb.limitations)


def test_read_only_target_and_default_output_excluded(tmp_path):
    project = tmp_path / "target-app"
    shutil.copytree(FIXTURES / "crud_flask", project)

    def digest(root: Path):
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*") if p.is_file()}

    before = digest(project)
    _run(project, project / OUTPUT_DIR_NAME)
    first_outputs = set(digest(project)) - set(before)
    assert all(p.startswith(OUTPUT_DIR_NAME + "/") for p in first_outputs)
    # second run must not treat its own output as application evidence
    _run(project, project / OUTPUT_DIR_NAME, resume=True)
    after = digest(project)
    for path, value in before.items():
        assert after[path] == value, f"source file modified: {path}"


def test_resume_reuses_completed_modules_only(tmp_path):
    project = FIXTURES / "crud_flask"
    first = _run(project, tmp_path / "out", resume=False)
    assert first.processed_modules
    second = _run(project, tmp_path / "out", resume=True)
    assert "employee" in second.reused_modules          # Completed and unchanged
    assert set(second.processed_modules) == {"department", "leave"}   # Partially Analysed never reused
    assert json.loads((tmp_path / "out" / "technical" / "progress_manifest.json").read_text(encoding="utf-8"))["modules"]


def test_resume_reprocesses_module_when_its_file_changes(tmp_path):
    project = tmp_path / "app"
    shutil.copytree(FIXTURES / "crud_flask", project)
    _run(project, tmp_path / "out", resume=False)
    service = project / "services" / "employee_service.py"
    service.write_text(service.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    second = _run(project, tmp_path / "out", resume=True)
    assert "employee" in second.processed_modules
