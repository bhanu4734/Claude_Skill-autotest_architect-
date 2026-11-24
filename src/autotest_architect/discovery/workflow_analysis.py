"""Workflow analysis: state enumerations, status check constraints and lifecycle transitions.

A workflow is reported only when there is evidence of states (an enum or a CHECK constraint with
state-like values) or explicit transition endpoints. Transition targets are matched to states by
name only when the match is unambiguous; otherwise the target is reported as "not evidenced".
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from autotest_architect.discovery.common import Evidence, chain_from_file, line_at, read_text
from autotest_architect.discovery.repository_discovery import ProjectInventory
from autotest_architect.logger import get_logger

log = get_logger("workflow")

STATE_NAME_RE = re.compile(r"(status|state|stage|phase|lifecycle|workflow|approval|step)", re.I)
KNOWN_STATES = {
    "PENDING", "APPROVED", "REJECTED", "DRAFT", "SUBMITTED", "ACTIVE", "INACTIVE", "COMPLETED", "CANCELLED",
    "CANCELED", "CLOSED", "OPEN", "IN_PROGRESS", "PAID", "SHIPPED", "DELIVERED", "ON_HOLD", "ARCHIVED",
    "PUBLISHED", "EXPIRED", "FAILED", "NEW", "RESOLVED", "PROCESSING", "CONFIRMED", "REFUNDED", "SUSPENDED",
}
TRANSITION_VERBS = (
    "approve", "reject", "submit", "cancel", "complete", "close", "activate", "deactivate", "publish",
    "unpublish", "archive", "reopen", "confirm", "ship", "deliver", "pay", "refund", "resolve", "start",
    "finish", "void", "suspend", "reactivate",
)


def _state_match(verb: str, states: list[str]) -> str:
    """Pick the state whose name matches the verb stem (approve -> APPROVED). Ambiguous -> ''."""
    stems = {verb, verb + "d", verb + "ed", verb + "ted", verb.rstrip("e") + "ed", verb + "led"}
    if verb == "cancel":
        stems |= {"cancelled", "canceled"}
    matches = [s for s in states if s.lower().replace("_", "") in {x.replace("_", "") for x in stems}
               or s.lower().startswith(verb)]
    return matches[0] if len(matches) == 1 else ""


def _enum_candidates(rel: str, text: str) -> list[tuple[str, list[str], int]]:
    found: list[tuple[str, list[str], int]] = []
    if rel.endswith(".py"):
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError:
            return found
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and any(
                    (isinstance(b, ast.Name) and b.id in ("Enum", "StrEnum", "IntEnum")) or
                    (isinstance(b, ast.Attribute) and b.attr in ("Enum", "StrEnum", "IntEnum")) for b in node.bases):
                members = []
                for stmt in node.body:
                    if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                        members.append(stmt.targets[0].id)
                found.append((node.name, members, node.lineno))
        return found
    # Java: enum Status implements Labeled { PENDING("Pending"), PAID("Paid"); ... }
    # Kotlin: enum class Status(val label: String) { PENDING("p"), PAID("x") }   TypeScript/C#: enum Status { A = 1 }
    for match in re.finditer(r"\benum\s+(?:class\s+)?(\w+)\s*(?:\([^)]*\))?\s*(?::[^{]*|implements[^{]*)?\{", text):
        body_start = match.end()
        depth, end = 1, body_start
        while end < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            end += 1
        body = text[body_start:end - 1]
        body = re.sub(r"\([^()]*\)|\{[^{}]*\}", "", body).split(";")[0]  # drop constructor arguments and bodies
        members = []
        for part in body.split(","):
            head = re.match(r"\s*(?:@\w+\s*)*([A-Za-z_]\w*)", part)
            if head:
                members.append(head.group(1))
        found.append((match.group(1), members, line_at(text, match.start())))
    for match in re.finditer(r"(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:Object\.freeze\()?\{([^}]*)\}", text):
        pairs = re.findall(r"(\w+)\s*:\s*['\"]", match.group(2))
        if len(pairs) >= 2:
            found.append((match.group(1), pairs, line_at(text, match.start())))
    for match in re.finditer(r"(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*\[([^\]]*)\]", text):
        items = re.findall(r"['\"]([A-Za-z_][\w ]*)['\"]", match.group(2))
        if len(items) >= 2 and sum(1 for i in items if i.upper().replace(" ", "_") in KNOWN_STATES) >= 2:
            found.append((match.group(1), items, line_at(text, match.start())))
    return found


MAX_STATES = 12  # a state machine has a handful of states; a longer list is data (table columns, options)


def _is_state_like(name: str, members: list[str]) -> bool:
    """A list is a set of states when its name says so (OrderStatus) or when most of its items are known states.
    A list of table column definitions (code, name, Active, Inactive, flex, center) has few known states and is rejected."""
    if not 2 <= len(members) <= MAX_STATES:
        return False
    constants = all(re.fullmatch(r"[A-Z][A-Z0-9_]+", m) for m in members)  # PRESENT, ABSENT, PAID (enum constants)
    known = sum(1 for m in members if m.upper().replace(" ", "_") in KNOWN_STATES)
    if STATE_NAME_RE.search(name) and constants:
        return True
    return known >= 2 and known / len(members) >= 0.6


def scan_workflows(root: Path, inventory: ProjectInventory, max_bytes: int,
                   db_evidence: list[Evidence], endpoint_evidence: list[Evidence],
                   limitations: list[str]) -> list[Evidence]:
    evidence: list[Evidence] = []
    seen_state_sets: set[tuple] = set()
    for source in inventory.files:
        if source.category != "source" or source.language not in ("Python", "Java", "Kotlin", "C#", "TypeScript", "JavaScript"):
            continue
        text = read_text(root / source.rel, max_bytes)
        if text is None:
            continue
        try:
            candidates = _enum_candidates(source.rel, text)
        except Exception as exc:  # an unusual declaration must not stop the workflow analysis
            log.exception("Workflow analysis failed for %s", source.rel)
            limitations.append(f"Could not analyse states in {source.rel} ({type(exc).__name__}: {exc}).")
            continue
        for name, members, line in candidates:
            signature = tuple(sorted(members))
            if signature in seen_state_sets:
                continue  # the same states in another file (an enum and a map of it) are one workflow
            if _is_state_like(name, members):
                seen_state_sets.add(signature)
                evidence.append(Evidence("workflow", source.rel, line, chain_from_file(source.rel), {
                    "name": name, "states": members, "source": "enum"}, "Inferred"))

    for ev in db_evidence:
        if ev.kind != "entity":
            continue
        for column in ev.data.get("columns", []):
            values = column.get("check_values") or []
            signature = tuple(sorted(values))
            if values and STATE_NAME_RE.search(column["name"]) and signature not in seen_state_sets:
                seen_state_sets.add(signature)
                evidence.append(Evidence("workflow", ev.file, ev.line, ev.chain, {
                    "name": f"{ev.data['name']}.{column['name']}", "states": values, "source": "CHECK constraint"},
                    "Confirmed"))

    seen_transitions: set[tuple[str, str]] = set()
    states_by_chain = {}
    for ev in evidence:
        if ev.kind == "workflow" and ev.chain:
            states_by_chain.setdefault(ev.chain[0], []).extend(ev.data["states"])
    for ev in endpoint_evidence:
        if ev.kind != "endpoint" or ev.data.get("method") not in ("POST", "PUT", "PATCH", "ANY"):
            continue
        last = ev.data["path"].rstrip("/").split("/")[-1].lower()
        if last not in TRANSITION_VERBS:
            continue
        verb = last
        states = states_by_chain.get(ev.chain[0], []) if ev.chain else []
        target = _state_match(verb, states)
        key = (ev.data["path"], verb)
        if key in seen_transitions:
            continue
        seen_transitions.add(key)
        evidence.append(Evidence("transition", ev.file, ev.line, ev.chain, {
            "verb": verb, "path": ev.data["path"], "target_state": target or "not evidenced",
            "method": ev.data["method"]}, "Confirmed" if target else "Inferred"))
    log.info("Workflow analysis: %d workflow items", sum(1 for e in evidence if e.kind == "workflow"))
    return evidence
