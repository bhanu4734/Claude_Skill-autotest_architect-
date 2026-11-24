"""Go backend discovery: HTTP routes and GORM-style entities.

Recognised, from source text:
  * net/http and Go 1.22 patterns: ``mux.HandleFunc("GET /items/{id}", handler)`` and ``HandleFunc("/items", h)``.
  * Gin, Echo and chi style routes: ``r.GET("/items", handler)``, ``e.POST(...)``, ``r.Get("/items", handler)``.
  * GORM models: a struct whose fields carry ``gorm:`` tags. The table is the GORM default (lower-case plural).

Not recognised (reported as limitations): route groups and prefixes, middleware-based authentication, and
handlers defined in other packages are not followed; their endpoints are reported with the handler name as written.
"""
from __future__ import annotations

import re

from autotest_architect.discovery.common import Evidence, chain_from_file, chain_from_path, line_at, normalize_token, singular

NET_HTTP = re.compile(r"""\b(\w+)\.HandleFunc\(\s*"((?:(GET|POST|PUT|PATCH|DELETE)\s+)?/[^"]*)"\s*,\s*([\w.]+)""")
VERB_CALL = re.compile(r"""\b(\w+)\.(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete)\(\s*"(/[^"]*)"\s*,\s*([\w.]+)""")
STRUCT = re.compile(r"\btype\s+(\w+)\s+struct\s*\{(.*?)\n\}", re.S)
FIELD = re.compile(r"^\s*(\w+)\s+([\w.\*\[\]]+)\s*(`[^`]*`)?", re.M)
GORM_TAG = re.compile(r'gorm:"([^"]*)"')
GO_TYPES = {"string": "text", "int": "integer", "int64": "bigint", "int32": "integer", "uint": "integer",
            "float64": "double precision", "bool": "boolean", "time.Time": "timestamp"}
CRUD = {"GET": "Read", "POST": "Create", "PUT": "Update", "PATCH": "Update", "DELETE": "Delete"}


def _snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()  # keeps acronyms whole: ID, OrderID


def scan_go(rel: str, text: str, evidence: list[Evidence]) -> None:
    for match in NET_HTTP.finditer(text):
        spec, verb, handler = match.group(2), match.group(3), match.group(4)
        method, path = (verb, spec.split(" ", 1)[1]) if verb else ("ANY", spec)
        _emit(evidence, rel, text, match.start(), method, path, handler, "net/http")
    for match in VERB_CALL.finditer(text):
        method = match.group(2).upper()
        _emit(evidence, rel, text, match.start(), method, match.group(3), match.group(4), "Gin/Echo/chi style router")
    for match in STRUCT.finditer(text):
        _emit_entity(evidence, rel, text, match)


def _emit(evidence: list[Evidence], rel: str, text: str, pos: int, method: str, path: str, handler: str,
          framework: str) -> None:
    chain = chain_from_path(path) or chain_from_file(rel)
    evidence.append(Evidence("endpoint", rel, line_at(text, pos), chain, {
        "method": method, "path": path, "handler": handler.split(".")[-1], "framework": framework,
        "auth": "Not evidenced", "roles": [], "status_code": None,
        "crud_op": CRUD.get(method, ""), "chain_hint": "",
    }))


def _emit_entity(evidence: list[Evidence], rel: str, text: str, match: re.Match) -> None:
    name, body = match.group(1), match.group(2)
    if "gorm:" not in body:
        return
    columns, primary = [], []
    for field in FIELD.finditer(body):
        field_name, field_type, tag = field.group(1), field.group(2), field.group(3) or ""
        if field_name[0].islower():
            continue
        gorm = GORM_TAG.search(tag)
        options = gorm.group(1) if gorm else ""
        column = {"name": _snake(field_name), "type": GO_TYPES.get(field_type, field_type)}
        columns.append(column)
        if "primaryKey" in options or field_name == "ID":
            primary.append(column["name"])
    if not columns:
        return
    table = normalize_table(name)
    evidence.append(Evidence("entity", rel, line_at(text, match.start()), chain_from_file(rel) or [normalize_token(singular(name.lower()))], {
        "name": name, "table": table, "technology": "GORM (Go)", "columns": columns,
        "primary_keys": primary or (["id"] if any(c["name"] == "id" for c in columns) else []),
        "foreign_keys": [], "unique_columns": [], "not_null_columns": [],
    }))


def normalize_table(name: str) -> str:
    """GORM default: the struct name in snake case, pluralised (Order -> orders, OrderItem -> order_items,
    Category -> categories, Address -> addresses, Box -> boxes)."""
    snake = _snake(name)
    if re.search(r"[^aeiou]y$", snake):
        return snake[:-1] + "ies"
    if re.search(r"(s|x|z|ch|sh)$", snake):
        return snake + "es"
    return snake + "s"
