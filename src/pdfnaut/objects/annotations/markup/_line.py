from collections.abc import Iterable
from datetime import datetime
from enum import Enum
from functools import partial
from typing import cast

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference, is_null_like
from pdfnaut.cos.objects.containers import PdfArray
from pdfnaut.objects.annotations.base import AnnotationFlags
from pdfnaut.objects.annotations.border_style import AnnotationBorderStyle
from pdfnaut.objects.annotations.markup import MarkupAnnotation
from pdfnaut.objects.page import Page


class LineEndingStyle(str, Enum):
    """The line ending style used for annotations.

    See ISO 32000-2:2020 § Table 179 "Line ending styles" for details.
    """

    SQUARE = "Square"
    CIRCLE = "Circle"
    DIAMOND = "Diamond"
    OPEN_ARROW = "OpenArrow"
    CLOSED_ARROW = "ClosedArrow"
    NONE = "None"
    BUTT = "Butt"
    REVERSED_OPEN_ARROW = "ROpenArrow"
    REVERSED_CLOSED_ARROW = "RClosedArrow"
    SLASH = "Slash"

    def __str__(self) -> str:
        return self.value


@dictmodel(init=False)
class LineAnnotation(MarkupAnnotation):
    """A line annotation displays a simple straight line on the page.

    See ISO 32000-2:2020 § 12.5.6.7 "Line annotations" for details.
    """

    border_style: AnnotationBorderStyle | None = field("BS", default=None)
    """The border style of the line annotation, controlling the width and dash
    pattern of the line."""

    line_ending_color: list[float] | None = field(
        "IC", default=None, encoder=PdfArray, decoder=list
    )
    """The interior color that will be used for the line endings.

    The number of elements determines the color space: 0 is no color or transparent,
    1 is grayscale, 3 is RGB, and 4 is CMYK.
    """

    def __init__(
        self,
        rect: Iterable[float],
        p1: tuple[float, float],
        p2: tuple[float, float],
        *,
        # line specific
        border_style: AnnotationBorderStyle | None = None,
        line_endings: tuple[LineEndingStyle, LineEndingStyle] | None = None,
        line_ending_color: list[float] | None = None,
        # markup specific
        title: str | None = None,
        creation_date: datetime | None = None,
        subject: str | None = None,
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
            "Line",
            rect,
            title=title,
            creation_date=creation_date,
            subject=subject,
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

        self.border_style = border_style
        self.line_endings = line_endings
        self.line_ending_color = line_ending_color
        self.path = [*p1, *p2]

    def _attach_to_page(self, page: Page) -> None:
        if self._pending_coord_system is not None:
            x1, y1, x2, y2 = cast(PdfArray[float], self._raw["L"])
            to_pdf_point = partial(
                page._transformer.to_pdf_point, source=self._pending_coord_system
            )
            self._raw["L"] = PdfArray([*to_pdf_point((x1, y1)), *to_pdf_point((x2, y2))])

        return super()._attach_to_page(page)

    @property
    def path(self) -> list[float]:
        """An array of four numbers (x1, y1, x2, y2) representing the start and end
        coordinates of the line in default user space units."""
        path = cast(PdfArray[float], self._raw["L"])
        if self._bound_page is None:
            return list(path)

        x1, y1, x2, y2 = path
        from_pdf_point = partial(
            self._bound_page._transformer.from_pdf_point, target=self._bound_page.coord_system
        )

        return [*from_pdf_point((x1, y1)), *from_pdf_point((x2, y2))]

    @path.setter
    def path(self, value: list[float]) -> None:
        if self._bound_page is None:
            pdf_path = value
        else:
            x1, y1, x2, y2 = value
            to_pdf_point = partial(
                self._bound_page._transformer.to_pdf_point, source=self._bound_page.coord_system
            )
            pdf_path = [*to_pdf_point((x1, y1)), *to_pdf_point((x2, y2))]

        self._raw["L"] = PdfArray(pdf_path)

    @property
    def line_endings(self) -> tuple[LineEndingStyle, LineEndingStyle]:
        """The line ending styles to use when drawing the line.

        The value consists of two line endings for the first and second pair
        of coordinates, respectively.
        """
        line_ends = self._raw.get("LE")
        if is_null_like(line_ends):
            return (LineEndingStyle.NONE, LineEndingStyle.NONE)

        line_ends = cast(PdfArray[PdfName], line_ends)

        first_end = LineEndingStyle(line_ends[0].value.decode())
        last_end = LineEndingStyle(line_ends[1].value.decode())
        return (first_end, last_end)

    @line_endings.setter
    def line_endings(self, value: tuple[LineEndingStyle, LineEndingStyle] | None) -> None:
        if value is None:
            self._raw.pop("LE", None)
            return

        first_le = PdfName(value[0].encode())
        last_le = PdfName(value[1].encode())

        self._raw["LE"] = PdfArray([first_le, last_le])
