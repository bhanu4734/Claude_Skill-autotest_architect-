"""Test design techniques used by the generator.

* Equivalence partitioning: valid, too short, too long, missing, wrong type, malicious-looking text.
* Boundary-value analysis: values at and just beyond each evidenced limit.
* Pairwise combinations: a greedy 2-level covering array keeps multi-field combinations small.
* State-transition testing: valid and invalid transitions for discovered lifecycles.

All data is synthetic. Example domains and placeholder values only.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product

EMAIL_SAMPLE = "qa.user@example.com"
INJECTION_SAMPLE = "<script>alert('qa')</script>' OR '1'='1"
NUMBER_SAMPLE = 1


@dataclass(frozen=True)
class Case:
    label: str            # short description of the partition or boundary
    value: str            # synthetic value to enter (string form)
    valid: bool           # expected to be accepted (True) or rejected (False)


def num(value: float) -> str:
    """Readable number for test data: 1000000 not 1e+06, 2.5 not 2.50."""
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def text_partitions(field: dict) -> list[Case]:
    cases: list[Case] = []
    html_type = field.get("html_type", "text")
    if html_type == "email":
        cases.append(Case("valid email format", EMAIL_SAMPLE, True))
        cases.append(Case("email without @ symbol", "qa.user.example.com", False))
    elif html_type in ("number",):
        cases.append(Case("valid number", str(NUMBER_SAMPLE), True))
        cases.append(Case("non-numeric text", "abc", False))
    elif html_type in ("date",):
        cases.append(Case("valid date", "2026-01-15", True))
        cases.append(Case("malformed date", "15/45/2026", False))
    elif html_type in ("select", "radio", "checkbox"):
        cases.append(Case("selectable option", "first option", True))
    else:
        cases.append(Case("typical valid text", "QA sample", True))
    if field.get("pattern"):
        cases.append(Case("value violating the declared pattern", "!!invalid-format!!", False))
    return cases


def boundary_cases(field: dict) -> list[Case]:
    cases: list[Case] = []
    max_len = field.get("max_length")
    min_len = field.get("min_length")
    if isinstance(max_len, int) and max_len > 0:
        cases.append(Case(f"length exactly {max_len} (upper limit)", "A" * max_len, True))
        cases.append(Case(f"length {max_len + 1} (one above upper limit)", "A" * (max_len + 1), False))
    if isinstance(min_len, int) and min_len > 1:
        cases.append(Case(f"length exactly {min_len} (lower limit)", "A" * min_len, True))
        cases.append(Case(f"length {min_len - 1} (one below lower limit)", "A" * (min_len - 1), False))
    min_v = field.get("min_value")
    max_v = field.get("max_value")
    if min_v is not None:
        cases.append(Case(f"value equal to minimum {num(min_v)}", num(min_v), True))
        cases.append(Case("value one below minimum", num(min_v - 1), False))
    if max_v is not None:
        cases.append(Case(f"value equal to maximum {num(max_v)}", num(max_v), True))
        cases.append(Case("value one above maximum", num(max_v + 1), False))
    return cases


def injection_case() -> Case:
    return Case("text containing script and SQL metacharacters", INJECTION_SAMPLE, False)


def pairwise_rows(n: int) -> list[tuple[int, ...]]:
    """Greedy pairwise covering array over n binary factors (0 = invalid, 1 = valid).
    Returns every combination when n is small; otherwise a covering set that includes all pairs."""
    if n <= 0:
        return []
    if n <= 3:
        return list(product((0, 1), repeat=n))
    uncovered = {(i, a, j, b) for i, j in combinations(range(n), 2) for a in (0, 1) for b in (0, 1)}
    rows: list[tuple[int, ...]] = []
    while uncovered:
        best, best_gain = None, -1
        for candidate in product((0, 1), repeat=n):
            gain = sum(1 for i, j in combinations(range(n), 2)
                       if (i, candidate[i], j, candidate[j]) in uncovered)
            if gain > best_gain:
                best, best_gain = candidate, gain
        rows.append(best)
        for i, j in combinations(range(n), 2):
            uncovered.discard((i, best[i], j, best[j]))
    return rows

