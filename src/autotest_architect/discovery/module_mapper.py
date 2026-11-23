"""Module mapping: turns evidence resource chains into a stable module catalogue.

Rules:
* Module key = first resource token of the evidence chain; submodule = second token.
* A key becomes a module only with an *anchor* (route, navigation, endpoint, entity, service or workflow).
  Components with only fields or buttons (for example a generic Button.tsx) are not modules.
* Modules are sorted by key and numbered MOD-001... so IDs are stable for a given repository.
* Module codes are 3 letters (EMP, INV, AUT), made unique by a digit suffix when they collide.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from autotest_architect.discovery.common import Evidence
from autotest_architect.models.module import Module

ACRONYMS = frozenset({"phc", "hr", "ehr", "api", "ui"})  # keys shown in capitals
ANCHOR_KINDS = frozenset({"route", "nav", "page", "endpoint", "entity", "service", "workflow"})
# Keys that name the same business area on the frontend and the backend. Only these listed groups merge;
# any other pair stays separate. The group merges into the key with the most evidence.
ALIAS_GROUPS = (
    ("auth", "authentication", "login", "signin"),
    ("billing", "bill"),
)
LAYER_BY_KIND = {
    "route": "Frontend", "nav": "Frontend", "page": "Frontend", "field": "Frontend", "action": "Frontend", "api_call": "Frontend",
    "endpoint": "Backend", "service": "Backend", "rule": "Backend", "auth": "Backend", "external": "Backend",
    "entity": "Database", "workflow": "Backend", "transition": "Backend",
}


def assign_modules(evidence: list[Evidence]) -> list[Evidence]:
    for item in evidence:
        if item.chain:
            item.module_key = item.chain[0]
            item.submodule_key = item.chain[1] if len(item.chain) > 1 and item.chain[1] != item.chain[0] else ""
    return evidence


def display_name(key: str) -> str:
    """Display name: 'employee' -> 'Employee'; short acronym keys such as 'hr' stay uppercase."""
    if len(key) <= 2 or key in ACRONYMS:
        return key.upper()
    return " ".join(part.capitalize() for part in key.replace("-", " ").replace("_", " ").split())


def _code(key: str, taken: set[str]) -> str:
    letters = "".join(ch for ch in key.upper() if ch.isalpha())
    base = (letters[:3] or "MOD").ljust(3, "X")
    code, suffix = base, 2
    while code in taken:
        code = f"{base[:2]}{suffix}"
        suffix += 1
    taken.add(code)
    return code


def _merge_aliases(evidence: list[Evidence]) -> None:
    """Rewrite module keys so that each alias group uses one key: the one with the most evidence."""
    counts: Counter = Counter(e.module_key for e in evidence if e.module_key)
    for group in ALIAS_GROUPS:
        present = [key for key in group if counts[key]]
        if len(present) < 2:
            continue
        canonical = present[0]  # the group lists its preferred name first
        for item in evidence:
            if item.module_key in present:
                item.module_key = canonical


def build_module_catalog(evidence: list[Evidence]) -> tuple[list[Module], list[Evidence]]:
    """Return (modules sorted by key with IDs, unassigned evidence that matched no anchored module)."""
    _merge_aliases(evidence)
    # a call from this repository to a service outside it anchors its module, so the request is tested in context
    anchored = {e.module_key for e in evidence if e.module_key and (
        e.kind in ANCHOR_KINDS or (e.kind == "api_call" and e.data.get("outside")))}
    grouped: dict[str, list[Evidence]] = defaultdict(list)
    unassigned: list[Evidence] = []
    for item in evidence:
        if item.module_key and item.module_key in anchored:
            grouped[item.module_key].append(item)
        else:
            unassigned.append(item)

    modules: list[Module] = []
    taken: set[str] = set()
    for index, key in enumerate(sorted(grouped), start=1):
        items = grouped[key]
        layers = sorted({LAYER_BY_KIND[i.kind] for i in items if i.kind in LAYER_BY_KIND})
        subs = sorted({i.submodule_key for i in items if i.submodule_key})
        files = sorted({i.file for i in items})
        modules.append(Module(
            module_id=f"MOD-{index:03d}", key=key, name=display_name(key), code=_code(key, taken),
            layers=layers, submodules=[display_name(s) for s in subs], source_files=files,
        ))
    return modules, unassigned

