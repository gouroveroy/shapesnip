"""Object selection with OpenCV only. Needs no model and starts instantly."""

from __future__ import annotations

import cv2
import numpy as np

MAX_SIDE = 640  # GrabCut slows down sharply on larger crops


def select_box(rgb: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray | None:
    """Separate the object inside box (x, y, width, height) from its surroundings."""
    height, width = rgb.shape[:2]
    x, y, w, h = box
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(width, x + w), min(height, y + h)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None

    # GrabCut learns the background from a margin around the box.
    pad = max(12, round(max(x1 - x0, y1 - y0) * 0.15))
    left, top = max(0, x0 - pad), max(0, y0 - pad)
    right, bottom = min(width, x1 + pad), min(height, y1 + pad)
    crop = rgb[top:bottom, left:right]
    scale = min(1.0, MAX_SIDE / max(crop.shape[:2]))
    small = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else crop.copy()

    sh, sw = small.shape[:2]
    rx, ry = round((x0 - left) * scale), round((y0 - top) * scale)
    # Leave a border of known background even when the box touches the screen edge.
    rx, ry = max(1, rx), max(1, ry)
    rw = min(sw - 1, round((x1 - left) * scale)) - rx
    rh = min(sh - 1, round((y1 - top) * scale)) - ry
    if rw < 4 or rh < 4:
        return None

    labels = np.zeros((sh, sw), np.uint8)
    background, foreground = np.zeros((1, 65)), np.zeros((1, 65))
    try:
        cv2.grabCut(small, labels, (rx, ry, rw, rh), background, foreground, 5, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return None  # a completely flat crop has nothing to separate
    found = np.isin(labels, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    found = _tidy(found)
    if found is None:
        return None
    full = np.zeros((height, width), bool)
    resized = cv2.resize(found * 255, (right - left, bottom - top), interpolation=cv2.INTER_LINEAR)
    full[top:bottom, left:right] = resized > 127
    return full


def select_click(rgb: np.ndarray, point: tuple[int, int], tolerance: int = 14) -> np.ndarray | None:
    """Select the area of similar colour around a click, such as a button or an icon."""
    height, width = rgb.shape[:2]
    x, y = point
    if not (0 <= x < width and 0 <= y < height):
        return None
    flood = np.zeros((height + 2, width + 2), np.uint8)
    flags = 4 | (255 << 8) | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY
    step = (tolerance,) * 3
    cv2.floodFill(rgb.copy(), flood, (x, y), (0, 0, 0), step, step, flags)
    mask = flood[1:-1, 1:-1]
    # Fill holes so that the text on a button belongs to the button.
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    cv2.drawContours(filled, contours, -1, 1, cv2.FILLED)
    return filled.astype(bool) if int(filled.sum()) >= 64 else None


def _tidy(mask: np.ndarray) -> np.ndarray | None:
    """Drop specks and smooth the edge."""
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count < 2:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep = [i + 1 for i, area in enumerate(areas) if area >= max(20, areas.max() * 0.1)]
    if not keep:
        return None
    return cv2.medianBlur(np.isin(labels, keep).astype(np.uint8), 5)
