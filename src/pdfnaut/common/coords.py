from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Literal


class CoordSystem(str, Enum):
    """Supported coordinate systems for page geometry."""

    PDF = "pdf"
    """Standard PDF user space: origin at bottom-left, +x right, +y up."""

    IMAGE = "image"
    """Standard image space: origin at top-left, +x right, +y down."""

    def __str__(self) -> str:
        return self.value


CoordMode = CoordSystem | Literal["pdf", "image"]
RectTuple = tuple[float, float, float, float]
PointTuple = tuple[float, float]


@dataclass(frozen=True)
class CoordinateTransformer:
    """Transforms points and bounding boxes between PDF user space and image space.

    The PDF region is defined by the page box ``(x0, y0, x1, y1)`` before applying
    clockwise page ``rotation`` and uniform ``scale``.
    """

    x0: float
    """The left x-coordinate of the page box in PDF user space."""

    y0: float
    """The bottom y-coordinate of the page box in PDF user space."""

    x1: float
    """The right x-coordinate of the page box in PDF user space."""

    y1: float
    """The top y-coordinate of the page in PDF user space."""

    rotation: int = 0
    """Clockwise page rotation in degrees (must be a multiple of 90)."""

    scale: float = 1.0
    """Positive scale factor from PDF user-space units to image units."""

    def __post_init__(self) -> None:
        if self.scale <= 0:
            raise ValueError(f"scale must be positive, got {self.scale}")

        rot = self.rotation % 360
        if rot not in (0, 90, 180, 270):
            raise ValueError(f"Unsupported rotation: {self.rotation}")

        object.__setattr__(self, "rotation", rot)

    @property
    def width(self) -> float:
        """The unrotated width of the page box in PDF user-space units."""
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        """The unrotated height of the page box in PDF user-space units."""
        return self.y1 - self.y0

    @property
    def rotated_size(self) -> PointTuple:
        """The ``(width, height)`` of the page box after applying :attr:`rotation`."""
        if self.rotation in (90, 270):
            return (self.height, self.width)
        return (self.width, self.height)

    def _pdf_to_rotated(self, pt: PointTuple) -> PointTuple:
        px, py = pt[0] - self.x0, pt[1] - self.y0
        w, h = self.width, self.height
        if self.rotation == 0:
            return (px, py)
        if self.rotation == 90:
            return (py, w - px)
        if self.rotation == 180:
            return (w - px, h - py)
        return (h - py, px)

    def _rotated_to_pdf(self, rpt: PointTuple) -> PointTuple:
        rx, ry = rpt
        w, h = self.width, self.height
        if self.rotation == 0:
            px, py = rx, ry
        elif self.rotation == 90:
            px, py = w - ry, rx
        elif self.rotation == 180:
            px, py = w - rx, h - ry
        else:
            px, py = ry, h - rx
        return (self.x0 + px, self.y0 + py)

    def to_pdf_rect(self, rect: RectTuple, source: CoordMode) -> RectTuple:
        """Converts a bounding box ``(x0, y0, x1, y1)`` from ``source`` space to
        canonical PDF user space.

        Arguments:
            rect: The rectangle ``(x0, y0, x1, y1)`` in ``source`` coordinates.
            source: The coordinate system of ``rect`` (``"pdf"`` or ``"image"``).

        Returns:
            The normalized ``(xmin, ymin, xmax, ymax)`` rectangle in PDF user space.
        """
        mode = CoordSystem(source)
        a, b, c, d = (float(v) for v in rect)
        if mode is CoordSystem.PDF:
            return (min(a, c), min(b, d), max(a, c), max(b, d))

        corners = [(a, b), (c, b), (c, d), (a, d)]
        pdf_pts = [self.to_pdf_point(p, source) for p in corners]

        xs = [p[0] for p in pdf_pts]
        ys = [p[1] for p in pdf_pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def from_pdf_rect(self, rect: RectTuple, target: CoordMode) -> RectTuple:
        """Converts a bounding box ``(x0, y0, x1, y1)`` from canonical PDF user
        space to ``target`` space.

        Arguments:
            rect: The rectangle ``(x0, y0, x1, y1)`` in PDF user space.
            target: The desired output coordinate system (``"pdf"`` or ``"image"``).

        Returns:
            The normalized ``(xmin, ymin, xmax, ymax)`` rectangle in ``target`` space.
        """
        mode = CoordSystem(target)
        x0_p, y0_p, x1_p, y1_p = rect
        if mode is CoordSystem.PDF:
            return (min(x0_p, x1_p), min(y0_p, y1_p), max(x0_p, x1_p), max(y0_p, y1_p))

        corners = [(x0_p, y0_p), (x1_p, y0_p), (x1_p, y1_p), (x0_p, y1_p)]
        img_pts = [self.from_pdf_point(pt, target) for pt in corners]

        xs = [p[0] for p in img_pts]
        ys = [p[1] for p in img_pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def to_pdf_point(self, point: PointTuple, source: CoordMode) -> PointTuple:
        """Converts a point ``(x, y)`` from ``source`` space to PDF user space.

        Arguments:
            point: The ``(x, y)`` coordinates in ``source`` space.
            source: The coordinate system of ``point`` (``"pdf"`` or ``"image"``).
        """

        mode = CoordSystem(source)
        x, y = (float(c) for c in point)
        if mode is CoordSystem.PDF:
            return (x, y)

        _, rot_h = self.rotated_size
        return self._rotated_to_pdf((x / self.scale, rot_h - (y / self.scale)))

    def from_pdf_point(self, point: PointTuple, target: CoordMode) -> PointTuple:
        """Converts a point ``(x, y)`` from PDF user space to ``target`` space.

        Arguments:
            point: The ``(x, y)`` coordinates in PDF user space.
            target: The desired output coordinate system (``"pdf"`` or ``"image"``).
        """
        mode = CoordSystem(target)
        if mode is CoordSystem.PDF:
            return point

        _, rot_h = self.rotated_size
        rx, ry = self._pdf_to_rotated(point)
        return (rx * self.scale, (rot_h - ry) * self.scale)
