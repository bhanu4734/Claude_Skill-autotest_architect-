"""API endpoint records."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ApiEndpoint:
    api_id: str                     # API-001
    module_id: str
    module_key: str
    submodule: str
    method: str                     # GET | POST | PUT | PATCH | DELETE | ANY
    path: str
    handler: str
    framework: str
    auth_required: str              # Yes | No | Not evidenced
    roles: list[str] = field(default_factory=list)
    source_ref: str = ""
    auth_source: str = ""           # file:line of the rule that decides access, when it is not on the handler
    status_code: int | None = None  # success status declared in the code (201, 204 ...), when it says so
    denied: bool = False            # denyAll(): nobody may call it
    consumers: list[str] = field(default_factory=list)   # frontend files calling this path
    crud_op: str = ""               # Create | Read | Update | Delete | ""
    confidence: str = "Confirmed"
    coverage_status: str = "Not Tested"
