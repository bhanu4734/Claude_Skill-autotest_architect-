"""Validates the saved workbook by reopening it, so the checks test the file that was actually written."""
from __future__ import annotations

import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from autotest_architect.knowledge_base import KnowledgeBase
from autotest_architect.models.test_case import TEST_CASE_COLUMNS
from autotest_architect.reporting.excel_generator import EXPLAIN, NO_TEST_MARKER, SHEET_NAMES, SUMMARY, TEST_SHEETS

MANDATORY_COLUMNS = ("Module", "Feature ID", "Test Scenario", "Detailed Steps", "Expected Result",
                     "Test Category", "Priority", "Source Reference", "Execution Status")
MAX_CELL = 32767


def _value(cell) -> Any:
    """Cell content as a user sees it. openpyxl fills an empty hyperlinked cell with its link target when
    reloading, so a link target is not treated as content."""
    value = cell.value
    if cell.hyperlink is not None and cell.hyperlink.location and value == cell.hyperlink.location:
        return None
    return value


def _header_row(ws, label: str) -> int | None:
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            if cell.value == label:
                return cell.row
    return None


def validate_workbook(path: Path, kb: KnowledgeBase, manifest: dict[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    checks: dict[str, bool] = {}

    if not path.exists() or path.stat().st_size == 0:
        return {"ok": False, "issues": [f"Workbook missing or empty: {path}"], "checks": {}}
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        checks["zip_integrity"] = bad is None
        if bad:
            issues.append(f"Corrupt archive member: {bad}")
        media = [n for n in archive.namelist() if n.startswith("xl/media/")]

    wb = load_workbook(path)
    checks["sheet_plan"] = wb.sheetnames == SHEET_NAMES
    if not checks["sheet_plan"]:
        issues.append(f"Worksheets differ from the plan. Found {wb.sheetnames}")

    # ---- test sheet: header, frozen header, mandatory values, unique IDs ----------------------
    all_ids: list[str] = []
    feature_of: dict[str, str] = {}
    for name in TEST_SHEETS:
        ws = wb[name]
        header = _header_row(ws, "Test Case ID")
        if header is None:
            issues.append(f"{name}: test header not found")
            continue
        headers = [ws.cell(row=header, column=c).value for c in range(1, len(TEST_CASE_COLUMNS) + 1)]
        if headers != list(TEST_CASE_COLUMNS):
            issues.append(f"{name}: header differs from the required columns")
        if ws.freeze_panes is None:
            issues.append(f"{name}: header row is not frozen")
        index = {h: i + 1 for i, h in enumerate(headers)}
        for row in range(header + 1, ws.max_row + 1):
            test_id = ws.cell(row=row, column=index["Test Case ID"]).value
            if test_id in (None, "", NO_TEST_MARKER):
                continue
            all_ids.append(str(test_id))
            feature_of[str(test_id)] = str(ws.cell(row=row, column=index["Feature ID"]).value or "")
            for column in MANDATORY_COLUMNS:
                if not str(_value(ws.cell(row=row, column=index[column])) or "").strip():
                    issues.append(f"{name} row {row}: {test_id} has empty '{column}'")
    id_counts = Counter(all_ids)  # one pass; counting inside a loop is quadratic on large projects
    dup_ids = sorted(i for i, n in id_counts.items() if n > 1)
    checks["unique_test_ids"] = not dup_ids
    if dup_ids:
        issues.append(f"Duplicate test case IDs: {', '.join(dup_ids[:20])}")
    checks["all_tests_written"] = len(all_ids) == len(kb.test_cases)
    if not checks["all_tests_written"]:
        issues.append(f"Test case count mismatch: workbook {len(all_ids)} vs designed {len(kb.test_cases)}")

    # ---- every test case points at a feature that exists in the inventory ---------------------
    known_features = {f["feature_id"] for rec in kb.module_records.values() for f in rec.get("features", [])}
    unknown = sorted({t["feature_id"] for t in kb.test_cases
                      if t["feature_id"] and t["feature_id"] not in known_features})
    checks["feature_references_valid"] = not unknown
    if unknown:
        issues.append(f"Test cases reference features that do not exist: {unknown[:10]}")

    # ---- navigation and internal hyperlinks ---------------------------------------------------
    summary = wb[SUMMARY]
    linked = {c.hyperlink.location.partition("!")[0].strip("'") for row in summary.iter_rows() for c in row
              if c.hyperlink and c.hyperlink.location}
    checks["summary_links_to_all_sheets"] = set(SHEET_NAMES[1:]) <= linked
    if not checks["summary_links_to_all_sheets"]:
        issues.append(f"Summary is missing links to: {sorted(set(SHEET_NAMES[1:]) - linked)}")
    broken_links = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if not (cell.hyperlink and cell.hyperlink.location):
                    continue
                sheet_part, _, ref = cell.hyperlink.location.partition("!")
                sheet_name = sheet_part.strip("'")
                if sheet_name not in wb.sheetnames:
                    broken_links.append(f"{ws.title}!{cell.coordinate} -> {sheet_name}")
                    continue
                target_row = int("".join(ch for ch in ref if ch.isdigit()) or 1)
                if target_row > wb[sheet_name].max_row:
                    broken_links.append(f"{ws.title}!{cell.coordinate} -> {sheet_name}!{ref}")
    checks["hyperlinks_resolve"] = not broken_links
    if broken_links:
        issues.append(f"Broken internal links: {broken_links[:10]}")

    # ---- architecture images ------------------------------------------------------------------
    expected_images = manifest.get("images", 0)
    checks["architecture_images_embedded"] = len(media) >= expected_images
    if not checks["architecture_images_embedded"]:
        issues.append(f"Expected at least {expected_images} embedded images; found {len(media)} media files")

    # ---- module explanations ------------------------------------------------------------------------
    explanations = wb[EXPLAIN]
    if kb.explanations_requested:
        header = _header_row(explanations, "Parent module")  # the detailed table; the summary table is checked separately
        rows = sum(1 for r in range(header + 1, explanations.max_row + 1)
                   if explanations.cell(row=r, column=1).value not in (None, "", NO_TEST_MARKER))
        checks["explanations_complete"] = rows == len(kb.explanations)
        if not checks["explanations_complete"]:
            issues.append(f"Explanation rows {rows} != expected {len(kb.explanations)}")
    else:
        checks["explanations_marked_not_requested"] = any(
            "not requested" in str(c.value).lower() for row in explanations.iter_rows() for c in row if c.value)
        if not checks["explanations_marked_not_requested"]:
            issues.append("Explanations were not requested but the sheet does not say so.")

    # ---- cell limits and placeholder text ----------------------------------------------------------
    oversize = []
    stray: Counter = Counter()
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    if len(cell.value) > MAX_CELL:
                        oversize.append(f"{ws.title}!{cell.coordinate}")
                    if cell.value.strip() in ("None", "nan", "NaN"):
                        stray[ws.title] += 1
    checks["cell_limits_respected"] = not oversize
    checks["no_placeholder_text"] = not stray
    if oversize:
        issues.append(f"Cells over Excel's limit: {oversize[:5]}")
    if stray:
        issues.append(f"Placeholder text (None/nan) found in: {dict(stray)}")

    sheet_count = len(wb.sheetnames)
    wb.close()
    return {"ok": not issues, "issues": issues, "checks": checks, "sheet_count": sheet_count,
            "media_files": len(media), "test_rows": len(all_ids)}
