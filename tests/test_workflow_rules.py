"""Which lists count as workflow states. Table columns, style maps and option lists must not become state machines."""
import pytest

from autotest_architect.discovery.workflow_analysis import _is_state_like


@pytest.mark.parametrize("name, members", [
    ("AttendanceStatus", ["PRESENT", "ABSENT", "LATE", "EXCUSED"]),
    ("PaymentStatus", ["PENDING", "PAID", "OVERDUE", "PARTIAL", "WAIVED"]),
    ("order_state", ["draft", "submitted", "approved"]),
])
def test_real_states_are_accepted(name, members):
    assert _is_state_like(name, members)


@pytest.mark.parametrize("name, members", [
    ("STATUS_CONFIG", ["label", "color", "bg"]),                    # style properties, not states
    ("columns", ["courseCode", "Code", "small", "monospace", "courseName", "Course Name", "Active", "Inactive"]),
    ("statusColor", ["label", "color"]),
    ("options", ["Low", "High"]),                                    # two generic words, no state name
    ("StatusList", ["x"] * 20),                                      # too long to be a state machine
])
def test_table_columns_style_maps_and_options_are_rejected(name, members):
    assert not _is_state_like(name, members)
