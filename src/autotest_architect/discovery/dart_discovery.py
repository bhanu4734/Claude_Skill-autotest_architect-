"""Flutter / Dart discovery: screens, and HTTP calls to the API.

What is recognised, from source only:
  * Screens: every class that extends StatelessWidget, StatefulWidget or a Consumer widget. Each screen is a
    route-level anchor for its module (the file decides the module).
  * API calls: ``http.get/post/put/patch/delete(Uri.parse(...))`` where the URL is a string literal or a string
    built from a ``baseUrl`` constant. ``$name`` placeholders become ``{name}``.
  * External services: the host of every resolved API base URL. The backend is usually in another repository, so
    its endpoints are reported as unverified, never as confirmed.

Not recognised (reported as limitations in the Discovery Log): form fields, navigation routes, and business rules.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

from autotest_architect.discovery.common import Evidence, chain_from_file, chain_from_path, line_at, read_text
from autotest_architect.discovery.repository_discovery import ProjectInventory

SCREEN = re.compile(r"class\s+(\w+)\s+extends\s+(?:Stateless|Stateful|Consumer(?:Stateful|Stateless)?)Widget\b")
BASE_URL = re.compile(r"\bbaseUrl\s*=\s*['\"]([^'\"]+)['\"]")
HTTP_CALL = re.compile(r"\bhttp\.(get|post|put|patch|delete)\s*\(")
URI_PARSE = re.compile(r"Uri\.parse\(\s*(['\"])([^'\"]*)\1\s*\)")
URI_VARIABLE = re.compile(r"Uri\.parse\(\s*([A-Za-z_]\w*)\s*\)")
SCREEN_NAME = re.compile(r"(Screen|Page)$")
CLASS_DECL = re.compile(r"\bclass\s+(\w+)")
PLACEHOLDER = re.compile(r"\$\{?(\w+)\}?")
FIELD_CALL = re.compile(r"\bTextFormField\s*\(|\bTextField\s*\(")
LABEL = re.compile(r"labelText\s*:\s*['\"]([^'\"]+)['\"]|hintText\s*:\s*['\"]([^'\"]+)['\"]")
MAX_LENGTH = re.compile(r"maxLength\s*:\s*(\d+)")
KEYBOARD = re.compile(r"TextInputType\.(\w+)")
VALIDATOR = re.compile(r"validator\s*:\s*\(?\w*\)?\s*(?:=>|\{)")
NAVIGATION = re.compile(r"Navigator\.(?:pushNamed|pushReplacementNamed)\(\s*context\s*,\s*['\"]([^'\"]+)['\"]|context\.(?:go|push)\(\s*['\"]([^'\"]+)['\"]")
VALIDATOR_MESSAGE = re.compile(r"return\s+['\"]([^'\"]{3,120})['\"]\s*;")
CALL_WINDOW = 400  # characters after a Uri.parse in which its http call must appear
CALL_LEAD = 60     # characters before a Uri.parse, for calls written as http.get(Uri.parse(...))


class _UriArgument:
    """A Uri.parse call: its URL text and the position where the call starts and ends."""

    def __init__(self, raw: str, start: int, end: int) -> None:
        self.raw, self.start, self.end = raw, start, end


def _uri_arguments(text: str) -> list[_UriArgument]:
    """Uri.parse with a string literal, or with a variable whose latest string assignment is known."""
    found: list[_UriArgument] = []
    for match in URI_PARSE.finditer(text):
        found.append(_UriArgument(match.group(2), match.start(), match.end()))
    for match in URI_VARIABLE.finditer(text):
        name = match.group(1)
        assigned = None
        for assignment in re.finditer(rf"\b{re.escape(name)}\s*=\s*['\"]([^'\"]*)['\"]", text[:match.start()]):
            assigned = assignment.group(1)
        if assigned is not None:
            found.append(_UriArgument(assigned, match.start(), match.end()))
    return sorted(found, key=lambda a: a.start)


def collect_base_urls(root: Path, inventory: ProjectInventory, max_bytes: int) -> dict[str, str]:
    """Base URL constants by file. A constant used from another file is resolved through the project-wide value."""
    bases: dict[str, str] = {}
    for source in inventory.files:
        if source.language != "Dart" or source.category != "source":
            continue
        text = read_text(root / source.rel, max_bytes)
        if text:
            match = BASE_URL.search(text)
            if match:
                bases[source.rel] = match.group(1).rstrip("/")
    return bases


def _call_arguments(text: str, open_pos: int, limit: int = 6000) -> str:
    """The arguments of the call whose '(' is at open_pos, up to its matching ')'. Brackets inside string literals
    ('(optional)', "a) b") are ignored. The text is cut at limit characters when the ')' is not found."""
    depth, quote, index = 0, "", open_pos
    end = min(len(text), open_pos + limit)
    while index < end:
        char = text[index]
        if quote:
            if char == "\\":
                index += 2
                continue
            if text.startswith(quote, index):
                index += len(quote)
                quote = ""
                continue
        elif text.startswith(("'''", '"""'), index):
            quote = text[index:index + 3]
            index += 3
            continue
        elif char in "'\"":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0:
                return text[open_pos + 1:index]
        index += 1
    return text[open_pos + 1:end]


def _scan_forms(rel: str, text: str, evidence: list[Evidence]) -> None:
    """Text fields: label or hint, maximum length, keyboard type and whether a validator is attached. Each field is
    read only up to the end of its own constructor call, so the next field's settings are never taken."""
    for match in FIELD_CALL.finditer(text):
        window = _call_arguments(text, match.end() - 1)
        label = LABEL.search(window)
        if not label:
            continue
        name = label.group(1) or label.group(2)
        keyboard = KEYBOARD.search(window)
        html_type = {"emailAddress": "email", "number": "number", "phone": "tel"}.get(
            keyboard.group(1) if keyboard else "", "text")
        max_length = MAX_LENGTH.search(window)
        has_validator = bool(VALIDATOR.search(window))
        owner = ""
        for decl in CLASS_DECL.finditer(text[:match.start()]):
            owner = decl.group(1)
        evidence.append(Evidence("field", rel, line_at(text, match.start()), chain_from_file(rel), {
            "form": owner or Path(rel).stem, "name": re.sub(r"\W+", "_", name).strip("_").lower(), "label": name,
            "source": "Frontend form", "html_type": html_type,
            "required": "Yes" if has_validator else "Not evidenced",
            "max_length": int(max_length.group(1)) if max_length else None,
            "min_length": None, "min_value": None, "max_value": None, "pattern": ""}))


def _scan_navigation(rel: str, text: str, evidence: list[Evidence]) -> None:
    for match in NAVIGATION.finditer(text):
        path = match.group(1) or match.group(2)
        evidence.append(Evidence("nav", rel, line_at(text, match.start()), chain_from_path(path), {
            "label": path.strip("/") or "home", "path": path}))


def _scan_validation_messages(rel: str, text: str, evidence: list[Evidence]) -> None:
    """Validator functions return the message to show. Each message states a rule the field must meet."""
    for validator in VALIDATOR.finditer(text):
        body = text[validator.end():validator.end() + 300]
        for message in VALIDATOR_MESSAGE.finditer(body):
            evidence.append(Evidence("rule", rel, line_at(text, validator.end()) , chain_from_file(rel), {
                "text": f"Validation message: '{message.group(1)}'", "kind": "Validation"}))
            break


def scan_dart(rel: str, text: str, bases: dict[str, str], evidence: list[Evidence]) -> None:
    _scan_forms(rel, text, evidence)
    _scan_navigation(rel, text, evidence)
    _scan_validation_messages(rel, text, evidence)
    stem = Path(rel).stem
    for match in SCREEN.finditer(text):
        if not SCREEN_NAME.search(match.group(1)):
            continue  # shared widgets (buttons, cards, headers) are not business screens
        evidence.append(Evidence("route", rel, line_at(text, match.start()), chain_from_file(rel), {
            "path": match.group(1), "component": stem, "framework": "Flutter", "kind": "screen"}))

    base = bases.get(rel) or next(iter(bases.values()), "")
    base_path = urlparse(base).path.rstrip("/") if base else ""
    for parse in _uri_arguments(text):
        raw = parse.raw
        if "$baseUrl" in raw:
            if not base:
                continue  # the base URL is not known, so the full path cannot be stated
            path = base_path + raw.replace("$baseUrl", "", 1)
        elif "://" in raw:
            path = urlparse(raw).path  # an absolute URL: the path is what the code calls
        else:
            continue
        call = HTTP_CALL.search(text, max(0, parse.start - CALL_LEAD), parse.end + CALL_WINDOW)  # the call may wrap the Uri.parse
        if not call:
            continue  # a URL that is built but never sent is not evidence of a call
        path = PLACEHOLDER.sub(lambda m: "{" + m.group(1) + "}", path.split("?")[0]) or "/"
        if not path.startswith("/"):
            path = "/" + path
        owner = ""
        for decl in CLASS_DECL.finditer(text[:parse.start]):
            owner = decl.group(1)
        evidence.append(Evidence("api_call", rel, line_at(text, parse.start), chain_from_path(path), {
            "method": call.group(1).upper(), "path": path, "client": "http", "receiver": "http",
            "owner": owner, "outside": True}))
    if base:
        host = urlparse(base).netloc
        if host and not any(e.kind == "external" and e.data.get("name") == host for e in evidence):
            evidence.append(Evidence("external", rel, 1, [], {
                "name": host, "category": "API host (outside this repository)", "unverified": True}))

