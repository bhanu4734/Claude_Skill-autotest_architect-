"""Unusual repository shapes. Every shape must produce valid outputs. A shape that yields no modules must say why."""
from pathlib import Path

import pytest
from docx import Document

from autotest_architect.config import Config
from autotest_architect.orchestrator import Orchestrator

SHAPES: dict[str, dict] = {
    "empty": {},
    "readme_only": {"README.md": "# Notes\nHello"},
    "binary_only": {"logo.png": b"\x89PNG\r\n\x1a\n" + b"\0" * 64, "data.bin": b"\xff\xfe\x00\x01"},
    "unicode_path": {"my app/src/Página Principal.jsx":
                     "export default function Pagina() { return <form><input name='nombre' required /></form>; }\n"},
    "flask_only": {"app.py": "from flask import Flask\napp = Flask(__name__)\n"
                             "@app.route('/items', methods=['GET','POST'])\ndef items():\n    return []\n"},
    "go_only": {"main.go": "package main\nimport \"net/http\"\nfunc main(){ http.HandleFunc(\"/x\", nil) }\n"},
    "sql_only": {"schema.sql": "CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(120) UNIQUE NOT NULL);\n"},
    "tests_only": {"tests/test_math.py": "def test_add():\n    assert 1+1==2\n"},
    "dockerfile_only": {"Dockerfile": "FROM python:3.12\nCOPY . /app\n"},
    "docs_only": {"docs/guide.md": "# Guide\n\nText only.\n"},
    "crlf_bom": {"src/App.jsx": "﻿export default function App(){ return <form><input name='a' required/></form>; }\r\n"},
    "java_no_controllers": {"src/main/java/com/x/Util.java": "package com.x;\npublic class Util { public static int add(int a,int b){ return a+b; } }\n"},
    "vue_empty": {"src/App.vue": "<template><div></div></template>\n<script>export default {}</script>\n"},
    "ts_types_only": {"src/types.ts": "export interface User { id: number; name: string }\nexport type Role = 'a' | 'b';\n"},
    "huge_single_line": {"src/Big.js": "const data = [" + ",".join(str(i) for i in range(20000)) + "];\nexport default data;\n"},
    "node_modules_ignored": {"node_modules/pkg/index.js": "module.exports = 1;\n",
                             "src/Form.jsx": "export default function F(){ return <form><input name='z' required/></form>; }\n"},
}


def _build(root: Path, files: dict) -> None:
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data, encoding="utf-8")


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_every_shape_writes_valid_outputs(tmp_path, name):
    project = tmp_path / name
    project.mkdir()
    _build(project, SHAPES[name])
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", explanations=True,
                                 resume=False)).run()
    assert result.workbook_valid, result.kb.run["workbook"].get("issues")
    assert Path(result.kb.run["document"]["path"]).exists()
    Document(result.kb.run["document"]["path"])  # the document must open


@pytest.mark.parametrize("name", ["empty", "readme_only", "binary_only", "go_only", "tests_only", "docs_only",
                                  "dockerfile_only", "vue_empty", "ts_types_only", "huge_single_line"])
def test_a_shape_without_modules_says_why(tmp_path, name):
    project = tmp_path / name
    project.mkdir()
    _build(project, SHAPES[name])
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", explanations=False,
                                 resume=False)).run()
    if not result.kb.modules:
        assert not result.kb.test_cases
        assert result.kb.limitations, "an empty result must state its reason"


def test_java_without_endpoints_names_the_missing_parts(tmp_path):
    project = tmp_path / "java"
    _build(project, SHAPES["java_no_controllers"])
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert any("none of them contains a screen" in lim for lim in result.kb.limitations)


def test_dependency_folders_are_not_analysed(tmp_path):
    project = tmp_path / "deps"
    _build(project, SHAPES["node_modules_ignored"])
    result = Orchestrator(Config(project_root=project, output_dir=tmp_path / "out", resume=False)).run()
    assert not any("node_modules" in f for f in result.kb.files_inspected)
    assert result.kb.modules
