"""Database discovery: tables and entities, columns, types, primary/foreign keys, uniqueness,
nullability, check constraints and ORM models.

Supported sources: SQL DDL (CREATE TABLE), SQLAlchemy, Django models, Prisma schema, JPA entities,
Entity Framework Core (DbSet + annotated classes) and Mongoose schemas.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from autotest_architect.discovery.common import (
    Evidence, chain_from_file, chain_from_name, line_at, normalize_token, read_text, snake_case, table_key,
)
from autotest_architect.discovery.repository_discovery import ProjectInventory
from autotest_architect.logger import get_logger

log = get_logger("database")

CREATE_TABLE_RE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s*\(", re.I)
CONSTRAINT_START = re.compile(r"^(PRIMARY\s+KEY|FOREIGN\s+KEY|CONSTRAINT|UNIQUE|CHECK|INDEX|KEY|FULLTEXT)\b", re.I)
MODEL_TYPE_MAP = {
    "CharField": "varchar", "TextField": "text", "IntegerField": "integer", "BigIntegerField": "bigint",
    "SmallIntegerField": "smallint", "FloatField": "float", "DecimalField": "decimal", "BooleanField": "boolean",
    "DateField": "date", "DateTimeField": "datetime", "EmailField": "varchar", "SlugField": "varchar",
    "UUIDField": "uuid", "ForeignKey": "foreign key", "OneToOneField": "foreign key", "AutoField": "serial",
    "BigAutoField": "bigserial", "JSONField": "json", "FileField": "varchar", "ImageField": "varchar",
}


def _strip_identifier(token: str) -> str:
    return token.strip().strip('`"[]')


def chain_from_entity_name(name: str, fallback_rel: str) -> list[str]:
    """Entity resource chain: EmployeeLeave / employee_leave -> [employee, leave]."""
    return chain_from_name(name) or chain_from_file(fallback_rel)


def _split_top_level(body: str) -> list[str]:
    parts, depth, current, quote = [], 0, "", ""
    for char in body:
        if quote:
            current += char
            if char == quote:
                quote = ""
            continue
        if char in "'\"`":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(current.strip())
            current = ""
            continue
        current += char
    if current.strip():
        parts.append(current.strip())
    return parts


def _parse_sql(rel: str, text: str, out: list[Evidence]) -> None:
    for match in CREATE_TABLE_RE.finditer(text):
        table = _strip_identifier(match.group(1).split(".")[-1])
        start = match.end()
        depth, end = 1, start
        while end < len(text) and depth:
            if text[end] == "(":
                depth += 1
            elif text[end] == ")":
                depth -= 1
            end += 1
        body = text[start:end - 1]
        columns: dict[str, dict] = {}
        pks: list[str] = []
        fks: list[dict] = []
        uniques: list[str] = []
        for part in _split_top_level(body):
            if CONSTRAINT_START.match(part):
                pk = re.search(r"PRIMARY\s+KEY\s*\(([^)]*)\)", part, re.I)
                if pk:
                    pks.extend(_strip_identifier(c) for c in pk.group(1).split(","))
                for fk in re.finditer(r"FOREIGN\s+KEY\s*\(([^)]*)\)\s*REFERENCES\s+[`\"\[]?([\w.]+)[`\"\]]?\s*\(([^)]*)\)", part, re.I):
                    fks.append({"column": _strip_identifier(fk.group(1)), "ref_table": _strip_identifier(fk.group(2).split(".")[-1]),
                                "ref_column": _strip_identifier(fk.group(3))})
                uq = re.search(r"UNIQUE\s*\(([^)]*)\)", part, re.I)
                if uq:
                    uniques.extend(_strip_identifier(c) for c in uq.group(1).split(","))
                check = re.search(r"CHECK\s*\(\s*([`\"\[]?\w+[`\"\]]?)\s+IN\s*\(([^)]*)\)", part, re.I)
                if check:
                    col = _strip_identifier(check.group(1))
                    values = re.findall(r"'([^']*)'", check.group(2))
                    if col in columns:
                        columns[col]["check_values"] = values
                continue
            tokens = part.split(None, 1)
            if not tokens:
                continue
            name = _strip_identifier(tokens[0])
            rest = tokens[1] if len(tokens) > 1 else ""
            type_match = re.match(r"([\w]+(?:\s*\([^)]*\))?(?:\s+(?:UNSIGNED|VARYING|PRECISION))?)", rest, re.I)
            col_type = type_match.group(1).strip() if type_match else ""
            column = {"name": name, "type": col_type, "nullable": "NOT NULL" not in rest.upper(),
                      "primary": bool(re.search(r"PRIMARY\s+KEY", rest, re.I)),
                      "unique": bool(re.search(r"\bUNIQUE\b", rest, re.I))}
            default = re.search(r"DEFAULT\s+(\S+)", rest, re.I)
            if default:
                column["default"] = default.group(1)
            ref = re.search(r"REFERENCES\s+[`\"\[]?([\w.]+)[`\"\]]?\s*\(\s*([`\"\]\[\w]+)\s*\)", rest, re.I)
            if ref:
                fks.append({"column": name, "ref_table": _strip_identifier(ref.group(1).split(".")[-1]),
                            "ref_column": _strip_identifier(ref.group(2))})
            check = re.search(r"CHECK\s*\(\s*\w+\s+IN\s*\(([^)]*)\)", rest, re.I)
            if check:
                column["check_values"] = re.findall(r"'([^']*)'", check.group(1))
            if column["primary"]:
                pks.append(name)
            if column["unique"]:
                uniques.append(name)
            columns[name] = column
        _emit_entity(out, rel, line_at(text, match.start()), table, "SQL DDL", list(columns.values()), pks, fks, uniques)
    _apply_alter_table(text, [e for e in out if e.kind == "entity" and e.file == rel and e.data["technology"] == "SQL DDL"])


ALTER_TABLE_RE = re.compile(r"ALTER\s+TABLE\s+(?:ONLY\s+)?(?:IF\s+EXISTS\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+(.*?);", re.I | re.S)


def _apply_alter_table(text: str, entities: list[Evidence]) -> None:
    """Constraints added after the table was created: ALTER TABLE orders ADD CONSTRAINT fk FOREIGN KEY (customer_id)
    REFERENCES customers(id); ALTER TABLE users ADD UNIQUE (email); ALTER TABLE t ADD PRIMARY KEY (id)."""
    by_table = {e.data["table"].lower(): e for e in entities}
    for match in ALTER_TABLE_RE.finditer(text):
        entity = by_table.get(_strip_identifier(match.group(1).split(".")[-1]).lower())
        if entity is None:
            continue
        body = match.group(2)
        data = entity.data
        for fk in re.finditer(r"FOREIGN\s+KEY\s*\(([^)]*)\)\s*REFERENCES\s+[`\"\[]?([\w.]+)[`\"\]]?\s*\(([^)]*)\)", body, re.I):
            item = {"column": _strip_identifier(fk.group(1)), "ref_table": _strip_identifier(fk.group(2).split(".")[-1]),
                    "ref_column": _strip_identifier(fk.group(3))}
            if item not in data["foreign_keys"]:
                data["foreign_keys"].append(item)
        for uq in re.finditer(r"\bUNIQUE\s*(?:KEY\s+\w+\s*)?\(([^)]*)\)", body, re.I):
            data["unique_columns"] = sorted(set(data["unique_columns"]) | {_strip_identifier(c) for c in uq.group(1).split(",")})
        pk = re.search(r"PRIMARY\s+KEY\s*\(([^)]*)\)", body, re.I)
        if pk:
            data["primary_keys"] = sorted(set(data["primary_keys"]) | {_strip_identifier(c) for c in pk.group(1).split(",")})
        for nn in re.finditer(r"ALTER\s+(?:COLUMN\s+)?[`\"\[]?(\w+)[`\"\]]?\s+SET\s+NOT\s+NULL", body, re.I):
            data["not_null_columns"] = sorted(set(data["not_null_columns"]) | {nn.group(1)})


def _resolve_class_references(evidence: list[Evidence]) -> None:
    """A JPA relation names a class (@ManyToOne Category category); the foreign key points at that class's table."""
    table_of = {e.data["name"]: e.data["table"] for e in evidence if e.kind == "entity"}
    sql_tables = {table_key(e.data["table"]): e.data["table"] for e in evidence
                  if e.kind == "entity" and e.data.get("technology") == "SQL DDL"}
    for item in evidence:
        if item.kind != "entity":
            continue
        for fk in item.data.get("foreign_keys", []):
            if fk.pop("ref_class", False):
                table = table_of.get(fk["ref_table"], snake_case(fk["ref_table"]))
                fk["ref_table"] = sql_tables.get(table_key(table), table)  # the name the schema uses, when known


def _emit_entity(out: list[Evidence], rel: str, line: int, name: str, technology: str, columns: list[dict],
                 pks: list[str], fks: list[dict], uniques: list[str], confidence: str = "Confirmed",
                 chain: list[str] | None = None, table: str | None = None) -> None:
    pk_set = set(pks) | {c["name"] for c in columns if c.get("primary")}
    for c in columns:
        c["primary"] = c["name"] in pk_set
        if c["primary"]:
            c["nullable"] = False
    fk_list = list(fks)
    not_null = [c["name"] for c in columns if not c.get("nullable", True)]
    unique_cols = sorted(set(uniques) | {c["name"] for c in columns if c.get("unique")})
    out.append(Evidence("entity", rel, line, chain or chain_from_entity_name(name, rel), {
        "name": name, "table": table or name, "technology": technology, "columns": columns,
        "primary_keys": sorted(pk_set), "foreign_keys": fk_list, "unique_columns": unique_cols,
        "not_null_columns": not_null,
    }, confidence))


def _parse_python_models(rel: str, text: str, out: list[Evidence]) -> None:
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError:
        return
    for node in tree.body if isinstance(tree, ast.Module) else []:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [ast.unparse(b) if hasattr(ast, "unparse") else "" for b in node.bases]
        table = ""
        columns: list[dict] = []
        pks: list[str] = []
        fks: list[dict] = []
        uniques: list[str] = []
        technology = ""
        if any(b.endswith("models.Model") or b == "Model" for b in bases) and "AbstractUser" not in bases:
            technology = "Django ORM"
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                    target = stmt.targets[0] if stmt.targets and isinstance(stmt.targets[0], ast.Name) else None
                    func = ast.unparse(stmt.value.func) if hasattr(ast, "unparse") else ""
                    field_name = func.split(".")[-1]
                    if target is None or field_name not in MODEL_TYPE_MAP and not field_name.endswith("Field"):
                        continue
                    kwargs = {kw.arg: kw.value for kw in stmt.value.keywords}
                    null = isinstance(kwargs.get("null"), ast.Constant) and kwargs["null"].value is True
                    col = {"name": target.id, "type": MODEL_TYPE_MAP.get(field_name, field_name),
                           "nullable": null, "primary": isinstance(kwargs.get("primary_key"), ast.Constant) and kwargs["primary_key"].value is True,
                           "unique": isinstance(kwargs.get("unique"), ast.Constant) and kwargs["unique"].value is True}
                    if isinstance(kwargs.get("max_length"), ast.Constant):
                        col["max_length"] = kwargs["max_length"].value
                    if field_name in ("ForeignKey", "OneToOneField") and stmt.value.args:
                        ref = ast.unparse(stmt.value.args[0]).strip("'\"").split(".")[-1].lower()
                        fks.append({"column": target.id, "ref_table": ref, "ref_column": "id"})
                        col["fk_target"] = ref
                    if col["primary"]:
                        pks.append(target.id)
                    if col["unique"]:
                        uniques.append(target.id)
                    columns.append(col)
                if isinstance(stmt, ast.ClassDef) and stmt.name == "Meta":
                    for meta in stmt.body:
                        if isinstance(meta, ast.Assign) and isinstance(meta.targets[0], ast.Name) and meta.targets[0].id == "db_table":
                            if isinstance(meta.value, ast.Constant):
                                table = str(meta.value.value)
            if not pks and columns:
                columns.insert(0, {"name": "id", "type": "integer (implicit AutoField)", "nullable": False,
                                   "primary": True, "unique": True})
                pks.append("id")
            table = table or node.name.lower()
        elif any(b.endswith("Base") or b == "Base" or b == "DeclarativeBase" for b in bases) or any(
                isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in s.targets)
                for s in node.body):
            technology = "SQLAlchemy"
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in stmt.targets):
                    table = ast.literal_eval(stmt.value) if isinstance(stmt.value, ast.Constant) else ""
                value = stmt.value if isinstance(stmt, (ast.Assign, ast.AnnAssign)) else None
                name = None
                if isinstance(stmt, ast.Assign) and stmt.targets and isinstance(stmt.targets[0], ast.Name):
                    name = stmt.targets[0].id
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    name = stmt.target.id
                if not name or not isinstance(value, ast.Call):
                    continue
                func = ast.unparse(value.func) if hasattr(ast, "unparse") else ""
                if func.split(".")[-1] not in ("Column", "mapped_column"):
                    continue
                args = value.args
                col_type = ""
                if args and not (isinstance(args[0], ast.Call) and ast.unparse(args[0].func).endswith("ForeignKey")):
                    col_type = ast.unparse(args[0])
                kwargs = {kw.arg: kw.value for kw in value.keywords}
                fk_target = ""
                for arg in args:
                    if isinstance(arg, ast.Call) and ast.unparse(arg.func).endswith("ForeignKey"):
                        fk_target = arg.args[0].value if arg.args and isinstance(arg.args[0], ast.Constant) else ""
                        col_type = col_type or "integer"
                primary = isinstance(kwargs.get("primary_key"), ast.Constant) and kwargs["primary_key"].value is True
                nullable = not (isinstance(kwargs.get("nullable"), ast.Constant) and kwargs["nullable"].value is False) and not primary
                unique = isinstance(kwargs.get("unique"), ast.Constant) and kwargs["unique"].value is True
                col = {"name": name, "type": col_type, "nullable": nullable, "primary": primary, "unique": unique}
                if fk_target and "." in fk_target:
                    ref_table, ref_col = fk_target.split(".", 1)
                    fks.append({"column": name, "ref_table": ref_table, "ref_column": ref_col})
                if primary:
                    pks.append(name)
                if unique:
                    uniques.append(name)
                columns.append(col)
            table = table or node.name.lower()
        else:
            continue
        if columns:
            # ORM models belong to their package folder (hr/models.py -> hr); the model is the submodule.
            # Without a folder, the class name decides, as for SQL tables.
            app_chain = chain_from_file(rel)[:1]
            model_token = normalize_token(node.name)
            chain = app_chain + [model_token] if app_chain and model_token else None
            _emit_entity(out, rel, node.lineno, table, technology, columns, pks, fks, uniques, chain=chain)


def _parse_prisma(rel: str, text: str, out: list[Evidence]) -> None:
    for match in re.finditer(r"^model\s+(\w+)\s*\{(.*?)^\}", text, re.S | re.M):
        name, body = match.group(1), match.group(2)
        columns, pks, fks, uniques = [], [], [], []
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith("//") or line.startswith("@@"):
                if line.startswith("@@unique"):
                    uniques.extend(re.findall(r"\w+", line.split("[", 1)[-1].split("]")[0]))
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            col_name, col_type = parts[0], parts[1]
            nullable = col_type.endswith("?")
            col = {"name": col_name, "type": col_type.rstrip("?[]"), "nullable": nullable,
                   "primary": "@id" in line, "unique": "@unique" in line}
            rel_match = re.search(r"@relation\([^)]*fields:\s*\[(\w+)\]", line)
            if rel_match:
                fks.append({"column": rel_match.group(1), "ref_table": col_type.rstrip("?[]"), "ref_column": "id"})
            if col["primary"]:
                pks.append(col_name)
            if col["unique"]:
                uniques.append(col_name)
            columns.append(col)
        if columns:
            _emit_entity(out, rel, line_at(text, match.start()), name, "Prisma", columns, pks, fks, uniques)


JPA_CLASS = re.compile(
    r"(?:@Entity\b[^\n]*\n(?:\s*@[^\n]*\n)*)\s*(?:(?:public|protected|abstract|final|open|data)\s+)*class\s+(\w+)")
NOT_COLUMNS = ("@Transient", "@OneToMany", "@ManyToMany", "@ElementCollection")
COLLECTION_TYPE = re.compile(r"^(?:List|Set|Collection|Map|MutableList|MutableSet|Iterable)\b")


def _jpa_column(name: str, col_type: str, ann: str, fks: list[dict]) -> dict | None:
    """One JPA field as a column, or None when the field is not stored in this table (collections, @Transient)."""
    if any(marker in ann for marker in NOT_COLUMNS) or COLLECTION_TYPE.match(col_type):
        return None
    col_name_m = re.search(r"@Column\([^)]*name\s*=\s*\"(\w+)\"", ann)
    col_name = col_name_m.group(1) if col_name_m else snake_case(name)
    primary = "@Id" in ann
    nullable = not re.search(r"nullable\s*=\s*false|@NotNull|@NotBlank|@NonNull|optional\s*=\s*false", ann)
    col = {"name": col_name, "type": col_type, "nullable": nullable and not primary, "primary": primary,
           "unique": bool(re.search(r"unique\s*=\s*true", ann))}
    length_m = re.search(r"length\s*=\s*(\d+)", ann)
    if length_m:
        col["max_length"] = int(length_m.group(1))
    if re.search(r"@(?:ManyToOne|OneToOne)", ann) or "@JoinColumn" in ann:
        join = re.search(r"@JoinColumn\([^)]*name\s*=\s*\"(\w+)\"", ann)
        col["name"] = join.group(1) if join else snake_case(name) + "_id"
        # the referenced class; mapped to its table once every entity of the project is known
        fks.append({"column": col["name"], "ref_table": col_type.split("<")[-1].strip(">?"), "ref_column": "id",
                    "ref_class": True})
    return col


def _parse_jvm(rel: str, text: str, out: list[Evidence]) -> None:
    if "@Entity" not in text:
        return
    for cls in JPA_CLASS.finditer(text):
        name = cls.group(1)
        table_m = re.search(r"@Table\(\s*(?:name\s*=\s*)?\"(\w+)\"", text[max(0, cls.start() - 200):cls.end()])
        # Spring Boot's default naming: the class name in snake case (SalesOrderItem -> sales_order_item)
        table = table_m.group(1) if table_m else snake_case(name)
        columns, pks, fks, uniques = [], [], [], []
        after = text[cls.end():]
        if after.lstrip().startswith("("):  # Kotlin: @Entity data class Product(@Id val id: Long, val name: String)
            open_pos = cls.end() + after.index("(")
            params = text[open_pos + 1:_matching_paren(text, open_pos)]
            for param in re.finditer(r"((?:@\w+(?:\([^)]*\))?\s*)*)(?:val|var)\s+(\w+)\s*:\s*([\w<>?.]+)", params):
                col = _jpa_column(param.group(2), param.group(3).rstrip("?"), param.group(1), fks)
                if col:
                    columns.append(col)
        body_start = text.find("{", cls.end())
        if body_start >= 0 and "class " not in text[cls.end():body_start]:
            body = text[body_start + 1:_matching_brace(text, body_start)]
            pending: list[str] = []
            depth = 0
            for line in body.splitlines():
                stripped = line.strip()
                if depth == 0:  # annotations may share the line with their field: @Id var id: Long = 0
                    lead = re.match(r"((?:@[\w.]+(?:\([^)]*\))?\s*)+)(.*)$", stripped)
                    if lead:
                        pending.append(lead.group(1))
                        stripped = lead.group(2).strip()
                        if not stripped:
                            depth += line.count("{") - line.count("}")
                            continue
                field = re.match(r"(?:(?:private|protected|public|final|lateinit|open)\s+)*(?:(?:val|var)\s+(\w+)\s*:\s*([\w<>?.,\[\] ]+?)"
                                 r"|([\w<>\[\],.? ]+?)\s+(\w+))\s*(?:=[^;]*)?;?\s*$", stripped)
                if depth == 0 and field and not re.match(r"(?:return|throw|import|package)\b", stripped) \
                        and "(" not in stripped.split("=")[0] and not re.search(r"\bstatic\b", stripped):
                    field_name = field.group(1) or field.group(4)
                    field_type = (field.group(2) or field.group(3) or "").strip().rstrip("?")
                    col = _jpa_column(field_name, field_type, " ".join(pending), fks)
                    if col:
                        columns.append(col)
                pending = []
                depth += line.count("{") - line.count("}")
        for col in columns:
            if col["primary"]:
                pks.append(col["name"])
            if col["unique"]:
                uniques.append(col["name"])
        if columns:
            _emit_entity(out, rel, line_at(text, cls.start()), name, "JPA / Hibernate", columns, pks, fks, uniques,
                         table=table)


def _matching_paren(text: str, open_pos: int) -> int:
    depth = 0
    for index in range(open_pos, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return len(text)


def _matching_brace(text: str, open_pos: int) -> int:
    depth = 0
    for index in range(open_pos, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    return len(text)


DBSET_RE = re.compile(r"DbSet<(\w+)>")


def collect_dbset_names(texts: dict[str, str]) -> set[str]:
    """Entity classes are usually declared in their own file, while DbSet<T> sits in the DbContext.
    Collect DbSet names across the whole repository first."""
    names: set[str] = set()
    for rel, text in texts.items():
        if rel.endswith(".cs"):
            names.update(DBSET_RE.findall(text))
    return names


def _parse_csharp(rel: str, text: str, out: list[Evidence], dbsets: set[str] | None = None) -> None:
    dbsets = dbsets if dbsets is not None else set(DBSET_RE.findall(text))
    for cls in re.finditer(r"class\s+(\w+)\b", text):
        name = cls.group(1)
        if name not in dbsets and not re.search(r"\[Table\(", text[max(0, cls.start() - 80):cls.start()]):
            continue
        body_start = text.find("{", cls.end())
        if body_start < 0:
            continue
        body = text[body_start:_matching_brace(text, body_start)]
        columns, pks, fks, uniques = [], [], [], []
        pending: list[str] = []
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                pending.append(stripped)
                continue
            prop = re.match(r"public\s+([\w<>\[\],.?]+)\s+(\w+)\s*\{\s*get;", stripped)
            if not prop:
                pending = []
                continue
            ann = " ".join(pending)
            col_type, col_name = prop.group(1), prop.group(2)
            primary = "[Key]" in ann or col_name == "Id" and not pks
            value_types = ("int", "long", "bool", "decimal", "double", "float", "Guid", "DateTime", "DateOnly")
            nullable = (not primary) and ("[Required]" not in ann) and (col_type.endswith("?") or col_type not in value_types)
            col ={"name": col_name, "type": col_type, "nullable": nullable, "primary": primary, "unique": "[Index" in ann and "Unique" in ann}
            max_m = re.search(r"\[(?:MaxLength|StringLength)\(\s*(\d+)", ann)
            if max_m:
                col["max_length"] = int(max_m.group(1))
            if primary:
                pks.append(col_name)
            columns.append(col)
            pending = []
        if columns:
            _emit_entity(out, rel, line_at(text, cls.start()), name, "Entity Framework Core", columns, pks, fks, uniques)


def _parse_mongoose(rel: str, text: str, out: list[Evidence]) -> None:
    for match in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*new\s+(?:mongoose\.)?Schema\(\s*\{", text):
        body_start = text.find("{", match.start())
        body = text[body_start:_matching_brace(text, body_start)]
        columns, uniques = [], []
        for field in re.finditer(r"(\w+)\s*:\s*(\{[^{}]*\}|[\w.]+)", body):
            name, spec = field.group(1), field.group(2)
            if name in ("type", "required", "unique", "default", "ref", "enum", "min", "max"):
                continue
            required = bool(re.search(r"required\s*:\s*true", spec))
            col_type = re.search(r"type\s*:\s*([\w.]+)", spec)
            col = {"name": name, "type": (col_type.group(1) if col_type else spec.strip()).replace("Schema.Types.", ""),
                   "nullable": not required, "primary": name == "_id", "unique": bool(re.search(r"unique\s*:\s*true", spec))}
            if col["unique"]:
                uniques.append(name)
            columns.append(col)
        entity = re.sub(r"Schema$", "", match.group(1))
        if columns:
            _emit_entity(out, rel, line_at(text, match.start()), entity, "MongoDB (Mongoose)", columns, [], [], uniques)


def scan_database(root: Path, inventory: ProjectInventory, max_bytes: int,
                  limitations: list[str]) -> tuple[list[Evidence], list[str]]:
    evidence: list[Evidence] = []
    inspected: list[str] = []
    texts: dict[str, str] = {}
    for source in inventory.files:
        if source.category != "source" or source.language not in ("SQL", "Python", "Prisma", "Java", "Kotlin", "C#", "JavaScript", "TypeScript"):
            continue
        if source.rel.endswith(".d.ts"):
            continue
        text = read_text(root / source.rel, max_bytes)
        if text is not None:
            texts[source.rel] = text
    dbsets = collect_dbset_names(texts)
    for source in inventory.files:
        text = texts.get(source.rel)
        if text is None:
            continue
        try:
            if source.language == "SQL":
                _parse_sql(source.rel, text, evidence)
            elif source.language == "Python":
                _parse_python_models(source.rel, text, evidence)
            elif source.language == "Prisma":
                _parse_prisma(source.rel, text, evidence)
            elif source.language in ("Java", "Kotlin"):
                _parse_jvm(source.rel, text, evidence)
            elif source.language == "C#":
                _parse_csharp(source.rel, text, evidence, dbsets)
            elif source.language in ("JavaScript", "TypeScript"):
                _parse_mongoose(source.rel, text, evidence)
        except Exception as exc:  # one unusual file must not stop the analysis of the rest of the project
            log.exception("Database analysis failed for %s", source.rel)
            limitations.append(f"Could not analyse {source.rel} ({type(exc).__name__}: {exc}); its entities are missing.")
        inspected.append(source.rel)
    _resolve_class_references(evidence)
    log.info("Database discovery: %d entities", sum(1 for e in evidence if e.kind == "entity"))
    return evidence, inspected
