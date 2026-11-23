"""The Word document, and the project shapes that used to produce nothing: frontend-only repositories, plain HTML,
components without routes, and folders with only styles."""
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook

from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator
from conftest import FIXTURES


def _run(project: Path, out: Path, explanations: bool = False):
    return Orchestrator(Config(project_root=project, output_dir=out, explanations=explanations, resume=False)).run()


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture(scope="module")
def spring(tmp_path_factory):
    return _run(FIXTURES / "spring_angular", tmp_path_factory.mktemp("doc_spring"), explanations=True)


def test_word_document_is_written_next_to_the_workbook_and_reopens(spring):
    path = spring.kb.run["document"]["path"]
    assert Path(path).exists()
    assert Path(path).parent == spring.output_dir.parent
    assert Path(path).suffix == ".docx"
    assert len(Document(path).paragraphs) > 20


def test_word_document_has_one_chapter_per_module_with_the_required_parts(spring):
    document = Document(spring.kb.run["document"]["path"])
    headings = [p.text for p in document.paragraphs if p.style.name == "Heading 2"]
    for module in spring.kb.modules:
        assert any(module.name in h and module.module_id in h for h in headings), module.name
    texts = [p.text for p in document.paragraphs]
    for part in ("What it contains", "How it is useful", "Test cases", "Explanation"):
        assert any(t == part for t in texts), part


def test_word_document_includes_the_architecture_pictures(spring):
    document = Document(spring.kb.run["document"]["path"])
    assert len(document.inline_shapes) == spring.kb.run["document"]["images"] >= 1


def test_word_document_states_the_scope(spring):
    text = " ".join(p.text for p in Document(spring.kb.run["document"]["path"]).paragraphs)
    assert "describes only the repository" in text
    assert "nothing has been executed" in text.lower()


def test_plain_html_frontend_only_produces_modules_tests_and_a_document(tmp_path):
    project = tmp_path / "plain_html"
    _write(project, "index.html",
           '<html><body><form id="f"><input name="email" type="email" required><button>Go</button></form>'
           '<script src="js/app.js"></script></body></html>')
    _write(project, "js/app.js",
           "document.getElementById('f').addEventListener('submit', e => { e.preventDefault(); "
           "fetch('/api/subscribe', {method:'POST'}); });")
    result = _run(project, tmp_path / "out")
    assert result.kb.modules, "a frontend page with a form and a request must form a module"
    assert result.kb.test_cases, "and must produce test cases"
    assert result.workbook_valid
    assert Path(result.kb.run["document"]["path"]).exists()


def test_components_only_frontend_produces_component_tests(tmp_path):
    project = tmp_path / "components"
    _write(project, "package.json", '{"name":"cards","dependencies":{"react":"18.3.1"}}')
    _write(project, "src/components/Card.jsx", "export default function Card({ title, subtitle }) { return <div>{title}</div>; }\n")
    result = _run(project, tmp_path / "out")
    assert result.kb.modules and result.kb.test_cases
    assert any("Card" in t["feature_name"] or "Card" in t["test_scenario"] for t in result.kb.test_cases)
    assert result.workbook_valid


def test_styles_only_folder_still_writes_outputs_and_says_nothing_was_analysed(tmp_path):
    project = tmp_path / "styles"
    _write(project, "css/site.css", "body { margin: 0; }\n")
    _write(project, "index.html", "<html><head><link rel=stylesheet href=css/site.css></head><body><h1>Hi</h1></body></html>")
    result = _run(project, tmp_path / "out")
    assert result.workbook_valid
    workbook = load_workbook(result.kb.run["workbook"]["path"])
    text = " ".join(str(c.value) for row in workbook["1 Summary"].iter_rows() for c in row if c.value)
    assert "Nothing was analysed" in text
    assert Path(result.kb.run["document"]["path"]).exists()
