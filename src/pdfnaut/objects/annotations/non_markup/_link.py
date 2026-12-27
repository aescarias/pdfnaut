from __future__ import annotations

from collections.abc import Iterable
from enum import Enum
from typing import TYPE_CHECKING, cast

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference, is_null_like
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary
from pdfnaut.objects.actions import Action, action_into
from pdfnaut.objects.annotations import Annotation, AnnotationBorderStyle
from pdfnaut.objects.annotations.base import AnnotationFlags
from pdfnaut.objects.destinations import Destination, DestType, NamedDestination

if TYPE_CHECKING:
    from pdfnaut.objects.page import Page


class LinkHighlightMode(str, Enum):
    """The highlighting mode for link annotations (see :class:`LinkAnnotation`)."""

    NONE = "N"
    """No highlight."""

    INVERT_CONTENTS = "I"
    """Invert the contents of the annotation rectangle (default)."""

    INVERT_OUTLINE = "O"
    """Invert the annotation's border or outline."""

    PUSH = "P"
    """Display the annotation as if it were being pushed below the surface of the page."""

    def __str__(self) -> str:
        return self.value


@dictmodel(init=False)
class LinkAnnotation(Annotation):
    """A link annotation represents either a hypertext link to a location within
    the document or an action to perform.

    See ISO 32000-2:2020 § 12.5.6.5 "Link annotations" for details.
    """

    @staticmethod
    def _get_highlight(highlight_name: PdfName) -> LinkHighlightMode | str:
        name = cast(PdfName, highlight_name).value.decode()

        if name in list(LinkHighlightMode):
            return LinkHighlightMode(name)

        return name

    @staticmethod
    def _set_highlight(style: LinkHighlightMode | str) -> PdfName:
        return PdfName(style.encode())

    highlight_mode: LinkHighlightMode | str = field(
        "H",
        default=LinkHighlightMode.INVERT_CONTENTS,
        encoder=_set_highlight,
        decoder=_get_highlight,
    )
    """The annotation's highlight mode."""

    def __init__(
        self,
        rect: Iterable[float],
        action_or_dest: Action | DestType,
        *,
        # link specific
        border_style: AnnotationBorderStyle | None = None,
        highlight_mode: LinkHighlightMode = LinkHighlightMode.INVERT_CONTENTS,
        quad_points: list[float] | None = None,
        # rest
        contents: str | None = None,
        name: str | None = None,
        last_modified: str | None = None,
        flags: AnnotationFlags = AnnotationFlags.NULL,
        color: list[float] | None = None,
        language: str | None = None,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> None:
        super().__init__(
            "Link",
            rect,
            contents=contents,
            name=name,
            last_modified=last_modified,
            flags=flags,
            color=color,
            language=language,
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )

        if isinstance(action_or_dest, Action):
            self.action = action_or_dest
        else:
            self.destination = action_or_dest

        self.border_style = border_style
        self.highlight_mode = highlight_mode
        self.quad_points = quad_points

    def _attach_to_page(self, page: Page) -> None:
        pending = self._pending_coord_system
        raw_points = self._raw.get("QuadPoints")
        if pending is not None and not is_null_like(raw_points):
            points = tuple(float(value) for value in cast(PdfArray[float], raw_points))
            self._validate_quad_points(points)
            converted: list[float] = []
            for index in range(0, len(points), 2):
                converted.extend(
                    page.transformer.to_pdf_point((points[index], points[index + 1]), pending)
                )
            self._raw["QuadPoints"] = PdfArray(converted)

        super()._attach_to_page(page)

    @property
    def quad_points(self) -> list[float] | None:
        """The link's activation quadrilaterals in the bound page's coordinate system.

        Each quadrilateral consists of eight values in ``x1, y1, ..., x4, y4`` order.
        The stored PDF values remain in default user space.
        """
        raw_points = self._raw.get("QuadPoints")
        if is_null_like(raw_points):
            return None

        points = tuple(float(value) for value in cast(PdfArray[float], raw_points))
        self._validate_quad_points(points)
        if self._bound_page is None:
            return list(points)

        converted: list[float] = []
        for index in range(0, len(points), 2):
            converted.extend(
                self._bound_page.transformer.from_pdf_point(
                    (points[index], points[index + 1]), self._bound_page.coord_system
                )
            )
        return converted

    @quad_points.setter
    def quad_points(self, value: Iterable[float] | None) -> None:
        if value is None:
            self._raw.pop("QuadPoints", None)
            return

        points = tuple(float(point) for point in value)
        self._validate_quad_points(points)
        if self._bound_page is not None:
            converted: list[float] = []
            for index in range(0, len(points), 2):
                converted.extend(
                    self._bound_page.transformer.to_pdf_point(
                        (points[index], points[index + 1]), self._bound_page.coord_system
                    )
                )
            points = tuple(converted)

        self._raw["QuadPoints"] = PdfArray(points)

    @staticmethod
    def _validate_quad_points(points: tuple[float, ...]) -> None:
        if len(points) == 0 or len(points) % 8 != 0:
            raise ValueError("quad_points must contain one or more groups of eight coordinates")

    @property
    def action(self) -> Action | None:
        """The action that shall be performed when the link annotation is triggered."""
        act = self._raw.get("A")
        if is_null_like(act):
            return

        act = cast(PdfDictionary, act)
        return action_into(act)

    @action.setter
    def action(self, action: Action | None) -> None:
        if action is None:
            self._raw.pop("A", None)
        else:
            self._raw["A"] = action._raw

    @property
    def destination(self) -> DestType | None:
        """The destination that shall be displayed when the link annotation is triggered."""
        dest = self._raw.get("Dest")
        if is_null_like(dest):
            return

        if isinstance(dest, PdfArray):
            return Destination(dest)

        return cast(NamedDestination, dest)

    @destination.setter
    def destination(self, dest: DestType | None = None) -> None:
        if dest is None:
            self._raw.pop("Dest", None)
        else:
            self._raw["Dest"] = dest

    @property
    def border_style(self) -> AnnotationBorderStyle | None:
        """The border style specifying the line width and dash pattern
        that shall be used when drawing the annotation outline."""
        border_style = self._raw.get("BS")
        if is_null_like(border_style):
            return

        border_style = cast(PdfDictionary, border_style)
        return AnnotationBorderStyle.from_dict(border_style)

    @border_style.setter
    def border_style(self, style: AnnotationBorderStyle | None) -> None:
        if style is None:
            self._raw.pop("BS", None)
        else:
            self._raw["BS"] = style._raw
