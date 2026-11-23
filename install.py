"""Installs the AutoTest Architect skill from this repository, without pip.

This is a thin wrapper around the package's own installer, so the repository and the installed package always
behave the same way. On another machine, use the installed command instead:
  autotest-architect install-skill [--scope user|project] [--project PATH] [--dry-run] [--force]

Usage from this repository:
  python install.py                                  # skill -> ~/.claude/skills/autotest-architect
  python install.py --scope project --project PATH   # skill -> PATH/.claude/skills/autotest-architect
  python install.py --dry-run                        # show the plan, change nothing
  python install.py --pip                            # also: python -m pip install -e <this repository>
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "src"))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    pip = "--pip" in args
    args = [a for a in args if a != "--pip"]

    from autotest_architect.cli import skill_main

    status = skill_main("install-skill", args)
    if status != 0:
        return status
    if pip:
        command = [sys.executable, "-m", "pip", "install", "-e", str(REPO)]
        if "--dry-run" in args:
            print("Dry run: pip was not run. Would run: " + " ".join(command))
            return 0
        subprocess.run(command, check=True)
    else:
        print("Python package not installed. Run with --pip, or: python -m pip install -e <this repository>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
