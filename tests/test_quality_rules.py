"""Quality rules for expected results: specific wording, and generic wording reported for review."""
from collections import defaultdict

import pytest

from conftest import FIXTURES
from autotest_architect.config import Config
from autotest_architect.coverage.coverage_validator import MAX_REPEATED_EXPECTED, MIN_EXPECTED_WORDS
from autotest_architect.orchestrator import Orchestrator

FIXTURE_NAMES = ["crud_flask", "fullstack_express_react", "spring_angular", "erp_django"]


@pytest.fixture(scope="module", params=FIXTURE_NAMES)
def run(request, tmp_path_factory):
    out = tmp_path_factory.mktemp(f"quality_{request.param}")
    return Orchestrator(Config(project_root=FIXTURES / request.param, output_dir=out, resume=False)).run()


def test_no_expected_result_is_reused_across_many_features(run):
    features = defaultdict(set)
    for t in run.kb.test_cases:
        features[t["expected_result"].strip().lower()].add(t["feature_id"] or t["module_id"])
    shared = {text: len(ids) for text, ids in features.items() if len(ids) > MAX_REPEATED_EXPECTED}
    assert not shared, f"boilerplate expected results: {list(shared)[:3]}"


def test_generic_results_are_reported_not_hidden(run):
    flagged = {item["test_case_id"] for item in run.kb.coverage["quality"]["generic_expected_results"]}
    for t in run.kb.test_cases:
        short = len(t["expected_result"].split()) < MIN_EXPECTED_WORDS
        if short:
            assert t["test_case_id"] in flagged, t["test_case_id"]


def test_api_expected_results_name_their_endpoint(run):
    for t in run.kb.test_cases:
        if t["test_category"] == "API" and "2xx" in t["expected_result"]:
            assert t["related_api"] and t["related_api"] in t["expected_result"], t["test_case_id"]


def test_auth_expected_results_name_their_endpoint(run):
    for t in run.kb.test_cases:
        if t["test_category"] == "Authentication" and "401" in t["expected_result"]:
            assert "/" in t["expected_result"], t["test_case_id"]
