"""Test case record. Field names follow the 17 required test-case columns in the specification."""
from __future__ import annotations

from dataclasses import dataclass, field

EXECUTION_STATUS_DEFAULT = "Not Executed"

TEST_CASE_COLUMNS = (
    "Test Case ID", "Module", "Submodule", "Feature ID", "Feature Name", "Test Scenario",
    "Preconditions", "Test Data", "Detailed Steps", "Expected Result", "Test Category",
    "Priority", "Severity", "Source Reference", "Related API", "Business Rule",
    "Automation Feasibility", "Execution Status",
)


@dataclass
class TestCase:
    test_case_id: str
    module: str
    submodule: str
    feature_id: str
    feature_name: str
    test_scenario: str
    preconditions: str
    test_data: str
    detailed_steps: str
    expected_result: str
    test_category: str
    priority: str
    severity: str
    source_reference: str
    related_api: str = ""
    business_rule: str = ""
    automation_feasibility: str = "Medium"
    execution_status: str = EXECUTION_STATUS_DEFAULT
    module_id: str = ""
    sheet: str = ""                 # target worksheet name, set by the test generator
    open_questions: list[str] = field(default_factory=list)
    # traceability links used by coverage: {"features": [...], "fields": [...], "apis": [...],
    # "rules": [...], "workflows": [...], "entities": [...], "integrations": [...]}
    links: dict = field(default_factory=dict)
