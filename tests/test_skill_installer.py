"""The bundled skill installer: install, update, refuse, force, uninstall and dry runs."""
import hashlib
import json
import shutil

import pytest

from autotest_architect import skill_installer as installer
from autotest_architect.cli import main as cli_main


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def target(tmp_path):
    return tmp_path / "project" / ".claude" / "skills" / installer.SKILL_NAME


def test_bundle_contains_the_skill_and_every_reference():
    root = installer.bundle_root()
    assert (root / "SKILL.md").is_file()
    names = installer.bundled_files(root)
    assert "SKILL.md" in names
    assert sum(1 for n in names if n.startswith("references/")) == 11


def test_fresh_install_copies_every_bundled_file_and_records_hashes(target):
    plan = installer.install(target)
    assert plan.action == "install"
    root = installer.bundle_root()
    for rel in installer.bundled_files(root):
        assert _sha(target / rel) == _sha(root / rel)
    manifest = json.loads((target / installer.MANIFEST_NAME).read_text(encoding="utf-8"))
    assert set(manifest["files"]) == set(installer.bundled_files(root))


def test_dry_run_changes_nothing(target):
    plan = installer.install(target, dry_run=True)
    assert plan.action == "install" and plan.files
    assert not target.exists()


def test_existing_folder_not_created_by_us_is_refused_then_replaced_with_force(target):
    target.mkdir(parents=True)
    (target / "my-notes.md").write_text("mine", encoding="utf-8")
    assert installer.install(target).action == "refuse"
    assert (target / "my-notes.md").read_text(encoding="utf-8") == "mine"
    assert installer.install(target, force=True).action == "install"
    assert (target / "SKILL.md").is_file()


def test_update_removes_files_the_new_version_no_longer_ships(target):
    installer.install(target)
    manifest_path = target / installer.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"].append("references/old-removed.md")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    (target / "references" / "old-removed.md").write_text("old", encoding="utf-8")
    assert installer.install(target).action == "update"
    assert not (target / "references" / "old-removed.md").exists()


def test_uninstall_removes_only_installed_files_and_keeps_user_files(target):
    installer.install(target)
    (target / "my-notes.md").write_text("mine", encoding="utf-8")
    plan = installer.uninstall(target)
    assert plan.action == "uninstall"
    assert not (target / "SKILL.md").exists()
    assert (target / "my-notes.md").read_text(encoding="utf-8") == "mine"
    assert not (target / installer.MANIFEST_NAME).exists()


def test_uninstall_when_nothing_is_installed_changes_nothing(target):
    plan = installer.uninstall(target)
    assert plan.action == "nothing"
    assert not target.exists()


def test_uninstall_removes_empty_folders_it_left_behind(tmp_path):
    project = tmp_path / "project"
    target = project / ".claude" / "skills" / installer.SKILL_NAME
    installer.install(target)
    installer.uninstall(target)
    assert not (project / ".claude").exists()


def test_cli_install_and_uninstall_for_a_project(tmp_path, capsys):
    project = tmp_path / "proj"
    project.mkdir()
    assert cli_main(["install-skill", "--scope", "project", "--project", str(project)]) == 0
    assert (project / ".claude" / "skills" / installer.SKILL_NAME / "SKILL.md").is_file()
    assert cli_main(["uninstall-skill", "--scope", "project", "--project", str(project)]) == 0
    assert not (project / ".claude").exists()


def test_cli_project_scope_needs_a_project(capsys):
    assert cli_main(["install-skill", "--scope", "project"]) == 2


def test_cli_refusal_returns_nonzero(tmp_path):
    project = tmp_path / "proj"
    folder = project / ".claude" / "skills" / installer.SKILL_NAME
    folder.mkdir(parents=True)
    assert cli_main(["install-skill", "--scope", "project", "--project", str(project)]) == 1
    shutil.rmtree(folder)
