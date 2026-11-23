"""Embeds PNG and JPEG images into worksheets as real Excel pictures, scaled to a target width."""
from __future__ import annotations

from pathlib import Path

from openpyxl.drawing.image import Image as XLImage
from openpyxl.worksheet.worksheet import Worksheet

from autotest_architect.logger import get_logger

log = get_logger("embedder")
EMBEDDABLE = {".png", ".jpg", ".jpeg"}
ROW_PIXELS = 20  # default Excel row height in pixels


def embed_image(ws: Worksheet, path: Path, anchor_row: int, title: str, max_width_px: int = 900,
                column: str = "A") -> int:
    """Place the image with its top-left at ``column``+``anchor_row``. Returns the next free row.
    Raises ValueError when the file is not an embeddable raster image (never silently skipped)."""
    if path.suffix.lower() not in EMBEDDABLE:
        raise ValueError(f"{path.name} is not an embeddable image type ({path.suffix}); PNG or JPEG is required.")
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {path}")
    ws.cell(row=anchor_row, column=1, value=title)
    image = XLImage(str(path))
    if image.width and image.width > max_width_px:
        ratio = max_width_px / image.width
        image.width = int(image.width * ratio)
        image.height = int(image.height * ratio)
    ws.add_image(image, f"{column}{anchor_row + 1}")
    rows_used = int(image.height / ROW_PIXELS) + 3
    return anchor_row + rows_used
