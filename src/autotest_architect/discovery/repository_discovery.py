"""Repository discovery: project structure, languages, frameworks, entry points, configuration,
CI/CD, deployment, environment variable names and secret-like settings (values are never stored).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from autotest_architect.config import TEST_DIRS, Config
from autotest_architect.discovery.common import mask, read_text, sha256_file
from autotest_architect.logger import get_logger

log = get_logger("repository")

LANGUAGE_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".vue": "Vue", ".html": "HTML", ".htm": "HTML",
    ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".sql": "SQL", ".prisma": "Prisma",
    ".go": "Go", ".rb": "Ruby", ".php": "PHP", ".rs": "Rust", ".dart": "Dart", ".swift": "Swift",
}
ANALYSED_LANGUAGES = frozenset({"Python", "JavaScript", "TypeScript", "Vue", "HTML", "Java", "Kotlin",
                                "C#", "SQL", "Prisma", "Dart", "Go"})
IMAGE_EXT = frozenset({".png", ".jpg", ".jpeg", ".svg", ".pdf", ".gif", ".webp"})
DIAGRAM_SOURCE_EXT = frozenset({".mmd", ".mermaid", ".puml", ".plantuml", ".drawio", ".dot"})
DIAGRAM_NAME_HINT = re.compile(r"(architect|diagram|erd|data[-_ ]?flow|system[-_ ]?design|topology|context)", re.I)

PY_PACKAGES = {
    "django": ("Django", "Backend"), "flask": ("Flask", "Backend"), "fastapi": ("FastAPI", "Backend"),
    "djangorestframework": ("Django REST Framework", "Backend"), "sqlalchemy": ("SQLAlchemy", "Database access"),
    "pydantic": ("Pydantic", "Backend"), "psycopg2": ("PostgreSQL", "Database"),
    "psycopg2-binary": ("PostgreSQL", "Database"), "psycopg": ("PostgreSQL", "Database"),
    "pymysql": ("MySQL", "Database"), "mysqlclient": ("MySQL", "Database"), "pymongo": ("MongoDB", "Database"),
    "celery": ("Celery", "Background jobs"), "stripe": ("Stripe", "External service"),
    "twilio": ("Twilio", "External service"), "boto3": ("AWS SDK", "External service"),
    "redis": ("Redis", "Database"),
}
JS_PACKAGES = {
    "react": ("React", "Frontend"), "@angular/core": ("Angular", "Frontend"), "vue": ("Vue", "Frontend"),
    "next": ("Next.js", "Frontend"), "express": ("Express", "Backend"), "@nestjs/core": ("NestJS", "Backend"),
    "fastify": ("Fastify", "Backend"), "koa": ("Koa", "Backend"), "mongoose": ("MongoDB (Mongoose)", "Database"),
    "pg": ("PostgreSQL", "Database"), "mysql": ("MySQL", "Database"), "mysql2": ("MySQL", "Database"),
    "@prisma/client": ("Prisma", "Database access"), "sequelize": ("Sequelize", "Database access"),
    "typeorm": ("TypeORM", "Database access"), "knex": ("Knex", "Database access"),
    "stripe": ("Stripe", "External service"), "twilio": ("Twilio", "External service"),
    "@sendgrid/mail": ("SendGrid", "External service"), "aws-sdk": ("AWS SDK", "External service"),
    "redis": ("Redis", "Database"), "ioredis": ("Redis", "Database"),
}
JAVA_TOKENS = {
    "spring-boot": ("Spring Boot", "Backend"), "spring-boot-starter-data-jpa": ("JPA / Hibernate", "Database access"),
    "spring-boot-starter-web": ("Spring MVC", "Backend"), "spring-boot-starter-security": ("Spring Security", "Backend"),
    "postgresql": ("PostgreSQL", "Database"), "mysql-connector": ("MySQL", "Database"),
    "ojdbc": ("Oracle", "Database"), "mssql-jdbc": ("SQL Server", "Database"), "mongodb-driver": ("MongoDB", "Database"),
}
CSHARP_TOKENS = {
    "Microsoft.AspNetCore": ("ASP.NET Core", "Backend"), "Microsoft.EntityFrameworkCore": ("Entity Framework Core", "Database access"),
    "Npgsql": ("PostgreSQL", "Database"), "Microsoft.EntityFrameworkCore.SqlServer": ("SQL Server", "Database"),
    "Pomelo.EntityFrameworkCore.MySql": ("MySQL", "Database"), "Oracle.EntityFrameworkCore": ("Oracle", "Database"),
    "MongoDB.Driver": ("MongoDB", "Database"),
}
IMAGE_SERVICES = {
    "postgres": "PostgreSQL", "mysql": "MySQL", "mariadb": "MariaDB", "mongo": "MongoDB",
    "redis": "Redis", "rabbitmq": "RabbitMQ", "kafka": "Kafka", "mssql": "SQL Server",
    "sqlserver": "SQL Server", "oracle": "Oracle", "elasticsearch": "Elasticsearch",
}

SECRET_KEY_RE = re.compile(
    r"""(?i)\b((?:\w[\w.\-]*?)?(?:password|passwd|pwd|secret(?:[_-]?key)?|client[_-]?secret|api[_-]?key|access[_-]?token|auth[_-]?token|private[_-]?key))"""
    r"""["']?\s*[:=]\s*(["']?)([^"'\s,;}{]+)""")  # "ApiKey": "x" too; group 2: opening quote (if any), group 3: value
GO_TOKENS = {
    "github.com/gin-gonic/gin": ("Gin", "Backend"), "github.com/labstack/echo": ("Echo", "Backend"),
    "github.com/go-chi/chi": ("chi", "Backend"), "github.com/gofiber/fiber": ("Fiber", "Backend"),
    "github.com/gorilla/mux": ("Gorilla mux", "Backend"), "gorm.io/gorm": ("GORM", "Database access"),
    "github.com/lib/pq": ("PostgreSQL", "Database"), "github.com/jackc/pgx": ("PostgreSQL", "Database"),
    "github.com/go-sql-driver/mysql": ("MySQL", "Database"), "go.mongodb.org/mongo-driver": ("MongoDB", "Database"),
}
OTHER_TOKENS = {  # manifests of stacks this version does not analyse: named so the report is honest about them
    "gemfile": {"rails": ("Ruby on Rails", "Backend"), "sinatra": ("Sinatra", "Backend")},
    "composer.json": {"laravel/framework": ("Laravel", "Backend"), "symfony/": ("Symfony", "Backend")},
    "cargo.toml": {"actix-web": ("Actix Web", "Backend"), "axum": ("Axum", "Backend"), "rocket": ("Rocket", "Backend")},
    "pubspec.yaml": {"flutter:": ("Flutter", "Frontend"), "dio:": ("Dio HTTP client", "Frontend"),
                     "http:": ("Dart http", "Frontend")},
}
AUTH_SIGNALS = (  # how people sign in, from libraries and code
    (r"io\.jsonwebtoken|jjwt|jsonwebtoken|PyJWT|\bimport jwt\b|from jose\b|JwtBearer|System\.IdentityModel\.Tokens\.Jwt|"
     r"@nestjs/jwt|golang-jwt|jwt-go", "JSON Web Tokens (JWT)"),
    (r"oauth2Login|spring-boot-starter-oauth2|passport-google|passport-oauth|AddOpenIdConnect|next-auth|authlib", "OAuth 2 / OpenID Connect"),
    (r"express-session|SessionMiddleware|HttpSession|session\[|flask_login|LoginManager\(", "Server sessions"),
    (r"httpBasic\(\)|BasicAuthentication|HTTPBasicAuth", "HTTP Basic authentication"),
    (r"firebase/auth|firebase_auth|FirebaseAuth", "Firebase Authentication"),
    (r"@supabase/supabase-js|supabase\.auth", "Supabase Auth"),
    (r"keycloak", "Keycloak"),
    (r"cognito", "Amazon Cognito"),
)
ENV_KEY_RE = re.compile(r"^\s*([A-Z][A-Z0-9_]{2,})\s*=", re.M)
ENV_CODE_RES = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.(?:environ(?:\.get)?|getenv)\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"os\.environ\[\s*['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"System\.getenv\(\s*\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"Environment\.GetEnvironmentVariable\(\s*\"([A-Z][A-Z0-9_]+)\""),
    re.compile(r"@Value\(\s*\"\$\{([A-Za-z][\w.\-]*)"),
]
ENTRY_NAMES = {
    "main.py", "app.py", "manage.py", "wsgi.py", "asgi.py", "server.js", "app.js", "index.js", "main.js",
    "main.ts", "main.tsx", "Program.cs", "Startup.cs", "Main.java",
}
CONFIG_NAME_RE = re.compile(r"^(application[\w-]*\.(ya?ml|properties)|appsettings[\w.-]*\.json|config\.(ya?ml|json|js|ts|py)|settings\.py|\.env(\..*)?)$", re.I)
CI_PATTERNS = (".github/workflows/", ".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", ".circleci/")
DEPLOY_NAMES = re.compile(r"^(Dockerfile[\w.-]*|docker-compose[\w.-]*\.ya?ml|compose\.ya?ml|Procfile|serverless\.ya?ml|Chart\.ya?ml)$", re.I)


@dataclass
class SourceFile:
    rel: str
    language: str
    category: str                  # source | test | config | doc | ci | deployment | image | diagram-source | other
    size: int
    sha256: str = ""


@dataclass
class ProjectInventory:
    name: str
    root: str
    files: list[SourceFile] = field(default_factory=list)
    language_counts: dict[str, int] = field(default_factory=dict)
    frameworks: list[dict] = field(default_factory=list)       # {name, layer, evidence}
    databases: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    manifest_files: list[str] = field(default_factory=list)
    doc_files: list[str] = field(default_factory=list)
    ci_files: list[str] = field(default_factory=list)
    deployment_files: list[str] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)
    generated_files: list[str] = field(default_factory=list)   # HTML pages this tool wrote or its templates
    diagram_candidates: list[str] = field(default_factory=list)
    env_variables: dict[str, list[str]] = field(default_factory=dict)   # NAME -> files (no values)
    env_files_skipped: list[str] = field(default_factory=list)          # .env files whose contents were not read
    secret_findings: list[dict] = field(default_factory=list)            # file, line, key, value masked
    auth_mechanisms: list[str] = field(default_factory=list)            # JWT, sessions, OAuth ... with evidence
    unsupported_languages: dict[str, int] = field(default_factory=dict)
    compose_services: list[dict] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    @property
    def analysable_files(self) -> list[SourceFile]:
        return [f for f in self.files if f.category == "source" and f.language in ANALYSED_LANGUAGES]

    def languages(self) -> list[str]:
        return sorted(lang for lang in self.language_counts if lang in ANALYSED_LANGUAGES)


def _add_framework(inv: ProjectInventory, name: str, layer: str, evidence: str) -> None:
    if not any(f["name"] == name for f in inv.frameworks):
        inv.frameworks.append({"name": name, "layer": layer, "evidence": evidence})


GENERATED_MARKERS = ('id="report-data"', "__REPORT_DATA__")


def is_generated_page(path: Path) -> bool:
    """An HTML page carrying this tool's data marker is an output or a template of the tool, not a page of the application."""
    text = read_text(path, 2_000_000) or ""
    return any(marker in text for marker in GENERATED_MARKERS)


def _walk(config: Config) -> list[Path]:
    """Collect candidate files, pruning excluded directories and our own output workspace."""
    found: list[Path] = []
    output = config.output_dir
    for dirpath, dirnames, filenames in os.walk(config.project_root):
        current = Path(dirpath)
        kept = []
        for name in dirnames:
            candidate = current / name
            if name in config.excluded_dirs or candidate.resolve() == output:
                continue
            kept.append(name)
        dirnames[:] = sorted(kept)
        for filename in sorted(filenames):
            found.append(current / filename)
    return found


def _classify(rel: str, suffix: str) -> tuple[str, str]:
    """Return (language, category) for a repository-relative path."""
    parts = rel.lower().split("/")
    name = parts[-1]
    language = LANGUAGE_BY_EXT.get(suffix, "")
    in_test_dir = any(p in TEST_DIRS for p in parts[:-1])
    is_test_name = bool(re.search(r"(^test_.*\.py$|_test\.py$|\.(test|spec)\.[jt]sx?$|test\.java$|tests\.java$|it\.java$|tests?\.cs$)", name))
    if in_test_dir or is_test_name:
        return language, "test"
    if rel.startswith(".github/workflows/") or any(rel.endswith(p) or p in rel for p in CI_PATTERNS):
        return language, "ci"
    if DEPLOY_NAMES.match(parts[-1]) or any(p in parts for p in ("k8s", "helm", "deploy", "terraform")) and suffix in (".yml", ".yaml", ".tf"):
        return language, "deployment"
    if CONFIG_NAME_RE.match(parts[-1]) or name in ("package.json", "tsconfig.json", "angular.json", "vite.config.ts",
                                                    "webpack.config.js", "pyproject.toml", "setup.cfg", "pom.xml",
                                                    "build.gradle", "build.gradle.kts", "go.mod", "Gemfile",
                                                    "composer.json", "Cargo.toml", "Pipfile") or suffix == ".csproj":
        return language, "config"
    if name.startswith("requirements") and name.endswith(".txt"):
        return language, "config"
    if suffix in (".md", ".rst", ".txt", ".adoc") and (name.startswith("readme") or "docs" in parts[:-1] or suffix == ".md"):
        return language, "doc"
    if suffix in IMAGE_EXT:
        return language, "image"
    if suffix in DIAGRAM_SOURCE_EXT:
        return language, "diagram-source"
    if language:
        return language, "source"
    if suffix in (".yml", ".yaml", ".json", ".xml", ".properties", ".toml", ".ini", ".cfg", ".env", ".gradle"):
        return language, "config"
    return language, "other"


def scan_repository(config: Config) -> ProjectInventory:
    """Inventory the repository and read every analysable file once for configuration evidence."""
    inv = ProjectInventory(name=config.project_root.name, root=str(config.project_root))
    paths = _walk(config)
    log.info("Repository walk found %d files", len(paths))

    for path in paths:
        rel = path.relative_to(config.project_root).as_posix()
        suffix = path.suffix.lower()
        language, category = _classify(rel, suffix if not path.name.lower().startswith(".env") else ".env")
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if category == "source" and language == "HTML" and is_generated_page(path):
            # a page this tool writes (or its template): it is output, not the application under test
            inv.generated_files.append(rel)
            continue
        if size > config.max_file_bytes and category in ("source", "config", "ci", "deployment", "test"):
            inv.limitations.append(f"Skipped oversized file (> {config.max_file_bytes} bytes): {rel}")
            continue
        sha = ""
        if category in ("source", "config", "ci", "deployment"):
            sha = sha256_file(path)
        inv.files.append(SourceFile(rel=rel, language=language or "", category=category, size=size, sha256=sha))
        if language and category in ("source", "config", "ci", "deployment"):  # test code is not the application
            inv.language_counts[language] = inv.language_counts.get(language, 0) + 1

        if category == "test":
            inv.test_files.append(rel)
        elif category == "config":
            inv.config_files.append(rel)
        elif category == "ci":
            inv.ci_files.append(rel)
        elif category == "deployment":
            inv.deployment_files.append(rel)
        elif category == "doc":
            inv.doc_files.append(rel)
        elif category in ("image", "diagram-source") and DIAGRAM_NAME_HINT.search(path.name):
            inv.diagram_candidates.append(rel)

        name_lower = path.name.lower()
        if category == "test":
            pass  # a manifest inside a test fixture is not this project's stack
        elif name_lower in ("package.json", "requirements.txt", "pyproject.toml", "pipfile", "pom.xml",
                          "build.gradle", "build.gradle.kts", "go.mod", "gemfile", "composer.json",
                          "cargo.toml", "pubspec.yaml") or name_lower.endswith(".csproj") or (
                name_lower.startswith("requirements") and name_lower.endswith(".txt")):
            inv.manifest_files.append(rel)
            _parse_manifest(inv, path, name_lower)

        if category == "source" or category == "config" or category == "deployment":
            if name_lower in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
                _parse_compose(inv, path, rel)
        if category == "test":
            pass  # test fixtures hold sample env files; they are not this project's configuration
        elif name_lower.startswith(".env") and not config.read_env:
            inv.env_files_skipped.append(rel)  # listed by name only; contents are not read without permission
        elif category == "config" or name_lower.startswith(".env"):
            _scan_settings_file(inv, path, rel)

        if category == "source" and language in ANALYSED_LANGUAGES:
            _scan_source_file(inv, path, rel)

        if path.name in ENTRY_NAMES or name_lower.endswith("application.java") or name_lower.endswith("application.kt"):
            if category in ("source",):
                inv.entry_points.append(rel)

        if category == "source" and language and language not in ANALYSED_LANGUAGES:
            inv.unsupported_languages[language] = inv.unsupported_languages.get(language, 0) + 1

    _finalise_limitations(inv)
    log.info("Repository discovery: %d languages, %d frameworks, %d entry points",
             len(inv.language_counts), len(inv.frameworks), len(inv.entry_points))
    return inv


def _parse_manifest(inv: ProjectInventory, path: Path, name_lower: str) -> None:
    text = read_text(path) or ""
    if name_lower == "package.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            inv.limitations.append(f"package.json could not be parsed: {path.name}")
            return
        deps = {}
        for section in ("dependencies", "devDependencies"):
            deps.update(data.get(section, {}) or {})
        for dep, (name, layer) in JS_PACKAGES.items():
            if dep in deps:
                _add_framework(inv, name, layer, f"package.json dependency '{dep}'")
                if layer == "Database":
                    inv.databases.append(name)
        if "react-scripts" in deps:
            _add_framework(inv, "Create React App", "Frontend", "package.json dependency 'react-scripts'")
    elif name_lower.startswith("requirements") or name_lower in ("pyproject.toml", "pipfile"):
        for token, (name, layer) in PY_PACKAGES.items():
            if re.search(rf"(?im)(^|[\s\"'\[,]){re.escape(token)}([\s\"'\]=<>~!,]|$)", text):
                _add_framework(inv, name, layer, f"{path.name} package '{token}'")
                if layer == "Database":
                    inv.databases.append(name)
    elif name_lower.endswith(".csproj"):
        for token, (name, layer) in CSHARP_TOKENS.items():
            if token in text:
                _add_framework(inv, name, layer, f"{path.name} package '{token}'")
                if layer == "Database":
                    inv.databases.append(name)
    elif name_lower in OTHER_TOKENS or name_lower == "go.mod":
        tokens = GO_TOKENS if name_lower == "go.mod" else OTHER_TOKENS[name_lower]
        for token, (name, layer) in tokens.items():
            # 'flutter:' and 'http:' are dependency keys at the start of a line, never part of a URL
            found = re.search(rf"(?m)^\s*{re.escape(token)}", text) if token.endswith(":") else token.lower() in text.lower()
            if found:
                _add_framework(inv, name, layer, f"{path.name} dependency '{token.rstrip(':')}'")
                if layer == "Database":
                    inv.databases.append(name)
    else:  # pom.xml, build.gradle(.kts)
        for token, (name, layer) in JAVA_TOKENS.items():
            if token in text:
                _add_framework(inv, name, layer, f"{path.name} dependency '{token}'")
                if layer == "Database":
                    inv.databases.append(name)
    for pattern, mechanism in AUTH_SIGNALS:
        if re.search(pattern, text, re.I) and mechanism not in inv.auth_mechanisms:
            inv.auth_mechanisms.append(mechanism)


def _parse_compose(inv: ProjectInventory, path: Path, rel: str) -> None:
    text = read_text(path) or ""
    for match in re.finditer(r"^\s{2}([A-Za-z0-9_.-]+):\s*$", text, re.M):
        block = text[match.end():match.end() + 400]
        image_match = re.search(r"image:\s*['\"]?([\w./:-]+)", block)
        image = image_match.group(1) if image_match else ""
        technology = next((v for k, v in IMAGE_SERVICES.items() if k in image.lower()), "")
        inv.compose_services.append({"service": match.group(1), "image": image, "technology": technology,
                                     "file": rel})
        if technology and technology not in inv.databases and technology not in (
                "RabbitMQ", "Kafka", "Elasticsearch"):
            inv.databases.append(technology)


def _scan_settings_file(inv: ProjectInventory, path: Path, rel: str) -> None:
    text = read_text(path) or ""
    if path.name.startswith(".env"):
        for match in ENV_KEY_RE.finditer(text):
            inv.env_variables.setdefault(match.group(1), []).append(rel)
    if path.suffix.lower() in (".yml", ".yaml"):
        _record_yaml_secrets(inv, text, rel)
    else:
        _record_secrets(inv, text, rel)


YAML_KEY = re.compile(r"^(\s*)(?:-\s+)?([\w.\-]+)\s*:\s*(.*?)\s*$")


def _record_yaml_secrets(inv: ProjectInventory, text: str, rel: str) -> None:
    """YAML nests keys by indentation; a secret is reported with its full path (spring.datasource.password), so the
    team can find it, not only its last word."""
    stack: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = YAML_KEY.match(line)
        if not match:
            continue
        indent, key, value = len(match.group(1)), match.group(2), match.group(3)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        full = ".".join([k for _, k in stack] + [key])
        if value:
            value = value.split(" #")[0].strip().strip("'\"")
            if SECRET_KEY_RE.match(f"{key}: x") and value and value[:1] not in ("$", "{", "%", "<", "&", "*") \
                    and value.lower() not in ("null", "none", "~", '""', "''"):
                inv.secret_findings.append({"file": rel, "line": number, "key": full, "value": mask(value)})
        else:
            stack.append((indent, key))


def _record_secrets(inv: ProjectInventory, text: str, rel: str, literal_only: bool = False) -> None:
    """literal_only: in source code a secret is a quoted string literal. An unquoted value such as
    jwtUtils.generateToken(...) is code, not a credential."""
    for match in SECRET_KEY_RE.finditer(text):
        if literal_only and not match.group(2):
            continue
        value = match.group(3)
        # placeholders and references are not literal secrets: ${VAR}, {{x}}, %(x)s, and an empty or null value
        if value[:1] in ("$", "{", "%", "<") or value.lower() in ("", "null", "none"):
            continue
        if value.startswith("process.env") or value.startswith("os.") or value.startswith("env("):
            continue
        inv.secret_findings.append({"file": rel, "line": text.count("\n", 0, match.start()) + 1,
                                    "key": match.group(1), "value": mask(value)})


def _scan_source_file(inv: ProjectInventory, path: Path, rel: str) -> None:
    """Source-level signals: env variable names, hard-coded secrets, framework imports."""
    text = read_text(path)
    if text is None:
        inv.limitations.append(f"Unreadable or oversized source file skipped: {rel}")
        return
    for env_re in ENV_CODE_RES:
        for match in env_re.finditer(text):
            inv.env_variables.setdefault(match.group(1), [])
            if rel not in inv.env_variables[match.group(1)]:
                inv.env_variables[match.group(1)].append(rel)
    _record_secrets(inv, text, rel, literal_only=True)
    for pattern, mechanism in AUTH_SIGNALS:
        if mechanism not in inv.auth_mechanisms and re.search(pattern, text):
            inv.auth_mechanisms.append(mechanism)
    import_signals = (
        (r"\bfrom\s+django\b|\bimport\s+django\b", "Django", "Backend"),
        (r"\bfrom\s+flask\b|\bimport\s+flask\b", "Flask", "Backend"),
        (r"\bfrom\s+fastapi\b|\bimport\s+fastapi\b", "FastAPI", "Backend"),
        (r"from\s+['\"]react['\"]|require\(['\"]react['\"]\)", "React", "Frontend"),
        (r"@angular/core", "Angular", "Frontend"),
        (r"from\s+['\"]vue['\"]", "Vue", "Frontend"),
        (r"org\.springframework", "Spring", "Backend"),
        (r"Microsoft\.AspNetCore", "ASP.NET Core", "Backend"),
        (r"from\s+['\"]@nestjs/", "NestJS", "Backend"),
        (r"require\(['\"]express['\"]\)|from\s+['\"]express['\"]", "Express", "Backend"),
    )
    for pattern, name, layer in import_signals:
        if re.search(pattern, text):
            _add_framework(inv, name, layer, f"source import in {rel}")


def _finalise_limitations(inv: ProjectInventory) -> None:
    if inv.env_files_skipped:
        inv.limitations.append(
            f"Environment file(s) were listed but not read, because reading them was not requested: "
            f"{', '.join(inv.env_files_skipped[:10])}. Re-run with read-env set to yes to read their keys (values stay masked).")
    if inv.language_counts.get("Dart"):
        inv.limitations.append("Flutter (Dart): screens, HTTP calls, text fields, navigation and validation messages are "
                               "analysed. Other widgets and business logic in Dart are not analysed yet.")
    if inv.unsupported_languages:
        listing = ", ".join(f"{lang} ({count} files)" for lang, count in sorted(inv.unsupported_languages.items()))
        inv.limitations.append(f"Languages detected but not analysed by this version: {listing}")
    if not any(f["layer"] == "Frontend" for f in inv.frameworks) and not any(
            f.language in ("HTML", "Vue", "TypeScript", "JavaScript", "Dart") and f.category == "source" for f in inv.files):
        inv.limitations.append("No frontend framework or UI source detected; screen and form analysis skipped.")
    if not any(f["layer"] == "Backend" for f in inv.frameworks) and not inv.analysable_files:
        inv.limitations.append("No backend framework or analysable source detected.")
    if inv.test_files:
        inv.limitations.append(f"{len(inv.test_files)} existing test files were inventoried but not used as application evidence.")
    if inv.generated_files:
        inv.limitations.append(f"{len(inv.generated_files)} generated report page(s) of this tool were skipped as application evidence.")
    inv.databases = sorted(set(inv.databases))
    inv.entry_points = sorted(set(inv.entry_points))
    inv.diagram_candidates = sorted(set(inv.diagram_candidates))
