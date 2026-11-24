"""Shared helpers and the Evidence record used by every discovery engine."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from autotest_architect.logger import get_logger

log = get_logger("discovery")

# Tokens that describe structure rather than business meaning. They never become module names.
GENERIC_TOKENS = frozenset({
    "enum", "enums", "wwwroot", "sql", "database", "dbcontext", "context", "data", "api", "apis", "v1", "v2", "v3", "v4", "rest", "web", "src", "app", "apps", "component", "components",
    "page", "pages", "view", "views", "route", "routes", "router", "controller", "controllers", "service",
    "services", "model", "models", "entity", "entities", "index", "main", "common", "shared", "util",
    "utils", "helper", "helpers", "lib", "core", "dto", "dtos", "config", "configs", "middleware",
    "module", "modules", "feature", "features", "backend", "frontend", "server", "client", "static",
    "public", "assets", "type", "types", "interface", "interfaces", "repository", "repositories", "dao",
    "handler", "handlers", "schema", "schemas", "db", "database", "migration", "migrations", "test",
    "tests", "spec", "specs", "screen", "screens", "form", "forms", "list", "lists", "detail", "details",
    "new", "edit", "create", "update", "delete", "id", "ids", "search", "export", "import", "all", "count",
    "ui", "theme", "style", "styles", "hook", "hooks", "store", "stores", "context", "provider", "providers",
    "layout", "layouts", "container", "containers", "shell", "root", "default", "example", "examples",
    "dist", "build", "out", "resources", "java", "main", "net", "com", "org", "demo", "container",
    "generic", "base", "abstract", "impl", "table", "grid", "dialog", "modal", "page",
    "panel", "section", "card", "widget", "wrapper",
})

# Directory names that normally contain one module per child folder.
CONTAINER_DIRS = frozenset({
    "modules", "module", "features", "feature", "pages", "views", "screens", "components", "routes",
    "controllers", "services", "models", "entities", "domain", "apps", "packages", "resources", "api",
})

# Shared UI folders: their files are reusable pieces of screens, never a business resource.
SHARED_UI_DIRS = frozenset({"components", "component"})

# Words stripped from file names before picking a module name (EmployeeListPage -> employee).
FILE_SUFFIX_WORDS = frozenset({"page", "component", "container", "controller", "service", "repository",
                               "routes", "route", "model", "entity", "dto", "schema", "module", "view"})


@dataclass
class Evidence:
    """One observation from the source code, with its location and mapping to a module."""

    kind: str                       # route | nav | form | field | action | api_call | endpoint | entity | rule | ...
    file: str                       # repository-relative POSIX path
    line: int
    chain: list[str] = field(default_factory=list)   # resource tokens, e.g. ["employees", "leaves"]
    data: dict = field(default_factory=dict)
    confidence: str = "Confirmed"   # Confirmed | Inferred
    module_key: str = ""            # filled by module_mapper
    submodule_key: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def read_text(path: Path, max_bytes: int = 1_000_000) -> str | None:
    """Read a text file. Returns None for unreadable or oversized files (recorded as limitations)."""
    try:
        if path.stat().st_size > max_bytes:
            return None
        return path.read_text(encoding="utf-8-sig", errors="replace")  # -sig drops a UTF-8 byte-order mark
    except OSError as exc:
        log.debug("Cannot read %s: %s", path, exc)
        return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def line_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def split_words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return [w.lower() for w in re.split(r"[^A-Za-z0-9]+", spaced) if w]


UNCOUNTABLE = frozenset({"analytics", "statistics", "diagnostics", "logistics", "ethics", "physics",
                         "economics", "mathematics", "news", "status", "settings", "series", "species", "access",
                         "address", "business", "progress", "process", "class", "canvas", "alias", "bus",
                         "campus", "census", "corpus", "virus", "bonus", "apparatus"})


def singular(word: str) -> str:
    """Small, predictable singularisation for resource names (employees -> employee)."""
    if word in UNCOUNTABLE:
        return word
    if word.endswith("es") and word[:-2] in UNCOUNTABLE:  # statuses -> status, addresses -> address, buses -> bus
        return word[:-2]
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("sses", "shes", "ches", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def normalize_token(token: str) -> str:
    """Return the module-style key for a token, or "" if the token is generic or empty."""
    words = split_words(token)
    if not words:
        return ""
    head = words[0]
    if head in GENERIC_TOKENS or head.isdigit():
        return ""
    return singular(head)


def chain_from_path(path: str) -> list[str]:
    """Resource chain of a URL path: /api/v1/employees/{id}/leaves -> [employee, leave]."""
    chain: list[str] = []
    for segment in path.split("/"):
        if not segment or segment.startswith((":", "{", "<", "[", "$", "@", "*")):
            continue
        if segment.endswith(("}", ">", "]")) or "." in segment and not segment.replace(".", "").isalpha():
            continue
        key = normalize_token(segment)
        if key and (not chain or chain[-1] != key):
            chain.append(key)
    return chain


def chain_from_file(rel_path: str) -> list[str]:
    """Resource chain from a repository path (src/modules/billing/invoices/Form.tsx -> [billing, invoice])."""
    parts = rel_path.split("/")
    dirs = [p for p in parts[:-1] if p]
    stem = re.sub(r"\.[^.]+$", "", parts[-1]) if parts else ""
    stem = re.sub(r"\.(test|spec|controller|service|routes?|model|component|module|dto)$", "", stem, flags=re.I)
    lowered = [d.lower() for d in dirs]
    if {"dto", "dtos"} & set(lowered):  # dto/request/LoginRequest.java: Request names the data shape, not a submodule
        stem = re.sub(r"(?<=[a-z0-9])(Request|Response|Dto|DTO)$", "", stem)

    container_index = next((i for i, d in enumerate(lowered) if d in CONTAINER_DIRS), None)
    chain: list[str] = []
    if container_index is not None:
        for name in dirs[container_index + 1:]:
            key = normalize_token(name)
            if key and (not chain or chain[-1] != key):
                chain.append(key)
        if chain:
            return chain
        if lowered[container_index] in SHARED_UI_DIRS:
            return []  # a shared UI component (components/common/StatusChip.jsx) is not a business module
        # a container with nothing under it: the file's own name is the resource (services/OrderService.java)
        return chain_from_name(stem) if stem else []
    # The file's own name decides; the folder above it is used only when the name is generic (models.py in hr/).
    # Walking further up is never done, so a Java package root such as com/hms cannot become a module.
    chain = chain_from_name(stem) if stem else []
    if not chain and dirs:
        key = normalize_token(dirs[-1])
        if not key and re.search(r"\d", dirs[-1]):
            key = re.sub(r"[^a-z0-9]", "", dirs[-1].lower())  # a numbered folder (module07) is itself the name
        if key:
            chain = [key]
    return chain


def chain_from_name(name: str) -> list[str]:
    """Resource chain from a class or file stem: CreateOrderRequest -> [order]; EmployeeLeave -> [employee, leave].
    Generic words are skipped, so the first business word is used."""
    words = [re.sub(r"\d+$", "", w) for w in split_words(name)]  # Page07 -> page, so the generic word is recognised
    words = [w for w in words if w and w not in GENERIC_TOKENS and w not in FILE_SUFFIX_WORDS and not w.isdigit()]
    chain: list[str] = []
    for word in words[:2]:
        key = singular(word)
        if key and (not chain or chain[-1] != key):
            chain.append(key)
    return chain


SOURCE_EXTENSION = re.compile(r"\.(m?jsx?|cjs|tsx?|vue)$")


def import_resolves_to(target: str, file: str) -> bool:
    """True when an import target (relative to the repository) names this source file, with or without its
    extension ('./api' and './api.js' both name src/api.js), or as the index file of a folder."""
    base = SOURCE_EXTENSION.sub("", file)
    target = SOURCE_EXTENSION.sub("", target)
    return target == base or base == target + "/index"


def snake_case(name: str) -> str:
    """SalesOrderItem -> sales_order_item; keeps acronyms whole (OrderID -> order_id)."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def table_key(name: str) -> str:
    """One key per database table, whatever names it: the SQL table 'categories', the class 'Category' and the
    snake-case name 'category' all give 'category'; 'sales_order_items' and 'SalesOrderItem' both give
    'sales_order_item'. Used to merge a table described both by a class and by SQL, and never to merge two
    different tables (PurchaseOrder and PurchaseOrderItem keep different keys)."""
    words = [w for w in re.split(r"[^a-z0-9]+", snake_case(name.strip().strip('`"[]'))) if w]
    if not words:
        return name.lower()
    words[-1] = singular(words[-1])
    return "_".join(words)


def strip_placeholders(text: str) -> str:
    return re.sub(r"\$\{[^}]*\}", "", text)


def mask(value: str) -> str:
    """Masked representation used whenever a secret-like value would otherwise be reported."""
    return "********" if value else ""


def clean_label(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\{[^}]*\}", " ", text)
    return re.sub(r"\s+", " ", text).strip()
