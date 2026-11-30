"""Coverage and quality validation.

Assigns a coverage status to every discovered item, computes metrics per dimension, separates design
coverage from execution results, lists gaps with a recommended action, and checks test-case quality:
unique IDs, duplicate scenarios, mandatory fields, and whether source references point at real files.

Statuses: Covered | Partially Covered | Not Tested | Blocked | Requires Clarification | Not Applicable.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.models.test_case import TEST_CASE_COLUMNS, TestCase

MANDATORY = ("test_case_id", "module", "feature_name", "test_scenario", "detailed_steps", "expected_result",
             "test_category", "priority", "source_reference")
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE", "ANY"}


def _pct(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def _metric(covered: int, total: int) -> dict:
    """Percent is None when nothing applies (shown as N/A rather than a misleading 0%)."""
    return {"covered": covered, "total": total, "percent": _pct(covered, total) if total else None}


def _link_index(tests: list[TestCase]):
    """Tests by the item they link to, built once. Looking up an item is then a dictionary read, not a scan of every test."""
    index: dict[tuple[str, str], list[TestCase]] = {}
    for test in tests:
        for key, ids in test.links.items():
            for item_id in ids:
                index.setdefault((key, item_id), []).append(test)

    def linked(key: str, item_id: str) -> list[TestCase]:
        return index.get((key, item_id), [])
    return linked


MIN_EXPECTED_WORDS = 5        # an expected result shorter than this says too little to check
MAX_REPEATED_EXPECTED = 3   # the same wording used for more than this many different features is boilerplate


def validate(kb: KnowledgeBase, tests: list[TestCase], project_root: Path, duplicates_prevented: int) -> list[dict]:
    gaps: list[dict] = []
    statuses: dict[str, Counter] = {}
    _linked = _link_index(tests)

    def record(item_type: str, item_id: str, name: str, module: str, status: str, reason: str, action: str) -> None:
        statuses.setdefault(item_type, Counter())[status] += 1
        if status not in ("Covered", "Not Applicable"):
            gaps.append({"type": item_type, "id": item_id, "name": name, "module": module,
                         "status": status, "reason": reason, "action": action})

    module_name = {m.module_id: m.name for m in kb.modules}

    for mid, rec in kb.module_records.items():
        mname = module_name.get(rec.get("module_id", ""), mid)
        for f in rec.get("features", []):
            linked = _linked("features", f["feature_id"])
            if not linked:
                status, reason, action = "Not Tested", "No test case maps to this feature.", "Design tests for this feature."
            elif any(t.open_questions for t in linked):
                status, reason, action = "Requires Clarification", "Expected behaviour has open questions.", \
                    "Answer the open questions listed on the related test cases."
            elif len(linked) == 1:
                status, reason, action = "Partially Covered", "Only one test case maps to this feature.", \
                    "Add positive and negative scenarios."
            else:
                status, reason, action = "Covered", "", ""
            f["coverage_status"] = status
            record("Feature", f["feature_id"], f["name"], mname, status, reason, action)

        for fld in rec.get("fields", []):
            linked = _linked("fields", fld["field_id"])
            validation = [t for t in linked if t.test_category in ("Negative", "Boundary", "Injection")]
            if not linked:
                status, reason, action = "Not Tested", "No test case maps to this field.", "Design validation tests."
            elif fld.get("html_type") in ("hidden",):
                status, reason, action = "Not Applicable", "Hidden field.", ""
            elif validation and (fld.get("source") != "Frontend form" or
                                 any(t.test_category == "Field validation" for t in linked)):
                # backend DTO/schema fields are covered by their validation cases; form fields also need a valid-value case
                status, reason, action = "Covered", "", ""
            elif len(linked) == 1 or not validation:
                status, reason, action = "Partially Covered", "Only positive or a single validation scenario designed.", \
                    "Add negative and boundary scenarios."
            else:
                status, reason, action = "Covered", "", ""
            fld["coverage_status"] = status
            record("Field", fld["field_id"], f"{fld['form_name']} / {fld['name']}", mname, status, reason, action)

        for api in rec.get("apis", []):
            linked = _linked("apis", api["api_id"])
            categories = {t.test_category for t in linked}
            if not linked:
                status, reason, action = "Not Tested", "No API test maps to this endpoint.", "Design API tests."
            elif api["auth_required"] == "Not evidenced" and api["method"] in MUTATING_METHODS:
                status, reason, action = "Requires Clarification", \
                    "No authentication evidence; expected unauthenticated behaviour is unknown.", \
                    "Confirm the expected response and update the authentication design."
            elif "API" in categories and ("API negative" in categories or "Authentication" in categories):
                status, reason, action = "Covered", "", ""
            elif api.get("denied") and "Authorization" in categories and "Authentication" in categories:
                status, reason, action = "Covered", "", ""  # denyAll(): only refusals can be tested
            else:
                status, reason, action = "Partially Covered", "Only the positive API scenario is designed.", \
                    "Add invalid-payload and authentication scenarios."
            api["coverage_status"] = status
            record("API endpoint", api["api_id"], f"{api['method']} {api['path']}", mname, status, reason, action)

        for rule in rec.get("rules", []):
            linked = _linked("rules", rule["rule_id"])
            status = "Covered" if linked else "Not Tested"
            rule["coverage_status"] = status
            record("Business rule", rule["rule_id"], rule["text"], mname, status,
                   "" if linked else "No test case maps to this rule.", "" if linked else "Design a rule test.")

        for wf in rec.get("workflows", []):
            linked = _linked("workflows", wf["workflow_id"])
            if not wf.get("states"):
                status, reason, action = "Requires Clarification", "States are not evidenced in source.", \
                    "Confirm the lifecycle states and their permitted transitions."
            elif linked:
                status, reason, action = "Covered", "", ""
            else:
                status, reason, action = "Not Tested", "No lifecycle test maps to this workflow.", "Design E2E lifecycle tests."
            wf["coverage_status"] = status
            record("Workflow", wf["workflow_id"], wf["name"], mname, status, reason, action)

        for ent in rec.get("entities", []):
            linked = _linked("entities", ent["entity_id"])
            has_constraints = bool(ent.get("primary_keys") or ent.get("not_null_columns") or
                                   ent.get("unique_columns") or ent.get("foreign_keys"))
            if not has_constraints:
                status, reason, action = "Not Applicable", "No constraints evidenced; no constraint tests possible.", ""
            elif linked:
                status, reason, action = "Covered", "", ""
            else:
                status, reason, action = "Not Tested", "No database test maps to this entity.", "Design constraint tests."
            ent["coverage_status"] = status
            record("Database entity", ent["entity_id"], ent["name"], mname, status, reason, action)

    for ext in {e.data.get("name", "") for e in kb.evidence if e.kind == "external"}:
        linked = [t for t in tests if ext in t.links.get("integrations", [])]
        status = "Covered" if linked else "Not Tested"
        record("External integration", ext, ext, "", status, "" if linked else "No integration test.",
               "" if linked else "Design an integration test.")

    # ---- quality checks -----------------------------------------------------------------------
    id_counts = Counter(t.test_case_id for t in tests)  # one pass; ids.count() in a loop is quadratic
    duplicate_ids = sorted(i for i, n in id_counts.items() if n > 1)
    signatures = Counter((t.module_id, t.feature_id, t.test_category, t.test_scenario.lower(), t.related_api,
                          t.source_reference) for t in tests)
    duplicate_scenarios = sum(count - 1 for count in signatures.values() if count > 1)
    missing = []
    for t in tests:
        absent = [name for name in MANDATORY if not str(getattr(t, name, "")).strip()]
        if absent:
            missing.append({"test_case_id": t.test_case_id, "missing": absent})
    broken_sources = []
    checked = 0
    for t in tests:
        if not t.source_reference or ":" not in t.source_reference:
            continue
        checked += 1
        file = t.source_reference.rsplit(":", 1)[0]
        if not (project_root / file).exists():
            broken_sources.append({"test_case_id": t.test_case_id, "source": t.source_reference})
    features_by_expected: dict[str, set] = {}
    for t in tests:
        features_by_expected.setdefault(t.expected_result.strip().lower(), set()).add(t.feature_id or t.module_id)
    generic = [{"test_case_id": t.test_case_id, "expected": t.expected_result}
               for t in tests
               if len(t.expected_result.split()) < MIN_EXPECTED_WORDS
               or len(features_by_expected[t.expected_result.strip().lower()]) > MAX_REPEATED_EXPECTED]
    quality = {
        "test_cases": len(tests),
        "generic_expected_results": generic,
        "unique_ids": not duplicate_ids,
        "duplicate_ids": duplicate_ids,
        "duplicate_scenarios_remaining": duplicate_scenarios,
        "duplicate_candidates_prevented": duplicates_prevented,
        "missing_mandatory_fields": missing,
        "source_references_checked": checked,
        "broken_source_references": broken_sources,
        "columns": list(TEST_CASE_COLUMNS),
    }

    def applicable(item_type: str) -> int:
        counter = statuses.get(item_type, Counter())
        return sum(v for k, v in counter.items() if k != "Not Applicable")

    def covered(item_type: str, *ok: str) -> int:
        counter = statuses.get(item_type, Counter())
        return sum(counter[k] for k in ok)

    metrics = {
        "module_discovery": _metric(sum(1 for m in kb.modules if m.status in ("Completed", "Partially Analysed")), len(kb.modules)),
        "module_completed": _metric(sum(1 for m in kb.modules if m.status == "Completed"), len(kb.modules)),
        "feature_mapping": _metric(covered("Feature", "Covered", "Partially Covered"), applicable("Feature")),
        "field_validation": _metric(covered("Field", "Covered"), applicable("Field")),
        "api_coverage": _metric(covered("API endpoint", "Covered"), applicable("API endpoint")),
        "business_rule_coverage": _metric(covered("Business rule", "Covered"), applicable("Business rule")),
        "workflow_coverage": _metric(covered("Workflow", "Covered"), applicable("Workflow")),
        "database_coverage": _metric(covered("Database entity", "Covered"), applicable("Database entity")),
    }
    kb.coverage = {
        "metrics": metrics,
        "statuses": {k: dict(v) for k, v in statuses.items()},
        "gaps": gaps,
        "quality": quality,
        "design_vs_execution": {
            "designed": len(tests),
            "executed": sum(1 for t in tests if t.execution_status not in ("Not Executed", "")),
            "not_executed": sum(1 for t in tests if t.execution_status == "Not Executed"),
            "note": "Coverage above describes test DESIGN only. No test has been executed by AutoTest Architect.",
        },
        "discovery_completeness": ("Not claimed. Coverage measures what was discovered. Limitations and open "
                                   "questions in the Discovery Log list areas that may be incomplete."),
    }
    return gaps
