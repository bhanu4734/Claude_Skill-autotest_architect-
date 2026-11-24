"""Reads and writes per request path. A method name that says neither must stay unknown, not be guessed."""
import pytest

from autotest_architect.architecture.diagram_generator import _access_kind, _merged_access


def _flow(*methods):
    return {"steps": [{"layer": "Repository", "label": f"XRepository.{m}()"} for m in methods]}


@pytest.mark.parametrize("methods, kind", [
    (["findAll"], "R"),
    (["save"], "W"),
    (["findById", "save"], "R/W"),
    (["delete"], "W"),
    (["process"], "?"),
    (["findAll", "process"], "R?"),
    ([], "?"),
])
def test_one_path_is_classified_from_its_repository_methods(methods, kind):
    assert _access_kind(_flow(*methods)) == kind


def test_paths_that_disagree_are_read_and_write():
    assert _merged_access([_flow("findAll"), _flow("save")]) == "R/W"


def test_only_unknown_paths_stay_unknown():
    assert _merged_access([_flow("process")]) == "?"


def test_reads_with_one_unclear_method_are_marked_as_unclear():
    assert _merged_access([_flow("findAll", "process")]) == "R?"
