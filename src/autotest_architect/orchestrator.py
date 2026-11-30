"""Central orchestrator: runs the engines in order, persists progress and writes outputs.

Stages (each one is a checkpoint in progress_manifest.json):
  1. repository-discovery      inventory files, frameworks, configuration, secrets (masked)
  2. evidence-collection       frontend, backend, database, workflow engines
  3. module-catalogue          evidence -> modules and submodules, stable IDs
  4. module-processing         sequential per module; completed modules reused when unchanged
  5. architecture              component model, Mermaid sources, PNG diagrams, existing-diagram comparison
  6. documentation             module explanations (only when requested)
  7. test-design               test cases and traceability
  8. coverage                  coverage statuses, metrics, duplicates, gaps
  9. reporting                 8-sheet workbook (reopened and validated), interactive report, Word document
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from autotest_architect import __version__
from autotest_architect.architecture.architecture_engine import build_architecture
from autotest_architect.architecture.diagram_comparator import compare
from autotest_architect.architecture.diagram_generator import write_module_diagrams, write_diagrams
from autotest_architect.architecture.catalogue import build_catalogue
from autotest_architect.architecture.flows import build_flows
from autotest_architect.architecture.diagram_parser import IMAGE_SUFFIXES, MANUAL_FILE as MANUAL_DIAGRAM_FILE, parse_diagram
from autotest_architect.config import Config
from autotest_architect.discovery.backend_discovery import scan_backend
from autotest_architect.coverage.coverage_validator import validate
from autotest_architect.documentation.module_documentation import build_explanations
from autotest_architect.models import to_dict
from autotest_architect.reporting.excel_generator import build_workbook
from autotest_architect.reporting.html_report import write_readme, write_report
from autotest_architect.reporting.workbook_validator import validate_workbook
from autotest_architect.reporting.word_report import write_word_report
from autotest_architect.test_design.test_case_generator import generate_test_cases
from autotest_architect.discovery.common import Evidence
from autotest_architect.discovery.database_discovery import scan_database
from autotest_architect.discovery.frontend_discovery import scan_frontend
from autotest_architect.discovery.module_builder import ModuleRecords, build_module, endpoint_index
from autotest_architect.discovery.module_mapper import assign_modules, build_module_catalog
from autotest_architect.discovery.repository_discovery import ProjectInventory, scan_repository
from autotest_architect.discovery.structure_analysis import scan_structure
from autotest_architect.discovery.workflow_analysis import scan_workflows
from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.logger import close_logger, get_logger, setup_logger
from autotest_architect.models import from_dict
from autotest_architect.models.api import ApiEndpoint
from autotest_architect.models.database_entity import DatabaseEntity
from autotest_architect.models.feature import BusinessRule, Feature, FormField, Workflow
from autotest_architect.progress_manager import ProgressManager

log = get_logger("orchestrator")


@dataclass
class RunResult:
    kb: KnowledgeBase
    output_dir: Path
    stages: list[str] = field(default_factory=list)
    reused_modules: list[str] = field(default_factory=list)
    processed_modules: list[str] = field(default_factory=list)
    duration_s: float = 0.0
    workbook_valid: bool = False


def records_from_dict(data: dict[str, Any]) -> ModuleRecords:
    rec = ModuleRecords(module_id=data["module_id"], module_key=data["module_key"])
    rec.features = [from_dict(Feature, f) for f in data.get("features", [])]
    rec.fields = [from_dict(FormField, f) for f in data.get("fields", [])]
    rec.apis = [from_dict(ApiEndpoint, a) for a in data.get("apis", [])]
    rec.entities = [from_dict(DatabaseEntity, e) for e in data.get("entities", [])]
    rec.rules = [from_dict(BusinessRule, r) for r in data.get("rules", [])]
    rec.workflows = [from_dict(Workflow, w) for w in data.get("workflows", [])]
    for attr in ("roles", "auth_mechanisms", "services", "external", "screens_nav", "status", "files",
                 "limitations", "open_questions"):
        if attr in data:
            setattr(rec, attr, data[attr])
    return rec


class Orchestrator:
    def __init__(self, config: Config) -> None:
        self.config = config

    def run(self) -> RunResult:
        technical = self.config.technical_dir
        technical.mkdir(parents=True, exist_ok=True)
        setup_logger(technical)
        try:
            return self._run()
        finally:
            close_logger()

    def _run(self) -> RunResult:
        started = time.monotonic()
        technical = self.config.technical_dir
        logger = get_logger("orchestrator")
        logger.info("AutoTest Architect %s starting for %s", __version__, self.config.project_root)

        progress = ProgressManager(technical)
        resumed = progress.load() if self.config.resume else False
        previous = KnowledgeBase.load_previous(technical) if resumed else None
        result = RunResult(kb=KnowledgeBase(), output_dir=technical)
        kb = result.kb
        kb.run = {"tool_version": __version__, "resumed": bool(resumed), "started": time.strftime("%Y-%m-%d %H:%M:%S")}

        # 1. repository discovery -------------------------------------------------------------
        inventory = scan_repository(self.config)
        kb.project = {
            "name": inventory.name, "root": inventory.root, "languages": inventory.languages(),
            "language_counts": inventory.language_counts,
            "frameworks": inventory.frameworks, "databases": inventory.databases,
            "entry_points": inventory.entry_points, "config_files": inventory.config_files,
            "manifest_files": inventory.manifest_files, "doc_files": inventory.doc_files,
            "ci_files": inventory.ci_files, "deployment_files": inventory.deployment_files,
            "test_files": inventory.test_files, "diagram_candidates": inventory.diagram_candidates,
            "env_variables": sorted(inventory.env_variables), "compose_services": inventory.compose_services,
            "file_count": len(inventory.files), "auth_mechanisms": inventory.auth_mechanisms,
        }
        kb.secret_findings = inventory.secret_findings
        kb.limitations.extend(inventory.limitations)
        progress.checkpoint("repository-discovery", {"files": len(inventory.files)})
        result.stages.append("repository-discovery")

        # 2. evidence collection --------------------------------------------------------------
        root = self.config.project_root
        max_bytes = self.config.max_file_bytes
        frontend_ev, frontend_files = scan_frontend(root, inventory, max_bytes, kb.limitations)
        backend_ev, backend_files, backend_limits = scan_backend(root, inventory, max_bytes)
        db_ev, db_files = scan_database(root, inventory, max_bytes, kb.limitations)
        endpoint_ev = [e for e in backend_ev if e.kind == "endpoint"]
        workflow_ev = scan_workflows(root, inventory, max_bytes, db_ev, endpoint_ev, kb.limitations)
        structure_ev = scan_structure(root, inventory, max_bytes, kb.limitations)
        evidence: list[Evidence] = frontend_ev + backend_ev + db_ev + workflow_ev + structure_ev
        kb.files_inspected = sorted(set(frontend_files + backend_files + db_files))
        kb.limitations.extend(backend_limits)
        progress.checkpoint("evidence-collection", {"evidence": len(evidence), "files": len(kb.files_inspected)})
        result.stages.append("evidence-collection")

        # 3. module catalogue -----------------------------------------------------------------
        assign_modules(evidence)
        modules, unassigned = build_module_catalog(evidence)
        kb.modules = modules
        kb.unassigned_evidence = len(unassigned)
        if not modules and inventory.analysable_files:
            kb.limitations.append(
                f"{len(inventory.analysable_files)} source file(s) were read, but none of them contains a screen, form, "
                "endpoint, table, service or workflow, so no module could be formed. The classes and files are listed in "
                "the Components sheet; no test cases are designed for them.")
        kb.evidence = evidence
        api_calls = [e for e in frontend_ev if e.kind == "api_call"]
        project_layers = _project_layers(inventory, evidence)
        progress.drop_modules_not_in({m.key for m in modules})
        progress.checkpoint("module-catalogue", {"modules": len(modules)})
        result.stages.append("module-catalogue")

        # 4. sequential module processing -----------------------------------------------------
        sha_by_file = {f.rel: f.sha256 for f in inventory.files}
        fingerprint = analysis_fingerprint()
        same_code = bool(previous) and (previous or {}).get("run", {}).get("analysis_fingerprint") == fingerprint
        if resumed and not same_code:
            log.info("AutoTest Architect changed since the last run: every module is analysed again")
        previous_records = (previous or {}).get("module_records", {}) if same_code else {}
        kb.run["analysis_fingerprint"] = fingerprint
        by_module: dict[str, list[Evidence]] = {}
        for item in evidence:
            if item.module_key:
                by_module.setdefault(item.module_key, []).append(item)
        api_call_files = {c.file for c in api_calls}
        hashes_by_key: dict[str, dict[str, str]] = {}
        all_endpoints = endpoint_index((e.data["method"], e.data["path"], e.module_key) for e in evidence if e.kind == "endpoint")
        records_by_key: dict[str, ModuleRecords] = {}
        for module in modules:
            items = by_module.get(module.key, [])
            # files whose change can change this module: its own files, the client calls, and the files that decide
            # its access rules (a central SecurityConfig is not one of the module's files)
            rule_files = {e.data["auth_source"].rsplit(":", 1)[0] for e in items
                          if e.kind == "endpoint" and e.data.get("auth_source")}
            hash_files = set(module.source_files) | api_call_files | rule_files
            hashes = {f: sha_by_file.get(f, "") for f in sorted(hash_files)}
            stored = previous_records.get(module.key)
            if stored and progress.is_reusable(module.key, hashes) and stored.get("file_hashes") == hashes:
                rec = records_from_dict(stored)
                result.reused_modules.append(module.key)
                log.info("Reused completed module %s", module.key)
            else:
                module_limits = [lim for lim in backend_limits if any(f in lim for f in module.source_files)]
                rec = build_module(module, items, api_calls, project_layers, module_limits, all_endpoints)
                result.processed_modules.append(module.key)
                log.info("Processed module %s: %s (%s)", module.key, rec.status, rec.counts())
            module.status = rec.status
            module.limitations = list(rec.limitations)
            records_by_key[module.key] = rec
            hashes_by_key[module.key] = hashes
            progress.set_module(module.key, rec.status, hashes, rec.counts(), rec.open_questions)
            progress.checkpoint(f"module:{module.key}", {"status": rec.status})
        result.stages.append("module-processing")
        # a module with no endpoint, screen or table is not a module: it is reported as a limitation, not listed
        blocked = [m for m in modules if m.status == "Blocked" and not records_by_key[m.key].client_calls]
        modules[:] = [m for m in modules if m not in blocked]
        kb.modules = modules
        _summarise_module_gaps(kb, modules, blocked)

        kept = {m.key for m in modules}
        kb.module_records = {key: {**rec.to_dict(), "file_hashes": hashes_by_key[key]}
                             for key, rec in records_by_key.items() if key in kept}
        kb.open_questions = sorted({q for rec in records_by_key.values() for q in rec.open_questions})
        kb.run.update({"modules_reused": result.reused_modules, "modules_processed": result.processed_modules})

        # 5. architecture -----------------------------------------------------------------------
        build_architecture(kb, inventory)
        kb.diagrams = write_diagrams(kb, self.config.architecture_dir)
        if self.config.diagram_path:
            manual = self.config.architecture_dir / MANUAL_DIAGRAM_FILE
            parsed = parse_diagram(self.config.diagram_path, manual)
            kb.existing_diagram = {
                "file": str(self.config.diagram_path), "name": parsed.source_file, "method": parsed.method,
                "supported": parsed.supported, "components": parsed.components,
                "relations": [list(r) for r in parsed.relations], "message": parsed.message,
                "image": self.config.diagram_path.suffix.lower() in IMAGE_SUFFIXES,
            }
            kb.architecture_findings = compare(kb, parsed)
        else:
            kb.existing_diagram = {"file": "", "supported": False, "message": "No existing diagram was supplied."}
            kb.architecture_findings = []
        progress.checkpoint("architecture", {"components": len(kb.components), "diagrams": len(kb.diagrams)})
        result.stages.append("architecture")

        # 5b. exact flows and the component catalogue ----------------------------------------------
        kb.flows = build_flows(kb.evidence, self.config.project_root)
        kb.catalogue = build_catalogue(kb)
        kb.diagrams.update(write_module_diagrams(kb, self.config.architecture_dir))  # needs the flows
        progress.checkpoint("flows", {"flows": len(kb.flows), "components": len(kb.catalogue)})
        result.stages.append("flows")

        # 6. documentation (only when requested) -------------------------------------------------
        kb.explanations_requested = bool(self.config.explanations)
        if self.config.explanations:
            kb.explanations = build_explanations(self.config.project_root, kb)
        progress.checkpoint("documentation", {"requested": kb.explanations_requested,
                                              "records": len(kb.explanations)})
        result.stages.append("documentation")

        # 7. test design and 8. coverage ----------------------------------------------------------
        tests, prevented = generate_test_cases(kb)
        kb.test_cases = [to_dict(t) for t in tests]
        validate(kb, tests, root, prevented)
        progress.checkpoint("test-design", {"test_cases": len(tests), "duplicates_prevented": prevented})
        progress.checkpoint("coverage", {"gaps": len(kb.coverage.get("gaps", []))})
        result.stages.extend(["test-design", "coverage"])

        # 9. reporting: write the workbook, then reopen and validate it -----------------------------
        manifest = build_workbook(kb, self.config.workbook_path, root)
        report = validate_workbook(self.config.workbook_path, kb, manifest)
        kb.run["workbook"] = {"path": str(self.config.workbook_path), "valid": report["ok"],
                              "issues": report["issues"], "checks": report["checks"],
                              "sheets": report.get("sheet_count", 0), "media_files": report.get("media_files", 0)}
        write_report(kb, self.config.report_path, self.config.workbook_path.name)
        write_readme(self.config.readme_path, self.config.workbook_path.name, self.config.document_path.name)
        word = write_word_report(kb, self.config.document_path)
        kb.run["document"] = {"path": word["path"], "chapters": word["chapters"], "images": word["images"]}
        progress.checkpoint("reporting", {"workbook_valid": report["ok"], "issues": len(report["issues"])})
        result.stages.append("reporting")
        if not report["ok"]:
            logger.error("Workbook validation failed: %s", "; ".join(report["issues"]))
        result.workbook_valid = report["ok"]

        kb.save(technical)
        result.kb = kb
        result.duration_s = round(time.monotonic() - started, 2)
        logger.info("Discovery finished in %.2fs", result.duration_s)
        return result


def _project_layers(inventory: ProjectInventory, evidence: list[Evidence]) -> set[str]:
    """Layers that actually exist in this project, from frameworks and from discovered evidence.
    A layer counts only when there is evidence for it, so a frontend-only app is not reported as
    missing a backend for every module."""
    layers: set[str] = set()
    for framework in inventory.frameworks:
        if framework["layer"] == "Frontend":
            layers.add("Frontend")
        elif framework["layer"] == "Backend":
            layers.add("Backend")
    kinds = {e.kind for e in evidence}
    frontend_fields = any(e.kind == "field" and e.data.get("source") == "Frontend form" for e in evidence)
    if kinds & {"route", "nav", "action"} or frontend_fields:
        layers.add("Frontend")
    if kinds & {"endpoint", "service"} or (kinds & {"field"} and not frontend_fields):
        layers.add("Backend")
    if "entity" in kinds:
        layers.add("Database")
    # a server written in a language this version cannot parse is still a backend layer:
    # modules must not look fully analysed when that layer was not inspected
    server_languages = {"Go", "Ruby", "PHP", "Rust"}
    if server_languages & set(inventory.unsupported_languages):
        layers.add("Backend")
    return layers


LAYER_GAP = re.compile(r"No (backend|database|frontend) evidence attached")


def analysis_fingerprint() -> str:
    """A hash of this package's analysis code. A record from a run made by different code is never reused, because the
    same files can give a different result once the analysis itself has changed."""
    package = Path(__file__).resolve().parent
    digest = hashlib.sha256(__version__.encode())
    for path in sorted(package.rglob("*.py")):
        if "skill_bundle" in path.parts:
            continue
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _summarise_module_gaps(kb: KnowledgeBase, modules, blocked_modules=()) -> None:
    """One limitation line per gap type, instead of one line per module. The per-module detail stays in each module.
    Only listed modules are named; modules that were not listed get their own line."""
    by_layer: dict[str, list[str]] = {"backend": [], "database": [], "frontend": []}
    blocked = [m.name for m in blocked_modules]
    for module in modules:
        for limitation in module.limitations:
            found = LAYER_GAP.search(limitation)
            if found:
                by_layer[found.group(1)].append(module.name)
    for layer, names in by_layer.items():
        if names:
            count = f"1 business area has" if len(names) == 1 else f"{len(names)} business areas have"
            own = "its own" if len(names) == 1 else "their own"
            what = {"database": f"no table of {own}", "frontend": "no screen or form"}.get(layer, f"no {layer} code")
            kb.limitations.append(
                f"{count} {what}, so that part is not described: "
                + ", ".join(names[:12]) + (" and more" if len(names) > 12 else ""))
    if blocked:
        kb.limitations.append("Not listed as modules, because no endpoint, screen or table was found for them: "
                              + ", ".join(blocked))
