"""Command-line entry point. Used by the Claude Code skill (``/autotest-architect``) and directly.

Examples:
  autotest-architect --project . --explanations no
  autotest-architect --project ../my-app --diagram docs/architecture.png --explanations yes
  autotest-architect --project . --fresh          # ignore resume state and reprocess all modules
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from autotest_architect import __version__
from autotest_architect.config import Config


def _yes_no(value: str) -> bool:
    normalised = value.strip().lower()
    if normalised in ("yes", "y", "true", "1"):
        return True
    if normalised in ("no", "n", "false", "0"):
        return False
    raise argparse.ArgumentTypeError("expected yes or no")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autotest-architect",
                                     description="Analyse an application repository and build a QA test-design workbook.")
    parser.add_argument("--project", default=".", help="Application repository to analyse (default: current directory).")
    parser.add_argument("--output", default=None,
                        help="Output folder (default: <project>/AutoTest_Report).")
    parser.add_argument("--diagram", default=None,
                        help="Existing architecture diagram to compare (PNG, JPG, SVG, PDF, or Mermaid source).")
    parser.add_argument("--explanations", type=_yes_no, default=None,
                        help="Generate detailed explanations for every module: yes or no. Asked interactively if omitted.")
    parser.add_argument("--fresh", action="store_true", help="Ignore resume state and reprocess every module.")
    parser.add_argument("--read-env", type=_yes_no, default=None,
                        help=".env files can hold secrets. Read their keys and masked values: yes or no (default no).")
    parser.add_argument("--version", action="version", version=f"autotest-architect {__version__}")
    return parser


SKILL_COMMANDS = ("install-skill", "uninstall-skill")


def _skill_parser(command: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"autotest-architect {command}",
                                     description="Install or remove the Claude Code skill bundled in this package.")
    parser.add_argument("--scope", choices=["user", "project"], default="user",
                        help="user: ~/.claude/skills (every project). project: <project>/.claude/skills (one project).")
    parser.add_argument("--project", type=Path, default=None, help="Project folder, required with --scope project.")
    parser.add_argument("--dry-run", action="store_true", help="Show what would change without changing it.")
    if command == "install-skill":
        parser.add_argument("--force", action="store_true",
                            help="Replace a skill folder that AutoTest Architect did not create.")
    return parser


def skill_main(command: str, argv: list[str]) -> int:
    from autotest_architect import skill_installer as installer

    args = _skill_parser(command).parse_args(argv)
    if args.scope == "project":
        if args.project is None:
            print("ERROR: --scope project needs --project PATH", file=sys.stderr)
            return 2
        target = installer.project_skill_dir(args.project)
    else:
        target = installer.user_skill_dir()
    try:
        if command == "install-skill":
            plan = installer.install(target, force=args.force, dry_run=args.dry_run)
        else:
            plan = installer.uninstall(target, dry_run=args.dry_run)
    except (OSError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    prefix = "Would " if args.dry_run else ""
    if plan.action == "refuse":
        print(f"NOT CHANGED: {plan.message}", file=sys.stderr)
        return 1
    print(f"{plan.message} Location: {plan.target}")
    print(f"{prefix}{'remove' if command == 'uninstall-skill' else 'copy'} {len(plan.files)} file(s):")
    for rel in plan.files:
        print(f"  {rel}")
    if plan.action == "install" and not args.dry_run:
        print("Done. In Claude Code, run /autotest-architect from the project you want to analyse.")
    if plan.action == "uninstall" and not args.dry_run:
        print("Done. The skill was removed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] in SKILL_COMMANDS:
        return skill_main(raw[0], raw[1:])
    args = build_parser().parse_args(argv)
    explanations = args.explanations
    if explanations is None:
        if sys.stdin.isatty():
            answer = input("Generate detailed explanations for every discovered module? [yes/no]: ")
            explanations = _yes_no(answer or "no")
        else:
            explanations = False
    try:
        config = Config(
            project_root=Path(args.project),
            output_dir=Path(args.output) if args.output else None,
            diagram_path=Path(args.diagram) if args.diagram else None,
            explanations=explanations,
            resume=not args.fresh,
            read_env=bool(args.read_env),
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    from autotest_architect.orchestrator import Orchestrator  # imported late so --help is fast

    try:
        result = Orchestrator(config).run()
    except PermissionError as exc:  # usually an output file is open in Word or Excel
        print(f"ERROR: could not write {exc.filename}. It is open in another program. Close it and run again.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped. Completed modules are kept; run again to resume.", file=sys.stderr)
        return 130
    except Exception as exc:  # report the exact failure in one line; the full traceback goes to the log file
        import traceback
        log_file = config.logs_dir / "analysis.log"
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with log_file.open("a", encoding="utf-8") as handle:
                handle.write("\n" + traceback.format_exc())
        except OSError:
            traceback.print_exc()
        print(f"ERROR: analysis failed ({type(exc).__name__}: {exc}). The details are in {log_file}", file=sys.stderr)
        return 1
    print(f"Analysis complete: {len(result.kb.modules)} modules "
          f"({len(result.reused_modules)} reused, {len(result.processed_modules)} processed), "
          f"{len(result.kb.test_cases)} test cases designed in {result.duration_s}s.")
    print(f"Workbook: {config.workbook_path}")
    print(f"Output workspace: {config.output_dir}")
    if not result.workbook_valid:
        for issue in result.kb.run.get("workbook", {}).get("issues", []):
            print(f"VALIDATION: {issue}", file=sys.stderr)
        return 1
    return 0
