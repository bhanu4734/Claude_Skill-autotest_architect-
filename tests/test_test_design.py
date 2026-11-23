"""Phase 4 tests: test design techniques, generated test-case quality, traceability and coverage."""
from itertools import combinations, product

import pytest

from autotest_architect.config import Config
from autotest_architect.models.test_case import TEST_CASE_COLUMNS
from autotest_architect.orchestrator import Orchestrator
from autotest_architect.test_design.test_case_generator import ID_FAMILY_BY_CATEGORY, TEST_SHEET
from autotest_architect.test_design.test_design_methods import (
    boundary_cases, num, pairwise_rows, text_partitions,
)
from conftest import FIXTURES

FIXTURE_NAMES = ["crud_flask", "fullstack_express_react", "spring_angular", "erp_django"]


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    base = tmp_path_factory.mktemp("design")
    out = {}
    for name in FIXTURE_NAMES:
        out[name] = Orchestrator(Config(project_root=FIXTURES / name, output_dir=base / name,
                                        resume=False)).run()
    return out


# ----------------------------------------------------------------------------- technique unit tests
@pytest.mark.parametrize("n", [4, 5, 6, 7])
def test_pairwise_rows_cover_every_pair_of_values(n):
    rows = pairwise_rows(n)
    for i, j in combinations(range(n), 2):
        seen = {(row[i], row[j]) for row in rows}
        assert seen == set(product((0, 1), repeat=2)), f"pair ({i},{j}) not fully covered"
    assert len(rows) < 2 ** n, "covering array must be smaller than the exhaustive product"


def test_boundary_values_are_readable_and_on_both_sides():
    field = {"max_length": 5, "min_length": 2, "min_value": 0, "max_value": 1000000}
    cases = boundary_cases(field)
    values = {c.value for c in cases}
    assert "A" * 5 in values and "A" * 6 in values and "A" * 2 in values and "A" * 1 in values
    assert "1000000" in values and "1e+06" not in values
    assert {c.valid for c in cases} == {True, False}


def test_num_formats_integers_without_exponent():
    assert num(1000000) == "1000000"
    assert num(2.5) == "2.5"
    assert num(0) == "0"


def test_text_partitions_include_valid_and_invalid_for_email():
    cases = text_partitions({"html_type": "email"})
    assert any(c.valid for c in cases) and any(not c.valid for c in cases)




# ----------------------------------------------------------------------------- generated test quality
@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_every_test_case_has_all_mandatory_columns(runs, name):
    tests = runs[name].kb.test_cases
    assert tests, "fixtures must produce test cases"
    column_fields = ["test_case_id", "module", "submodule", "feature_id", "feature_name", "test_scenario",
                     "preconditions", "test_data", "detailed_steps", "expected_result", "test_category",
                     "priority", "severity", "source_reference", "related_api", "business_rule",
                     "automation_feasibility", "execution_status"]
    assert len(TEST_CASE_COLUMNS) == 18  # the 17 required fields plus Execution Status
    for t in tests:
        for col in ("test_case_id", "module", "test_scenario", "detailed_steps", "expected_result",
                    "test_category", "priority", "source_reference", "execution_status"):
            assert str(t[col]).strip(), (t["test_case_id"], col)
        assert t["execution_status"] == "Not Executed"
        assert t["priority"] in ("Critical", "High", "Medium", "Low")
    assert set(column_fields) <= set(tests[0].keys())


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_ids_are_unique_and_use_expected_prefixes(runs, name):
    tests = runs[name].kb.test_cases
    ids = [t["test_case_id"] for t in tests]
    assert len(ids) == len(set(ids))
    for t in tests:
        family = t["test_case_id"].rsplit("-", 1)[0]
        if t["test_category"] in ID_FAMILY_BY_CATEGORY:
            assert family == ID_FAMILY_BY_CATEGORY[t["test_category"]], t["test_case_id"]
        else:
            assert family.isupper() and 2 <= len(family) <= 3, t["test_case_id"]


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_categories_are_routed_to_the_right_worksheet(runs, name):
    for t in runs[name].kb.test_cases:
        assert t["sheet"] == TEST_SHEET, t["test_case_id"]


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_every_endpoint_has_api_test_and_every_entity_constraint_has_db_test(runs, name):
    kb = runs[name].kb
    api_links = {api for t in kb.test_cases for api in t["links"]["apis"]}
    for rec in kb.module_records.values():
        for api in rec["apis"]:
            assert api["api_id"] in api_links, f"no API test for {api['method']} {api['path']}"
    db_links = {e for t in kb.test_cases for e in t["links"]["entities"]}
    for rec in kb.module_records.values():
        for ent in rec["entities"]:
            if ent["primary_keys"] or ent["not_null_columns"] or ent["unique_columns"] or ent["foreign_keys"]:
                assert ent["entity_id"] in db_links, ent["name"]


def test_required_fields_get_mandatory_tests(runs):
    kb = runs["crud_flask"].kb
    required = [f for rec in kb.module_records.values() for f in rec["fields"] if f["required"] == "Yes"]
    assert required
    for f in required:
        assert any(f["field_id"] in t["links"]["fields"] and "blocks submission" in t["test_scenario"]
                   for t in kb.test_cases), f["name"]


def test_auth_gaps_produce_clarification_questions_not_invented_expectations(runs):
    kb = runs["erp_django"].kb
    unclear = [t for t in kb.test_cases if t["open_questions"]]
    assert unclear
    for t in unclear:
        assert t["expected_result"].lower().startswith("requires clarification")


def test_traceability_references_exist(runs):
    for name in FIXTURE_NAMES:
        kb = runs[name].kb
        feature_ids = {f["feature_id"] for rec in kb.module_records.values() for f in rec["features"]}
        api_ids = {a["api_id"] for rec in kb.module_records.values() for a in rec["apis"]}
        field_ids = {f["field_id"] for rec in kb.module_records.values() for f in rec["fields"]}
        rule_ids = {r["rule_id"] for rec in kb.module_records.values() for r in rec["rules"]}
        for t in kb.test_cases:
            assert set(t["links"]["features"]) <= feature_ids, t["test_case_id"]
            assert set(t["links"]["apis"]) <= api_ids, t["test_case_id"]
            assert set(t["links"]["fields"]) <= field_ids, t["test_case_id"]
            assert set(t["links"]["rules"]) <= rule_ids, t["test_case_id"]


def test_source_references_point_at_real_files(runs):
    for name in FIXTURE_NAMES:
        root = FIXTURES / name
        for t in runs[name].kb.test_cases:
            file = t["source_reference"].rsplit(":", 1)[0]
            assert (root / file).exists(), t["source_reference"]


def test_no_duplicate_scenarios_remain(runs):
    for name in FIXTURE_NAMES:
        quality = runs[name].kb.coverage["quality"]
        assert quality["duplicate_scenarios_remaining"] == 0
        assert quality["unique_ids"] is True
        assert quality["missing_mandatory_fields"] == []
        assert quality["broken_source_references"] == []


def test_coverage_states_design_not_execution(runs):
    coverage = runs["crud_flask"].kb.coverage
    assert coverage["design_vs_execution"]["executed"] == 0
    assert "No test has been executed" in coverage["design_vs_execution"]["note"]
    assert coverage["discovery_completeness"].startswith("Not claimed")


def test_pairwise_combination_tests_exist_for_multi_field_forms(runs):
    kb = runs["fullstack_express_react"].kb
    combos = [t for t in kb.test_cases if "combination" in t["test_scenario"]]
    assert combos, "a multi-field form should get pairwise combination tests"


def test_not_applicable_metric_is_none_when_nothing_applies(runs):
    metrics = runs["erp_django"].kb.coverage["metrics"]
    assert metrics["field_validation"]["total"] == 0
    assert metrics["field_validation"]["percent"] is None
