"""Architecture component and relationship records."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ArchComponent:
    component_id: str               # ARC-001
    name: str
    component_type: str             # Frontend app | Backend service | Database | External service | Infrastructure | Module
    layer: str                      # Frontend | Backend | Database | External | Infrastructure | Module
    confidence: str                 # Confirmed | Inferred
    evidence: list[str] = field(default_factory=list)


@dataclass
class ArchRelation:
    relation_id: str                # REL-001
    source: str                     # component name
    target: str                     # component name
    label: str
    confidence: str                 # Confirmed | Inferred
    evidence: list[str] = field(default_factory=list)
