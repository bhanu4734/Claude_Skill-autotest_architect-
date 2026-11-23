"""Reads a user-supplied architecture diagram into components and relationships.

Supported by code: Mermaid (.mmd, .mermaid, or a ```mermaid block in .md), PlantUML (.puml, .plantuml),
Graphviz DOT (.dot, .gv), and SVG (component labels only; connectors are not interpreted).

Raster images (PNG, JPG) and PDF cannot be interpreted by this Python package. For those the workflow is:
the Claude session views the image and writes ``architecture/existing_diagram_manual.json`` with
``components`` and ``relations``; that file is then used and labelled "Manual reading of supplied image".
The image itself is still embedded in the workbook.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from autotest_architect.logger import get_logger

log = get_logger("diagram_parser")

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}
MANUAL_FILE = "existing_diagram_manual.json"


@dataclass
class ParsedDiagram:
    source_file: str
    method: str                     # Mermaid source | PlantUML source | DOT source | SVG labels | Manual reading | Unsupported
    supported: bool
    components: list[str] = field(default_factory=list)
    relations: list[tuple[str, str, str]] = field(default_factory=list)   # (source, target, label)
    message: str = ""


def _clean(label: str) -> str:
    label = re.sub(r"<br\s*/?>", " ", label)
    label = re.sub(r"[\"'`]", "", label)
    return re.sub(r"\s+", " ", label).strip()


def parse_mermaid(text: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    nodes: dict[str, str] = {}
    node_def = re.compile(r"(?P<id>[A-Za-z_][\w-]*)\s*(?:\[\(|\[\[|\[|\(\(|\(|\{)\s*\"?(?P<label>[^\]\)\}\"]+?)\"?\s*(?:\)\]|\]\]|\]|\)\)|\)|\})")
    for match in node_def.finditer(text):
        nodes.setdefault(match.group("id"), _clean(match.group("label")))
    edge = re.compile(r"(?P<src>[A-Za-z_][\w-]*)(?:\[[^\]]*\]|\([^)]*\)|\{[^}]*\})?\s*"
                      r"(?P<arrow>-->|---|-\.->|==>|-\.-|--)(?:\s*\|(?P<label>[^|]*)\|)?\s*"
                      r"(?:(?:--\s*(?P<label2>[^-]+?)\s*-->)\s*)?(?P<dst>[A-Za-z_][\w-]*)")
    relations: list[tuple[str, str, str]] = []
    for match in edge.finditer(text):
        label = _clean(match.group("label") or match.group("label2") or "")
        src, dst = match.group("src"), match.group("dst")
        relations.append((nodes.get(src, src), nodes.get(dst, dst), label))
        nodes.setdefault(src, src)
        nodes.setdefault(dst, dst)
    names = sorted({v for v in nodes.values()})
    return names, [(s, d, l) for s, d, l in relations]


def parse_plantuml(text: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    names: set[str] = set()
    relations: list[tuple[str, str, str]] = []
    for match in re.finditer(r"\[(?P<a>[^\]]+)\]\s*(?:-+|\.+)>\s*\[(?P<b>[^\]]+)\](?:\s*:\s*(?P<label>.+))?", text):
        relations.append((_clean(match.group("a")), _clean(match.group("b")), _clean(match.group("label") or "")))
    for match in re.finditer(r"(?:component|database|node|cloud|rectangle|queue)\s+\"?([^\"\n]+?)\"?(?:\s+as\s+\w+)?\s*(?:\{|$)", text, re.M):
        names.add(_clean(match.group(1)))
    for a, b, _ in relations:
        names.update({a, b})
    return sorted(names), relations


def parse_dot(text: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    relations: list[tuple[str, str, str]] = []
    for match in re.finditer(r"\"?([\w .-]+?)\"?\s*->\s*\"?([\w .-]+?)\"?\s*(?:\[[^\]]*label\s*=\s*\"([^\"]*)\"[^\]]*\])?\s*;", text):
        relations.append((_clean(match.group(1)), _clean(match.group(2)), _clean(match.group(3) or "")))
    names = sorted({n for r in relations for n in r[:2]})
    return names, relations


def parse_svg(text: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    labels = [_clean(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", text, re.S)]
    labels += [_clean(t) for t in re.findall(r"<title>(.*?)</title>", text, re.S)]
    names = sorted({l for l in labels if 2 <= len(l) <= 60})
    return names, []


def parse_diagram(path: Path, manual_path: Path | None = None) -> ParsedDiagram:
    """Interpret the supplied diagram. Never raises for an unsupported file; reports the limitation."""
    name = path.name
    suffix = path.suffix.lower()
    if manual_path and manual_path.exists():
        try:
            data = json.loads(manual_path.read_text(encoding="utf-8"))
            comps = [str(c) for c in data.get("components", [])]
            rels = [(str(r[0]), str(r[1]), str(r[2]) if len(r) > 2 else "") for r in data.get("relations", [])]
            return ParsedDiagram(name, "Manual reading of supplied image", True, sorted(set(comps)), rels,
                                 f"Components read visually from the supplied file and recorded in {MANUAL_FILE}.")
        except (ValueError, KeyError, IndexError) as exc:
            log.warning("Manual diagram reading is invalid: %s", exc)
    if not path.exists():
        return ParsedDiagram(name, "Unsupported", False, message="Diagram file not found.")
    if suffix in IMAGE_SUFFIXES and suffix != ".svg":
        return ParsedDiagram(name, "Unsupported", False, message=(
            f"{suffix.upper().lstrip('.')} files cannot be interpreted by the Python parser. "
            f"The image is embedded in the workbook. Provide a Mermaid/PlantUML/DOT source or a manual reading to enable comparison."))
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ParsedDiagram(name, "Unsupported", False, message=f"Diagram unreadable: {exc}")
    if suffix == ".md":
        block = re.search(r"```mermaid\s*(.*?)```", text, re.S)
        if not block:
            return ParsedDiagram(name, "Unsupported", False, message="Markdown file contains no Mermaid block.")
        text = block.group(1)
        suffix = ".mmd"
    if suffix in (".mmd", ".mermaid"):
        names, rels = parse_mermaid(text)
        method = "Mermaid source"
    elif suffix in (".puml", ".plantuml"):
        names, rels = parse_plantuml(text)
        method = "PlantUML source"
    elif suffix in (".dot", ".gv"):
        names, rels = parse_dot(text)
        method = "DOT source"
    elif suffix == ".svg":
        names, rels = parse_svg(text)
        return ParsedDiagram(name, "SVG labels", True, names, [], "SVG labels extracted; connectors are not interpreted.")
    else:
        return ParsedDiagram(name, "Unsupported", False, message=f"Unsupported diagram format: {suffix}")
    if not names:
        return ParsedDiagram(name, method, False, message="No components could be parsed from the file.")
    return ParsedDiagram(name, method, True, names, rels, f"Parsed {len(names)} components and {len(rels)} relationships.")
