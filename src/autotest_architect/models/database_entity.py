"""Database entity records."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DatabaseEntity:
    entity_id: str                  # DBE-001
    module_id: str
    module_key: str
    submodule: str
    name: str
    table: str
    technology: str
    columns: list[dict] = field(default_factory=list)
    primary_keys: list[str] = field(default_factory=list)
    foreign_keys: list[dict] = field(default_factory=list)   # {column, ref_table, ref_column}
    unique_columns: list[str] = field(default_factory=list)
    not_null_columns: list[str] = field(default_factory=list)
    source_ref: str = ""
    confidence: str = "Confirmed"
    coverage_status: str = "Not Tested"
