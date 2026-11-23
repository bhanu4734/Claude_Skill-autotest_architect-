"""Shared worksheet styling: headers, frozen panes, filters, wrapped text, column widths, conditional
formatting and internal hyperlinks."""
from __future__ import annotations

import re
from copy import copy
from typing import Any, Iterable, Sequence

from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.worksheet import Worksheet

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
TITLE_FONT = Font(bold=True, size=14, color="1F3864")
SUBTITLE_FONT = Font(bold=True, size=11, color="1F3864")
BODY_FONT = Font(size=10)
THIN = Side(style="thin", color="D1D5DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
MAX_WIDTH = 60
MIN_WIDTH = 12

STATUS_COLOURS = {
    "Covered": "C6EFCE", "Partially Covered": "FFEB9C", "Not Tested": "FFC7CE", "Blocked": "F4B6C2",
    "Requires Clarification": "E4D4F4", "Not Applicable": "E5E7EB", "Not Executed": "E5E7EB",
    "Completed": "C6EFCE", "Partially Analysed": "FFEB9C", "Pending": "E5E7EB",
    "Consistent relationship": "C6EFCE", "Missing component": "FFC7CE", "Unverified component": "FFEB9C",
    "Critical": "F8B4B4", "High": "FCD5B4", "Medium": "FFF2CC", "Low": "E2EFDA",
    "Confirmed": "C6EFCE", "Inferred": "FFEB9C", "Unverified": "FFEB9C",
}


def title_block(ws: Worksheet, title: str, subtitle: str = "") -> int:
    """Write a title (and optional subtitle) in rows 1-2 and return the next free row."""
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    if subtitle:
        ws["A2"] = subtitle
        ws["A2"].font = Font(italic=True, size=9, color="6B7280")
        return 4
    return 3


def write_table(ws: Worksheet, start_row: int, headers: Sequence[str], rows: Iterable[Sequence[Any]],
                freeze: bool = True, autofilter: bool = True) -> int:
    """Write a header row (at start_row) and data rows. Returns the NEXT FREE ROW after the table.
    The first data row is always start_row + 1. Freezes panes under the header only when freeze=True."""
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = BORDER
    data_start = start_row + 1
    row_count = data_start
    prototype = None
    for row_values in rows:
        for col, value in enumerate(row_values, start=1):
            cell = ws.cell(row=row_count, column=col, value=_clean(value))
            if prototype is None:
                cell.font = BODY_FONT
                cell.alignment = WRAP
                cell.border = BORDER
                prototype = cell
            else:  # openpyxl hashes a style on every assignment; copying the finished style is far cheaper
                cell._style = copy(prototype._style)
        row_count += 1
    if freeze and len(headers) > 0:
        ws.freeze_panes = ws.cell(row=data_start, column=1)
    if autofilter and len(headers) > 0 and row_count > data_start:
        ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(headers))}{row_count - 1}"
    return row_count


def table(ws: Worksheet, start_row: int, headers: Sequence[str], rows: Sequence[Sequence[Any]],
          freeze: bool = True, autofilter: bool = True) -> tuple[int, int]:
    """Like write_table, but returns (first data row, next free row)."""
    rows = list(rows)
    next_row = write_table(ws, start_row, headers, rows, freeze=freeze, autofilter=autofilter)
    return start_row + 1, next_row


def section(ws: Worksheet, row: int, text: str) -> int:
    ws.cell(row=row, column=1, value=text).font = SUBTITLE_FONT
    return row + 1


MAX_CELL = 32000  # Excel allows 32767 characters per cell; keep a margin for the truncation note
ILLEGAL_XML_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")  # control characters Excel refuses to store


def _clean(value: Any) -> Any:
    """Make any value safe to store in a cell: plain text, no control characters, within Excel's length limit."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return "\n".join(str(v) for v in value)
    if isinstance(value, dict):
        return "; ".join(f"{k}: {v}" for k, v in value.items())
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = ILLEGAL_XML_CHARS.sub("", value)
        if len(text) > MAX_CELL:
            text = text[:MAX_CELL - 60] + "\n... [truncated: value exceeds the Excel cell limit]"
        return text
    return value


def autosize(ws: Worksheet, min_width: int = MIN_WIDTH, max_width: int = MAX_WIDTH) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            longest = max((len(part) for part in str(cell.value).split("\n")), default=0)
            widths[cell.column] = max(widths.get(cell.column, 0), longest)
    for col, length in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(min_width, min(max_width, length + 2))


def status_formatting(ws: Worksheet, column: int, first_row: int, last_row: int) -> None:
    """Colour status cells by value (coverage, priority, confidence)."""
    if last_row < first_row:
        return
    letter = get_column_letter(column)
    rng = f"{letter}{first_row}:{letter}{last_row}"
    for label, colour in STATUS_COLOURS.items():
        ws.conditional_formatting.add(
            rng, CellIsRule(operator="equal", formula=[f'"{label}"'], fill=PatternFill("solid", fgColor=colour)))


def internal_link(cell, sheet: str, row: int = 1, column: str = "A", text: str | None = None) -> None:
    """Internal hyperlink to a cell in another worksheet. Uses the location form so Excel navigates in-book."""
    target = f"'{sheet}'!{column}{row}"
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=target, display=text or str(cell.value or ""))
    cell.font = Font(color="0563C1", underline="single", size=10)


