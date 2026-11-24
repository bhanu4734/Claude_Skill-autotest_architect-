"""Class structure: every class, its kind, its injected dependencies, its methods and the calls each method
makes. This is what turns a list of endpoints into an exact flow:
    endpoint -> controller method -> service method -> repository method -> entity -> table.

Java, Kotlin, C# and TypeScript (NestJS) are parsed with brace matching and regular expressions. Angular
components are frontend code and are read by the frontend engine instead.
"""
from __future__ import annotations

import re
from pathlib import Path

from autotest_architect.discovery.common import Evidence, chain_from_file, chain_from_name, line_at, read_text
from autotest_architect.discovery.database_discovery import _matching_brace
from autotest_architect.discovery.repository_discovery import ProjectInventory
from autotest_architect.logger import get_logger

log = get_logger("structure")

STRUCTURE_LANGUAGES = frozenset({"Java", "Kotlin", "C#", "TypeScript"})
CLASS_DECL = re.compile(r"\b(class|interface|record)\s+(\w+)([^{;]*?)\{")
ANNOTATION = re.compile(r"@(\w+)(?:\s*\([^)]*\))?")
CSHARP_ATTRIBUTE = re.compile(r"\[(\w+)[^\]]*\]")
CALL = re.compile(r"(?<![\w.])((?:[A-Za-z_]\w*\s*\.\s*)*[A-Za-z_]\w*)\s*\.\s*(\w+)\s*\(")
EXPRESSION_METHOD = re.compile(r"(\w+)\s*\(([^()]*)\)\s*=>")
NOT_METHODS = frozenset({"if", "for", "while", "switch", "catch", "synchronized", "return", "new", "throw", "else", "using"})
REPOSITORY_BASE = re.compile(r"(?:Jpa|Crud|PagingAndSorting|Mongo|Reactive)?Repository\s*<\s*(\w+)")
DBSET_PROPERTY = re.compile(r"DbSet<\s*(\w+)\s*>\s+(\w+)")
DBSET_TYPE = re.compile(r"DbSet<\s*(\w+)\s*>")
ACCESS = r"(?:(?:private|protected|public|static|final|readonly|internal|virtual|override)\s+)*"


def _annotations_before(text: str, pos: int) -> list[str]:
    """Annotation or attribute names written directly above a declaration."""
    window = text[max(0, pos - 500):pos]
    cut = max(window.rfind(";"), window.rfind("}"))
    segment = window[cut + 1:] if cut >= 0 else window
    names = [m.group(1) for m in ANNOTATION.finditer(segment)]
    names += [m.group(1) for m in re.finditer(r"\[(\w+)", segment)]
    return names


def _members(body: str) -> list[tuple[str, str, str, int]]:
    """Top-level members of a class body: (kind, header, block content, offset of the block content).
    kind is 'block' (has braces: method, constructor, property with accessors) or 'stmt' (ends with ';')."""
    members = []
    start = 0
    i = 0
    while i < len(body):
        char = body[i]
        if char == "{":
            end = _matching_brace(body, i)
            members.append(("block", body[start:i], body[i + 1:end], i + 1))
            i = end + 1
            start = i
            continue
        if char == ";":
            members.append(("stmt", body[start:i], "", 0))
            start = i + 1
        i += 1
    return members


def _clean_header(header: str) -> str:
    text = re.sub(r"//[^\n]*", " ", header)
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = CSHARP_ATTRIBUTE.sub(" ", text)
    text = ANNOTATION.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _split_params(params: str, lang: str) -> list[dict]:
    result = []
    for raw in params.split(","):
        raw = raw.strip()
        if not raw:
            continue
        if lang == "TypeScript":
            m = re.match(r"(?:(?:private|public|protected|readonly)\s+)*(\w+)\??\s*:\s*([\w<>\[\]|. ]+)", raw)
            if m:
                result.append({"type": re.sub(r"<.*", "", m.group(2).split("|")[0].strip()), "name": m.group(1)})
        else:
            m = re.match(r"(?:final\s+|readonly\s+|ref\s+|out\s+|in\s+)*([\w<>\[\].?]+)\s+(\w+)$", raw)
            if m:
                result.append({"type": re.sub(r"<.*", "", m.group(1)), "name": m.group(2)})
    return result


def _method_signature(header: str) -> str | None:
    """Name of the method declared by a cleaned header, or None when the header is not a method signature."""
    clean = re.sub(r"\b(public|private|protected|static|final|abstract|async|override|virtual|internal|sealed|default|synchronized)\b", " ", header)
    match = re.search(r"(\w+)\s*\(([^()]*)\)\s*(?:throws\s+[\w.,\s]+)?(?::\s*[\w<>\[\]. ]+)?\s*$", clean)
    if not match or match.group(1) in NOT_METHODS:
        return None
    return match.group(1)


def _kind(lang: str, name: str, header: str, annotations: list[str], rel: str) -> str:
    ann = set(annotations)
    lowered = rel.lower()
    if lang in ("Java", "Kotlin"):
        if ann & {"RestController", "Controller"}:
            return "controller"
        if REPOSITORY_BASE.search(header) or name.endswith("Repository") or "Repository" in ann:
            return "repository"
        if "Service" in ann or name.endswith(("Service", "ServiceImpl")):
            return "service"
        if ann & {"Entity", "Table", "Embeddable"}:
            return "entity"
        if ann & {"Configuration", "SpringBootApplication"}:
            return "config"
        if "security" in lowered or name.endswith(("Filter", "UserDetailsServiceImpl", "AuthenticationEntryPoint")):
            return "security"
        if name.endswith(("Dto", "DTO", "Request", "Response")):
            return "dto"
        return "other"
    if lang == "C#":
        if "ControllerBase" in header or "Controller" in header or name.endswith("Controller") or "ApiController" in ann:
            return "controller"
        if "DbContext" in header:
            return "context"
        if name.endswith("Repository"):
            return "repository"
        if name.endswith("Service"):
            return "service"
        if "Table" in ann:
            return "entity"
        if name.endswith(("Dto", "DTO", "Request", "Response")):
            return "dto"
        return "other"
    # TypeScript (NestJS)
    if "Controller" in ann:
        return "controller"
    if name.endswith("Repository"):
        return "repository"
    if name.endswith("Service"):
        return "service"
    if name.endswith(("Dto", "DTO")):
        return "dto"
    if name.endswith("Module"):
        return "config"
    return "other"


def _calls_in(block: str, absolute_start: int, text: str) -> list[dict]:
    calls = []
    for m in CALL.finditer(block):
        chain = [p.strip() for p in m.group(1).split(".")]
        calls.append({"receiver": chain[-1], "method": m.group(2),
                      "line": line_at(text, absolute_start + m.start())})
    return calls


def _parse_class(text: str, rel: str, lang: str, match: re.Match) -> dict:
    kind_word, name, header = match.group(1), match.group(2), match.group(3)
    open_abs = match.end() - 1
    body = text[open_abs + 1:_matching_brace(text, open_abs)]
    annotations = _annotations_before(text, match.start())
    kind = _kind(lang, name, header, annotations, rel)
    repo = REPOSITORY_BASE.search(header)
    fields: list[dict] = []
    methods: list[dict] = []
    if lang == "Kotlin":  # class OrderService(private val repo: OrderRepository) : Base(): the primary constructor
        lead = re.match(r"\s*(?:(?:@\w+|private|protected|public|internal)\s+)*(?:constructor\s*)?(?=\()", header)
        if lead:
            open_pos = lead.end()
            depth, close = 0, len(header)
            for index in range(open_pos, len(header)):
                depth += {"(": 1, ")": -1}.get(header[index], 0)
                if depth == 0:
                    close = index
                    break
            for param in re.finditer(r"(?:@\w+(?:\([^)]*\))?\s*)*(?:(?:private|protected|public|internal|override)\s+)*"
                                     r"(?:val|var)?\s*(\w+)\s*:\s*([\w.]+)", header[open_pos + 1:close]):
                fields.append({"type": param.group(2).split(".")[-1], "name": param.group(1)})
    for member_kind, header_text, block, offset in _members(body):
        absolute_block = open_abs + 1 + offset
        if member_kind == "block":
            clean = _clean_header(header_text)
            if lang == "Kotlin":  # properties declared before this function share its header (no semicolons)
                before_fun = clean.rsplit(" fun ", 1)[0] if " fun " in f" {clean}" else ""
                for prop in re.finditer(r"(?:lateinit\s+)?(?:val|var)\s+(\w+)\s*:\s*([\w.]+)", before_fun):
                    fields.append({"type": prop.group(2).split(".")[-1], "name": prop.group(1)})
            if "(" in clean:
                method_name = _method_signature(clean)
                if method_name:
                    params = _split_params(_params_text(clean, method_name), lang)
                    # constructor: injected dependencies are fields (Java/C# use the class name, TypeScript 'constructor')
                    is_constructor = method_name == name or (lang == "TypeScript" and method_name == "constructor")
                    if is_constructor:
                        fields.extend(params)
                    methods.append({"name": method_name, "line": line_at(text, absolute_block - 1),
                                    "params": params, "constructor": is_constructor,
                                    "calls": _calls_in(block, absolute_block, text)})
                continue
            if lang == "C#" and re.search(r"\bget\s*[;=]", block):  # property with accessors
                prop = re.search(r"([\w<>\[\].?]+)\s+(\w+)\s*$", clean)
                if prop:
                    fields.append({"type": re.sub(r"<.*", "", prop.group(1)), "name": prop.group(2)})
            continue
        clean = _clean_header(header_text)
        if not clean:
            continue
        expression = EXPRESSION_METHOD.search(clean)
        if expression:  # C# expression-bodied member: public IActionResult List() => Ok(service.All());
            methods.append({"name": expression.group(1), "line": line_at(text, open_abs),
                            "params": _split_params(expression.group(2), lang), "constructor": False,
                            "calls": _calls_in(clean[expression.end():], open_abs, text)})
            continue
        if "(" in clean:  # abstract or interface method
            method_name = _method_signature(clean)
            if method_name and method_name != name:
                methods.append({"name": method_name, "line": line_at(text, open_abs),
                                "params": _split_params(_params_text(clean, method_name), lang),
                                "constructor": False, "calls": []})
            continue
        if lang == "TypeScript":
            field = re.match(r"(?:(?:private|public|protected|readonly)\s+)*(\w+)\??\s*:\s*([\w<>\[\]|. ]+?)\s*(?:=.*)?$", clean)
            if field:
                fields.append({"type": re.sub(r"<.*", "", field.group(2).split("|")[0].strip()), "name": field.group(1)})
            continue
        if lang == "Kotlin":  # Kotlin has no semicolons: one statement may hold several property declarations
            for prop in re.finditer(r"(?:lateinit\s+)?(?:val|var)\s+(\w+)\s*:\s*([\w.]+)", clean):
                fields.append({"type": prop.group(2).split(".")[-1], "name": prop.group(1)})
            continue
        field = re.match(ACCESS + r"([\w<>\[\].?]+)\s+(\w+)\s*(?:=.*)?$", clean, re.S)
        if field and field.group(1) not in ("return", "throw", "new", "else"):
            fields.append({"type": re.sub(r"<.*", "", field.group(1)), "name": field.group(2)})
    dbsets = {m.group(2): m.group(1) for m in DBSET_PROPERTY.finditer(body)} if kind == "context" else {}
    window = text[max(0, match.start() - 500):match.start()]
    table_names = re.findall(r'@Table\s*\(\s*(?:name\s*=\s*)?"(\w+)"', window)
    return {
        "name": name, "kind": kind, "language": lang, "file": rel, "line": line_at(text, match.start()),
        "declared_as": kind_word, "annotations": annotations,
        "header": re.sub(r"\s+", " ", header).strip()[:160],
        "entity": repo.group(1) if repo else "", "table": table_names[-1] if table_names else "",
        "fields": fields, "methods": methods, "dbsets": dbsets,
    }


def _params_text(clean: str, method_name: str) -> str:
    """Parameter text of the last signature named method_name in a cleaned header."""
    match = re.search(re.escape(method_name) + r"\s*\(([^()]*)\)", clean)
    return match.group(1) if match else ""


def scan_structure(root: Path, inventory: ProjectInventory, max_bytes: int, limitations: list[str]) -> list[Evidence]:
    evidence: list[Evidence] = []
    entity_names: set[str] = set()
    for source in inventory.files:
        if source.category != "source" or source.language not in STRUCTURE_LANGUAGES:
            continue
        text = read_text(root / source.rel, max_bytes)
        if text is None:
            continue
        try:
            entity_names.update(DBSET_TYPE.findall(text))
            for match in CLASS_DECL.finditer(text):
                info = _parse_class(text, source.rel, source.language, match)
                chain = chain_from_file(source.rel) or chain_from_name(info["name"])
                evidence.append(Evidence("class", source.rel, info["line"], chain, info))
        except Exception as exc:  # one unusual file must not stop the analysis of the rest of the project
            log.exception("Structure analysis failed for %s", source.rel)
            limitations.append(f"Could not read class structure of {source.rel} ({type(exc).__name__}: {exc}).")
    # a class named in a DbSet<T> of the database context is an entity, even without an [Table] attribute
    for item in evidence:
        if item.data["kind"] == "other" and item.data["name"] in entity_names:
            item.data["kind"] = "entity"
    log.info("Structure analysis: %d classes", len(evidence))
    return evidence
