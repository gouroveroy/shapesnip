"""Shape tools. Each turns mouse input into a QPainterPath."""

from __future__ import annotations

from .base import Tool
from .drag import EllipseTool, RectTool, StencilTool
from .lasso import LassoTool
from .polygon import PolygonTool
from .smart import SmartTool

#: Toolbar order. The position gives the number key that picks the tool.
TOOLS: dict[str, type[Tool]] = {
    "rect": RectTool,
    "ellipse": EllipseTool,
    "polygon": PolygonTool,
    "lasso": LassoTool,
    "stencil": StencilTool,
    "smart": SmartTool,
}

__all__ = ["TOOLS", "Tool", "RectTool", "EllipseTool", "PolygonTool", "LassoTool", "StencilTool", "SmartTool"]
