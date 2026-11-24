"""Phase 6 regression tests: scores against the held-out reference inventories.

Thresholds are the recall and precision the held-out run reached after the fixes recorded in docs/VALIDATION.md.
Any change that lowers them fails here. The same applications were used to tune the fixes, so these are
regression guards, not a fresh accuracy measurement.
"""
import tempfile
from pathlib import Path

import pytest

from validate_heldout import evaluate
from reference_inventory import HELD_OUT

APPS = sorted(HELD_OUT)
RUNS: dict = {}


@pytest.fixture(scope="module")
def scored():
    with tempfile.TemporaryDirectory() as tmp:
        for name in APPS:
            RUNS[name] = evaluate(name, HELD_OUT[name], Path(tmp))
        yield RUNS


@pytest.mark.parametrize("name", APPS)
def test_module_and_endpoint_recall(scored, name):
    scores = scored[name]["scores"]
    assert scores["modules"]["recall"] == 1.0, scores["modules"]["missed"]
    if scores["endpoints"]["expected"]:
        assert scores["endpoints"]["recall"] == 1.0, scores["endpoints"]["missed"]
        assert scores["endpoints"]["precision"] == 1.0, scores["endpoints"]["extra"]


@pytest.mark.parametrize("name", APPS)
def test_authentication_recall_and_no_false_positives(scored, name):
    scores = scored[name]["scores"]
    if scores["auth_required"]["expected"]:
        assert scores["auth_required"]["recall"] == 1.0, scores["auth_required"]["missed"]
    if scores["auth_declared_none"]["expected"]:
        assert scores["auth_declared_none"]["recall"] == 1.0, scores["auth_declared_none"]["missed"]


@pytest.mark.parametrize("name", APPS)
def test_entity_and_rule_recall(scored, name):
    scores = scored[name]["scores"]
    if "entities" in scores:
        assert scores["entities"]["recall"] == 1.0, scores["entities"]["missed"]
    if "business_rules" in scores:
        assert scores["business_rules"]["recall"] == 1.0, scores["business_rules"]["missed"]


def test_field_recall_on_held_out_forms(scored):
    for name in ("nest_vue_mongo", "aspnet_sqlserver", "erp_flask_large"):
        scores = scored[name]["scores"]
        if "fields" in scores:
            assert scores["fields"]["recall"] == 1.0, (name, scores["fields"]["missed"])


def test_unanalysed_backend_is_reported_and_not_marked_complete(scored):
    app = scored["ruby_react_unsupported"]
    assert app["scores"]["limitation_reported"]["recall"] == 1.0
    assert app["module_status"]["user"] == "Partially Analysed"


def test_held_out_workbooks_validate(scored):
    for name in APPS:
        assert scored[name]["workbook_valid"] is True, name


def test_multi_module_erp_has_no_spurious_modules(scored):
    scores = scored["erp_flask_large"]["scores"]
    assert scores["modules"]["precision"] == 1.0, scores["modules"]["extra"]
