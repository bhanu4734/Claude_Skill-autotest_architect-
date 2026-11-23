"""Persistent progress manifest for sequential, resumable module processing.

The manifest records, per module, its status, the SHA-256 of every file that contributed evidence,
and counts. A module is reused from the previous inventory only when its status is ``Completed``
and none of its files changed, so completed records are not regenerated unnecessarily.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from autotest_architect.logger import get_logger

log = get_logger("progress")

MANIFEST_NAME = "progress_manifest.json"
STATUSES = (
    "Pending",
    "In Progress",
    "Completed",
    "Partially Analysed",
    "Blocked",
    "Requires Clarification",
)
REUSABLE_STATUSES = frozenset({"Completed"})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ProgressManager:
    def __init__(self, output_dir: Path) -> None:
        self.path = Path(output_dir) / MANIFEST_NAME
        self.data: dict[str, Any] = {
            "tool": "autotest-architect",
            "created": _now(),
            "updated": _now(),
            "phase": "not-started",
            "last_checkpoint": None,
            "stages_completed": [],
            "modules": {},
        }

    # ------------------------------------------------------------------ persistence
    def load(self) -> bool:
        """Load an existing manifest. A corrupt manifest is moved aside and a fresh one is used."""
        if not self.path.exists():
            return False
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict) or "modules" not in loaded:
                raise ValueError("unexpected manifest structure")
        except (OSError, ValueError) as exc:  # json.JSONDecodeError is a ValueError
            backup = self.path.with_suffix(".corrupt.json")
            log.warning("Progress manifest unreadable (%s); moved to %s", exc, backup.name)
            os.replace(self.path, backup)
            return False
        self.data = loaded
        return True

    def save(self) -> None:
        self.data["updated"] = _now()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic on the same volume

    # ------------------------------------------------------------------ module state
    def module_entry(self, key: str) -> dict[str, Any] | None:
        return self.data["modules"].get(key)

    def set_module(self, key: str, status: str, file_hashes: dict[str, str],
                   counts: dict[str, int], open_questions: list[str]) -> None:
        if status not in STATUSES:
            raise ValueError(f"Unknown processing status: {status}")
        self.data["modules"][key] = {
            "status": status,
            "file_hashes": dict(sorted(file_hashes.items())),
            "counts": counts,
            "open_questions": open_questions,
            "processed_at": _now(),
        }

    def is_reusable(self, key: str, current_hashes: dict[str, str]) -> bool:
        entry = self.module_entry(key)
        if not entry or entry.get("status") not in REUSABLE_STATUSES:
            return False
        return entry.get("file_hashes") == dict(sorted(current_hashes.items()))

    def drop_modules_not_in(self, keys: set[str]) -> None:
        """Forget modules that no longer exist in the repository."""
        for key in list(self.data["modules"]):
            if key not in keys:
                del self.data["modules"][key]

    # ------------------------------------------------------------------ checkpoints
    def checkpoint(self, stage: str, detail: dict[str, Any] | None = None) -> None:
        if stage not in self.data["stages_completed"]:
            self.data["stages_completed"].append(stage)
        self.data["last_checkpoint"] = {"stage": stage, "at": _now(), "detail": detail or {}}
        self.data["phase"] = stage
        self.save()
        log.info("Checkpoint: %s", stage)

