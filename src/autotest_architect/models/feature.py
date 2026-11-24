"""Feature, form field, workflow and business-rule records."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Feature:
    feature_id: str                 # FEA-001
    module_id: str
    module_key: str
    submodule: str
    name: str
    kind: str                       # Screen | API Operation | Workflow Transition | Screen and API
    description: str
    source_refs: list[str] = field(default_factory=list)
    operations: list[str] = field(default_factory=list)   # CRUD operations present
    api_ids: list[str] = field(default_factory=list)
    entity_names: list[str] = field(default_factory=list)
    confidence: str = "Confirmed"
    coverage_status: str = "Not Tested"
    component: str = ""             # UI component rendered by the route, when evidenced
    props: list[str] = field(default_factory=list)   # props the component receives; each one gets a test
    guard: str = ""                 # route guard that wraps the screen (PrivateRoute, RequireAuth, PublicRoute)


@dataclass
class FormField:
    field_id: str                   # FLD-001
    module_id: str
    module_key: str
    submodule: str
    form_name: str
    name: str
    label: str
    source: str                     # Frontend form | Backend DTO | Backend schema
    html_type: str = "text"
    required: str = "Not evidenced"  # Yes | No | Not evidenced
    max_length: int | None = None
    min_length: int | None = None
    min_value: float | None = None
    max_value: float | None = None
    pattern: str = ""
    source_ref: str = ""
    confidence: str = "Confirmed"
    coverage_status: str = "Not Tested"


@dataclass
class Workflow:
    workflow_id: str                # WF-001
    module_id: str
    module_key: str
    name: str
    states: list[str] = field(default_factory=list)
    transitions: list[str] = field(default_factory=list)   # "approve -> APPROVED"
    source_refs: list[str] = field(default_factory=list)
    confidence: str = "Inferred"


@dataclass
class BusinessRule:
    rule_id: str                    # BR-001
    module_id: str
    module_key: str
    submodule: str
    text: str
    kind: str                       # Validation | Exception | Service logic
    source_ref: str
    confidence: str = "Confirmed"
    coverage_status: str = "Not Tested"
