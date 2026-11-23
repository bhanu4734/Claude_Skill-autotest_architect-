"""Module and submodule records."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Module:
    module_id: str          # MOD-001 (stable: modules are sorted by key before numbering)
    key: str                # normalised key, e.g. "employee"
    name: str               # display name, e.g. "Employee"
    code: str               # short prefix used in test IDs, e.g. "EMP"
    layers: list[str] = field(default_factory=list)          # Frontend | Backend | Database
    submodules: list[str] = field(default_factory=list)
    source_files: list[str] = field(default_factory=list)
    status: str = "Pending"
    limitations: list[str] = field(default_factory=list)
