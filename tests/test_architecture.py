"""Phase 3 tests: architecture model, Mermaid/PNG outputs, existing-diagram comparison and module explanations."""
import json
import re
from pathlib import Path

import pytest

from autotest_architect.architecture.diagram_comparator import compare, same_component
from autotest_architect.architecture.diagram_parser import parse_diagram, parse_mermaid
from autotest_architect.config import Config
from autotest_architect.documentation.module_documentation import SECTIONS
from autotest_architect.orchestrator import Orchestrator
from conftest import FIXTURES

DIAGRAM = FIXTURES / "diagrams" / "fullstack_existing.mmd"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _run(project, output, explanations=False, diagram=None):
    return Orchestrator(Config(project_root=project, output_dir=output, resume=False,
                               explanations=explanations, diagram_path=diagram)).run()


@pytest.fixture(scope="module")
def fullstack(tmp_path_factory):
    out = tmp_path_factory.mktemp("arch_fs")
    return _run(FIXTURES / "fullstack_express_react", out, explanations=True, diagram=DIAGRAM)


def test_components_are_evidence_based(fullstack):
    names = {c.name: c for c in fullstack.kb.components if c.layer != "Module"}
    assert names["React"].confidence == "Confirmed"
    assert names["Express API"].confidence == "Confirmed"
    assert names["PostgreSQL"].confidence == "Confirmed"
    assert "Stripe" not in names and "Redis cache" not in names  # never invented


def test_relations_carry_confidence_and_evidence(fullstack):
    rels = {(r.source, r.target): r for r in fullstack.kb.relations}
    api = rels[("React", "Express API")]
    assert api.confidence == "Confirmed" and api.evidence
    db = rels[("Express API", "PostgreSQL")]
    assert db.confidence == "Confirmed"


def test_mermaid_sources_are_written_and_well_formed(fullstack):
    arch = Path(fullstack.output_dir) / "diagrams"
    for name in ("system_architecture.mmd", "module_dependencies.mmd", "data_flow.mmd", "api_communication.mmd"):
        text = (arch / name).read_text(encoding="utf-8")
        assert re.search(r"^flowchart (LR|TD)", text, re.M), name
    system = (arch / "system_architecture.mmd").read_text(encoding="utf-8")
    assert "-->|" in system and "HTTP API calls" in system
    ids = re.findall(r"^\s+(\w+)\[", system, re.M)
    assert len(ids) == len(set(ids)), "Mermaid node IDs must be unique"


def test_png_renders_are_valid_images(fullstack):
    arch = Path(fullstack.output_dir) / "diagrams"
    for name in ("system_architecture.png", "module_dependencies.png", "data_flow.png"):
        data = (arch / name).read_bytes()
        assert data.startswith(PNG_SIGNATURE), name
        assert len(data) > 2000, name


def test_existing_diagram_comparison_findings(fullstack):
    cats = {}
    for f in fullstack.kb.architecture_findings:
        cats.setdefault(f["category"], []).append(f["item"])
    assert "Redis cache" in cats.get("Unverified component", [])
    assert any("Legacy" in i for i in cats.get("Potentially outdated", []))
    assert len(cats.get("Consistent relationship", [])) == 2
    assert any("Legacy" in i for i in cats.get("Unverified relationship", []))
    assert not any("incorrect" in f["detail"].lower() for f in fullstack.kb.architecture_findings)


def test_missing_components_and_relationships_detected(tmp_path):
    partial = tmp_path / "partial.mmd"
    partial.write_text("flowchart LR\n  UI[React] --> DB[(PostgreSQL)]\n", encoding="utf-8")
    result = _run(FIXTURES / "fullstack_express_react", tmp_path / "out", diagram=partial)
    findings = result.kb.architecture_findings
    assert any(f["category"] == "Missing component" and f["item"] == "Express API" for f in findings)
    assert any(f["category"] == "Missing API relationship" and f["item"] == "React -> Express API" for f in findings)
    assert any(f["category"] == "Missing database relationship" and f["item"] == "Express API -> PostgreSQL"
               for f in findings)


def test_image_diagram_is_reported_as_limitation_not_guessed(tmp_path):
    image = tmp_path / "architecture.png"
    image.write_bytes(PNG_SIGNATURE + b"\x00" * 64)
    parsed = parse_diagram(image, tmp_path / "missing.json")
    assert not parsed.supported and parsed.components == []
    findings = compare(_empty_kb(), parsed)
    assert findings and findings[0]["category"] == "Limitation"


def test_manual_reading_of_image_is_used_when_recorded(tmp_path):
    image = tmp_path / "architecture.png"
    image.write_bytes(PNG_SIGNATURE)
    manual = tmp_path / "existing_diagram_manual.json"
    manual.write_text(json.dumps({"components": ["React", "Express API"],
                                  "relations": [["React", "Express API", "HTTP"]]}), encoding="utf-8")
    parsed = parse_diagram(image, manual)
    assert parsed.supported and parsed.method == "Manual reading of supplied image"
    assert ("React", "Express API", "HTTP") in parsed.relations


def test_mermaid_parser_handles_common_shapes():
    names, rels = parse_mermaid("flowchart LR\n  A[Web App] -->|calls| B((Worker))\n  B -.-> C[(Cache DB)]\n")
    assert {"Web App", "Worker", "Cache DB"} <= set(names)
    assert ("Web App", "Worker", "calls") in rels


def test_name_matching_uses_synonyms():
    assert same_component("PostgreSQL", "Postgres database")
    assert same_component("React Frontend", "React")
    assert not same_component("Stripe", "PostgreSQL")


def test_module_explanations_have_all_sections_and_submodules(fullstack):
    records = fullstack.kb.explanations
    assert fullstack.kb.explanations_requested is True
    modules = [r for r in records if r["type"] == "Module"]
    assert {r["module_id"] for r in modules} == {m.module_id for m in fullstack.kb.modules}
    for record in records:
        for section in SECTIONS:
            assert section in record and record[section].strip(), (record["name"], section)
        assert isinstance(record["evidence_gaps"], list)
    purpose = next(r for r in modules if r["name"] == "Invoice")["Business purpose"]
    assert purpose.startswith("Not evidenced"), "no documentation mentions invoices, so purpose must not be invented"


def test_explanations_not_generated_when_not_requested(tmp_path):
    result = _run(FIXTURES / "crud_flask", tmp_path / "out", explanations=False)
    assert result.kb.explanations_requested is False
    assert result.kb.explanations == []


def test_submodules_produce_their_own_explanation_rows(tmp_path):
    result = _run(FIXTURES / "erp_django", tmp_path / "out", explanations=True)
    subs = [r for r in result.kb.explanations if r["type"] == "Submodule"]
    assert any(r["parent"] == "HR" and "Employee" in r["name"] for r in subs)
    assert all(r["parent"] for r in subs)


class _EmptyKB:
    components = []
    relations = []


def _empty_kb():
    return _EmptyKB()
