"""Shared worksheet styling: title banners, section headings, banded tables with a frozen header and filters,
column widths, conditional formatting, data bars and internal hyperlinks.

One visual language for every sheet: a dark title banner, a blue section heading with a rule under it, a dark
header row, light banding on alternate rows, and soft status colours that always sit next to the status text.
"""
from __future__ import annotations

import re
from copy import copy
from typing import Any, Iterable, Sequence

from openpyxl.formatting.rule import CellIsRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.worksheet import Worksheet

FONT_NAME = "Calibri"
INK, INK2, MUTED, ACCENT = "111827", "4B5563", "6B7280", "2A78D6"
BANNER_FILL = PatternFill("solid", fgColor="0F172A")
HEADER_FILL = PatternFill("solid", fgColor="1F2937")
BAND_FILL = PatternFill("solid", fgColor="F5F7FA")
HEADER_FONT = Font(name=FONT_NAME, bold=True, color="FFFFFF", size=10)
TITLE_FONT = Font(name=FONT_NAME, bold=True, size=16, color="FFFFFF")
SUBTITLE_FONT = Font(name=FONT_NAME, size=10, color="CBD5E1", italic=True)
SECTION_FONT = Font(name=FONT_NAME, bold=True, size=12, color=ACCENT)
BODY_FONT = Font(name=FONT_NAME, size=10, color=INK)
THIN = Side(style="thin", color="E5E7EB")
RULE = Side(style="medium", color=ACCENT)
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
MAX_WIDTH = 60
MIN_WIDTH = 10
BANNER_COLUMNS = 8

STATUS_COLOURS = {
    "Covered": "DCFCE7", "Partially Covered": "FEF3C7", "Not Tested": "FEE2E2", "Blocked": "FECACA",
    "Requires Clarification": "EDE9FE", "Not Applicable": "F1F5F9", "Not Executed": "F1F5F9",
    "Completed": "DCFCE7", "Partially Analysed": "FEF3C7", "Pending": "F1F5F9",
    "Consistent relationship": "DCFCE7", "Missing component": "FEE2E2", "Unverified component": "FEF3C7",
    "Critical": "FECACA", "High": "FED7AA", "Medium": "FEF3C7", "Low": "DCFCE7",
    "Confirmed": "DCFCE7", "Inferred": "FEF3C7", "Unverified": "FEF3C7", "Pass": "DCFCE7", "Fail": "FEE2E2",
    "Review": "FEF3C7",
}
# preferred widths by header text; anything else is sized from its content
COLUMN_WIDTHS = {
    "Test Case ID": 12, "Module": 18, "Submodule": 18, "Feature ID": 15, "Feature Name": 34, "Test Scenario": 46,
    "Preconditions": 32, "Test Data": 28, "Detailed Steps": 56, "Expected Result": 50, "Test Category": 15,
    "Priority": 10, "Severity": 10, "Source Reference": 34, "Related API": 28, "Business Rule": 30,
    "Automation Feasibility": 13, "Execution Status": 14, "Summary": 70, "Steps (page to table)": 60,
    "Why": 40, "What to do": 40, "Item": 46, "Limitations": 50, "Question": 100, "Limitation": 110,
}


def title_block(ws: Worksheet, title: str, subtitle: str = "") -> int:
    """A dark banner with the title (row 1) and the subtitle (row 2). Returns the next free row."""
    for row in (1, 2):
        for col in range(1, BANNER_COLUMNS + 1):
            ws.cell(row=row, column=col).fill = BANNER_FILL
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    if subtitle:
        ws["A2"] = subtitle
        ws["A2"].font = SUBTITLE_FONT
        ws["A2"].alignment = Alignment(vertical="top")
    ws.row_dimensions[2].height = 20
    ws.sheet_view.showGridLines = False
    return 4


def write_table(ws: Worksheet, start_row: int, headers: Sequence[str], rows: Iterable[Sequence[Any]],
                freeze: bool = True, autofilter: bool = True) -> int:
    """Write a header row (at start_row) and banded data rows. Returns the NEXT FREE ROW after the table.
    The first data row is always start_row + 1. Freezes panes under the header only when freeze=True."""
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = BORDER
    ws.row_dimensions[start_row].height = 22
    data_start = start_row + 1
    row_count = data_start
    plain = banded = None
    for index, row_values in enumerate(rows):
        for col, value in enumerate(row_values, start=1):
            cell = ws.cell(row=row_count, column=col, value=_clean(value))
            prototype = banded if index % 2 else plain
            if prototype is None:
                cell.font = BODY_FONT
                cell.alignment = WRAP
                cell.border = BORDER
                if index % 2:
                    cell.fill = BAND_FILL
                    banded = cell
                else:
                    plain = cell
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
    """A section heading with a blue rule under it."""
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = SECTION_FONT
    for col in range(1, BANNER_COLUMNS + 1):
        ws.cell(row=row, column=col).border = Border(bottom=RULE)
    ws.row_dimensions[row].height = 20
    return row + 1


def note(ws: Worksheet, row: int, text: str, column: int = 1) -> int:
    cell = ws.cell(row=row, column=column, value=text)
    cell.font = Font(name=FONT_NAME, size=9.5, color=MUTED, italic=True)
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
    """Column widths from the header names this tool uses, else from the content (sampled, so large sheets stay fast)."""
    widths: dict[int, int] = {}
    preferred: dict[int, int] = {}
    for index, row in enumerate(ws.iter_rows()):
        if index > 1500:
            break
        for cell in row:
            if cell.value is None or cell.row <= 2:  # the banner title does not size a column
                continue
            text = str(cell.value)
            if text in COLUMN_WIDTHS and cell.font is not None and cell.font.bold:
                preferred[cell.column] = max(preferred.get(cell.column, 0), COLUMN_WIDTHS[text])
            longest = max((len(part) for part in text.split("\n")), default=0)
            widths[cell.column] = max(widths.get(cell.column, 0), longest)
    for col, length in widths.items():
        width = preferred.get(col) or max(min_width, min(max_width, length + 2))
        ws.column_dimensions[get_column_letter(col)].width = width


def status_formatting(ws: Worksheet, column: int, first_row: int, last_row: int) -> None:
    """Colour status cells by value (coverage, priority, confidence). The text stays, so colour is never alone."""
    if last_row < first_row:
        return
    letter = get_column_letter(column)
    rng = f"{letter}{first_row}:{letter}{last_row}"
    for label, colour in STATUS_COLOURS.items():
        ws.conditional_formatting.add(
            rng, CellIsRule(operator="equal", formula=[f'"{label}"'], fill=PatternFill("solid", fgColor=colour)))


def data_bars(ws: Worksheet, column: int, first_row: int, last_row: int, maximum: float = 100) -> None:
    """An in-cell bar for a number column (shares in percent); the number stays visible."""
    if last_row < first_row:
        return
    letter = get_column_letter(column)
    ws.conditional_formatting.add(f"{letter}{first_row}:{letter}{last_row}", DataBarRule(
        start_type="num", start_value=0, end_type="num", end_value=maximum, color=ACCENT, showValue=True))


def page_setup(ws: Worksheet) -> None:
    """Landscape, fitted to the page width, with the header rows repeated on every printed page."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4


def internal_link(cell, sheet: str, row: int = 1, column: str = "A", text: str | None = None) -> None:
    """Internal hyperlink to a cell in another worksheet. Uses the location form so Excel navigates in-book."""
    target = f"'{sheet}'!{column}{row}"
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=target, display=text or str(cell.value or ""))
    cell.font = Font(name=FONT_NAME, color="0563C1", underline="single", size=10)
