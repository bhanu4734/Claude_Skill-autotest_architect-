"""Installs, updates and removes the Claude Code skill that is bundled inside this package.

The skill files (SKILL.md and references/) ship inside the wheel under ``skill_bundle``, so installing the
package on another machine needs no copy of the source repository.

Safety rules:
  * A skill folder that was not created by this installer is never overwritten or deleted (unless --force).
  * Every install writes a manifest listing the files it placed. Updates and uninstalls only touch those files.
  * Dry runs report the plan and change nothing.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from autotest_architect import __version__

SKILL_NAME = "autotest-architect"
MANIFEST_NAME = ".autotest-architect-install.json"


@dataclass
class Plan:
    target: Path
    action: str                 # install | update | uninstall | refuse | nothing
    files: list[str]            # relative paths of bundled files (or of files to remove for uninstall)
    message: str = ""


def bundle_root() -> Path:
    """Folder that holds the bundled SKILL.md and references/ inside the installed package."""
    root = Path(str(resources.files("autotest_architect") / "skill_bundle"))
    if not (root / "SKILL.md").is_file():
        raise FileNotFoundError(f"The package does not contain the skill (missing {root / 'SKILL.md'}).")
    return root


def bundled_files(root: Path | None = None) -> list[str]:
    root = root or bundle_root()
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def user_skill_dir() -> Path:
    return Path.home() / ".claude" / "skills" / SKILL_NAME


def project_skill_dir(project: Path) -> Path:
    return project.resolve() / ".claude" / "skills" / SKILL_NAME


def _read_manifest(target: Path) -> dict | None:
    manifest = target / MANIFEST_NAME
    if not manifest.is_file():
        return None
    try:
        return json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"files": [], "corrupt": True}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan_install(target: Path, force: bool = False) -> Plan:
    files = bundled_files()
    if not target.exists():
        return Plan(target, "install", files, "New installation.")
    manifest = _read_manifest(target)
    if manifest is None:
        if force:
            return Plan(target, "install", files, "Existing folder not created by this installer; replaced because --force was given.")
        return Plan(target, "refuse", files,
                    "A folder already exists here and was not created by AutoTest Architect. "
                    "Remove it yourself, or run again with --force to replace it.")
    if manifest.get("corrupt"):
        if force:
            return Plan(target, "install", files, "Install record was unreadable; replaced because --force was given.")
        return Plan(target, "refuse", files, "The install record is unreadable. Run again with --force to replace it.")
    previous = manifest.get("version", "unknown")
    message = (f"Reinstalling version {__version__}." if previous == __version__
               else f"Updating from version {previous} to {__version__}.")
    return Plan(target, "update", files, message)


def install(target: Path, force: bool = False, dry_run: bool = False) -> Plan:
    plan = plan_install(target, force)
    if plan.action in ("refuse", "nothing") or dry_run:
        return plan
    root = bundle_root()
    previous = _read_manifest(target) or {"files": []}
    if target.exists() and previous.get("corrupt") is None and not (target / MANIFEST_NAME).is_file():
        shutil.rmtree(target)  # only reached with --force: the folder is replaced as a whole
    target.mkdir(parents=True, exist_ok=True)
    for rel in plan.files:
        destination = target / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, destination)
    for stale in set(previous.get("files", [])) - set(plan.files):
        (target / stale).unlink(missing_ok=True)
    manifest = {"name": SKILL_NAME, "version": __version__,
                "files": plan.files, "hashes": {rel: _sha256(target / rel) for rel in plan.files}}
    (target / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return plan


def uninstall(target: Path, dry_run: bool = False) -> Plan:
    manifest = _read_manifest(target)
    if manifest is None:
        return Plan(target, "nothing", [], "No AutoTest Architect skill is installed here. Nothing was removed.")
    files = list(manifest.get("files", []))
    if manifest.get("corrupt"):
        return Plan(target, "refuse", [], "The install record is unreadable; remove the folder by hand.")
    plan = Plan(target, "uninstall", files, "Removes only the files listed in the install record.")
    if dry_run:
        return plan
    for rel in files:
        (target / rel).unlink(missing_ok=True)
    (target / MANIFEST_NAME).unlink(missing_ok=True)
    for folder in sorted({p for p in target.rglob("*") if p.is_dir()}, key=lambda p: -len(p.parts)):
        if not any(folder.iterdir()):
            folder.rmdir()
    for folder in (target, target.parent, target.parent.parent):  # remove only the folders this install left empty
        if folder.name in (SKILL_NAME, "skills", ".claude") and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
        else:
            break
    return plan
