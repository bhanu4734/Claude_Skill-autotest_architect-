"""Shared application knowledge base.

Every engine writes into one KnowledgeBase so the architecture diagrams, module explanations, test
cases and workbook are built from the same inventory. The KB is persisted as
``discovery_inventory.json`` for traceability and for resuming completed modules.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from autotest_architect.discovery.common import Evidence
from autotest_architect.models import to_dict
from autotest_architect.models.architecture import ArchComponent, ArchRelation
from autotest_architect.models.module import Module

INVENTORY_NAME = "discovery_inventory.json"


@dataclass
class KnowledgeBase:
    project: dict[str, Any] = field(default_factory=dict)
    modules: list[Module] = field(default_factory=list)
    module_records: dict[str, dict[str, Any]] = field(default_factory=dict)   # key -> ModuleRecords dict
    evidence: list[Evidence] = field(default_factory=list)
    files_inspected: list[str] = field(default_factory=list)
    components: list[ArchComponent] = field(default_factory=list)
    relations: list[ArchRelation] = field(default_factory=list)
    diagrams: dict[str, str] = field(default_factory=dict)                  # name -> file path
    existing_diagram: dict[str, Any] = field(default_factory=dict)
    architecture_findings: list[dict[str, Any]] = field(default_factory=list)
    flows: list[dict[str, Any]] = field(default_factory=list)              # one exact flow per endpoint
    catalogue: list[dict[str, Any]] = field(default_factory=list)          # every class, page, endpoint, table, service
    explanations: list[dict[str, Any]] = field(default_factory=list)
    explanations_requested: bool = False
    test_cases: list[dict[str, Any]] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)
    unassigned_evidence: int = 0
    limitations: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    secret_findings: list[dict[str, Any]] = field(default_factory=list)
    run: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "modules": [to_dict(m) for m in self.modules],
            "module_records": self.module_records,
            "evidence": [e.to_dict() for e in self.evidence],
            "files_inspected": self.files_inspected,
            "components": [to_dict(c) for c in self.components],
            "relations": [to_dict(r) for r in self.relations],
            "diagrams": self.diagrams,
            "existing_diagram": self.existing_diagram,
            "architecture_findings": self.architecture_findings,
            "flows": self.flows,
            "catalogue": self.catalogue,
            "explanations": self.explanations,
            "explanations_requested": self.explanations_requested,
            "test_cases": self.test_cases,
            "coverage": self.coverage,
            "unassigned_evidence": self.unassigned_evidence,
            "limitations": self.limitations,
            "open_questions": self.open_questions,
            "secret_findings": self.secret_findings,
            "run": self.run,
        }

    def save(self, output_dir: Path) -> Path:
        path = Path(output_dir) / INVENTORY_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(tmp, path)
        return path

    @staticmethod
    def load_previous(output_dir: Path) -> dict[str, Any] | None:
        path = Path(output_dir) / INVENTORY_NAME
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
