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

from autotest_architect.discovery.common import Evidence, normalize_token, singular, split_words
from autotest_architect.models.module import Module

ACRONYMS = frozenset({"phc", "hr", "ehr", "api", "ui"})  # keys shown in capitals
ANCHOR_KINDS = frozenset({"route", "nav", "page", "endpoint", "entity", "service", "workflow"})
# Keys that name the same business area on the frontend and the backend. Only these listed groups merge;
# any other pair stays separate. The group merges into the key with the most evidence.
ALIAS_GROUPS = (
    ("auth", "authentication", "login", "signin", "register", "signup", "logout", "refresh"),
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
    if key == "app_shell":
        return "Application shell"
    if len(key) <= 2 or key in ACRONYMS:
        return key.upper()
    return " ".join(part.capitalize() for part in key.replace("-", " ").replace("_", " ").split())


PATH_KINDS = frozenset({"route", "nav", "endpoint", "api_call"})


def _module_name(key: str, items: list[Evidence]) -> str:
    """The key is the first word of a name, so /low-stock gives the key "low". When every path of the module uses
    the same longer name (low-stock in its route and its links), that name is shown: "Low stock". Paths that
    disagree (purchase-orders, purchase-requests) keep the short name, because it is what they share."""
    phrases = set()
    for item in items:
        if item.kind not in PATH_KINDS:
            continue
        for segment in str(item.data.get("path", "")).split("/"):
            if segment and normalize_token(segment) == key:
                phrases.add(tuple(split_words(segment)))
                break
    if len(phrases) == 1:
        words = list(next(iter(phrases)))
        if len(words) >= 2:
            return " ".join(words[:-1] + [singular(words[-1])]).capitalize()
    return display_name(key)


def _code(key: str, taken: set[str]) -> str:
    letters = "".join(ch for ch in key.upper() if ch.isalpha())
    base = (letters[:3] or "MOD").ljust(3, "X")
    code, suffix = base, 2
    while code in taken:
        code = f"{base[:2]}{suffix}"
        suffix += 1
    taken.add(code)
    return code


def _link_pages_to_endpoints(evidence: list[Evidence]) -> None:
    """A page that calls an endpoint belongs to the endpoint's module. The shared API path is the evidence, so no
    name list is needed for pages such as LoginPage -> /api/auth/login. Only pages whose calls agree on one module move."""
    from collections import Counter
    from autotest_architect.discovery.module_builder import endpoint_index, endpoint_lookup
    endpoint_module = endpoint_index((item.data["method"], item.data["path"], item.module_key)
                                     for item in evidence if item.kind == "endpoint" and item.module_key)
    targets_by_file: dict[str, Counter] = {}
    for item in evidence:
        if item.kind == "api_call":
            target = endpoint_lookup(endpoint_module, item.data["method"], item.data["path"])
            if target:
                targets_by_file.setdefault(item.file, Counter())[target] += 1
    for item in evidence:
        if item.kind not in ("page", "route", "field", "action") or item.file not in targets_by_file:
            continue
        targets = targets_by_file[item.file]
        if len(targets) != 1:
            continue  # calls that point at several modules do not decide the page's module
        target = next(iter(targets))
        if item.module_key != target:
            item.module_key = target
            item.chain = [target] + [token for token in item.chain if token != target]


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
    _link_pages_to_endpoints(evidence)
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
            module_id=f"MOD-{index:03d}", key=key, name=_module_name(key, items), code=_code(key, taken),
            layers=layers, submodules=[display_name(s) for s in subs], source_files=files,
        ))
    return modules, unassigned

