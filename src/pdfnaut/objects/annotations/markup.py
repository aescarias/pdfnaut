import enum
from collections.abc import Iterable
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING, Annotated, cast

from typing_extensions import Self

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference, is_null_like
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary
from pdfnaut.objects.page import Page

from .base import (
    Annotation,
    AnnotationBorderEffect,
    AnnotationBorderStyle,
    AnnotationKind,
    annotation_into,
)

if TYPE_CHECKING:
    from pdfnaut.objects.page import Page


class AnnotationReplyType(str, enum.Enum):
    """The reply type or relationship between an annotation and its annotation's
    :attr:`.MarkupAnnotation.in_reply_to` value."""

    REPLY = "R"
    """The annotation is considered a reply to another annotation."""

    GROUP = "Group"
    """The annotation shall be grouped with the annotation replied to."""

    def __str__(self) -> str:
        return self.value


class LineEndingStyle(str, enum.Enum):
    """The line ending style used for annotations.

    See ISO 32000-2:2020 § Table 179 - "Line ending styles" for details.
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
class MarkupAnnotation(Annotation):
    """A markup annotation is a type of annotation used primarily to mark
    PDF documents.

    See ISO 32000-2:2020 § 12.5.6.2 "Markup annotations" for details.
    """

    title: str | None = field("T", default=None)
    """The text label to display as the title of the annotation's popup window.
    This shall identify the user who added the annotation.
    """

    creation_date: datetime | None = None
    """The datetime the annotation was created."""

    subject: str | None = field("Subj", default=None)
    """A short description of the subject being addressed by the annotation."""

    def __init__(
        self,
        kind: AnnotationKind,
        rect: Iterable[float],
        contents: str | None = None,
        name: str | None = None,
        *,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> None:
        super().__init__(
            kind,
            rect,
            contents,
            name,
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )

    @property
    def in_reply_to(self) -> Annotation | None:
        """The annotation that this annotation is in reply to."""
        irt = self._raw.get("IRT")

        if not is_null_like(irt):
            irt = cast(PdfReference, self._raw.data["IRT"])
            return annotation_into(irt.get(), indirect_ref=irt)

    @property
    def reply_type(self) -> AnnotationReplyType | str | None:
        """The relationship or reply type between this annotation and the one
        in :attr:`.in_reply_to`."""

        rt_name = self._raw.get("RT")
        if is_null_like(rt_name):
            return

        reply_type = cast(PdfName, rt_name).value.decode()

        if reply_type == "R":
            return AnnotationReplyType.REPLY
        elif reply_type == "Group":
            return AnnotationReplyType.GROUP
        else:
            return reply_type


@dictmodel(init=False)
class TextAnnotation(MarkupAnnotation):
    """A text annotation represents a sticky note attached to a point in the PDF document.
    When closed, it shall appear as an icon (defined by :attr:`.TextAnnotation.icon`);
    when open, it shall display a popup window containing the text of the note.

    See ISO 32000-2:2020 § 12.5.6.4 "Text annotations" for details.
    """

    is_open: bool = field("Open", default=False)
    """Whether the annotation is initially displayed open."""

    icon: Annotated[str, "name"] = field("Name", default="Note")
    """The name of an icon that shall be used when displaying the annotation.
    
    The icon name may be any of the following standard names or any other
    supported value. 
    
    Standard names: Comment, Key, Note, Help, NewParagraph, Paragraph, and Insert.
    """

    @classmethod
    def from_dict(
        cls,
        mapping: PdfDictionary,
        *,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> Self:
        annot = cls(
            [0, 0, 0, 0],
            "",
            "",
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )
        annot._raw = mapping

        return annot

    def __init__(
        self,
        rect: Iterable[float],
        contents: str | None = None,
        name: str | None = None,
        is_open: bool = False,
        icon: str = "Note",
        *,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> None:
        super().__init__(
            "Text",
            rect,
            contents,
            name,
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )

        self.is_open = is_open
        self.icon = icon


@dictmodel(init=False)
class LineAnnotation(MarkupAnnotation):
    """A line annotation displays a simple straight line on the page.

    See ISO 32000-2:2020 § 12.5.6.7 "Line annotations" for details.
    """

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

    @classmethod
    def from_dict(
        cls,
        mapping: PdfDictionary,
        *,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> Self:
        annot = cls(
            rect=[0, 0, 0, 0],
            p1=(0, 0),
            p2=(0, 0),
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )
        annot._raw = mapping

        return annot

    def __init__(
        self,
        rect: Iterable[float],
        p1: tuple[float, float],
        p2: tuple[float, float],
        line_endings: tuple[LineEndingStyle, LineEndingStyle] | None = None,
        contents: str | None = None,
        name: str | None = None,
        *,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> None:
        super().__init__(
            "Line",
            rect,
            contents,
            name,
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )

        self.line_endings = line_endings
        self.path = [*p1, *p2]

    def _attach_to_page(self, page: Page) -> None:
        if self._pending_coord_system is not None:
            x1, y1, x2, y2 = cast(PdfArray[float], self._raw["L"])
            to_pdf_point = partial(
                page._transformer.to_pdf_point, source=self._pending_coord_system
            )
            self._raw["L"] = PdfArray([*to_pdf_point((x1, y1)), *to_pdf_point((x2, y2))])

        return super()._attach_to_page(page)


@dictmodel(init=False)
class _SquareCircleAnnotation(MarkupAnnotation):
    """An annotation representing either a rectangle or a ellipse on a page.

    See ISO 32000-2:2020 § 12.5.6.8 "Square and circle annotations" for details.
    """

    border_style: AnnotationBorderStyle | None = field("BS", default=None)
    """The border style of this annotation."""

    interior_color: list[float] | None = field("IC", default=None, encoder=PdfArray, decoder=list)
    """The interior color that will be used to fill this annotation.

    The number of elements determines the color space: 0 is no color or transparent,
    1 is grayscale, 3 is RGB, and 4 is CMYK. Each color component shall be in a 
    range of 0.0 to 1.0.
    """

    border_effect: AnnotationBorderEffect | None = field("BE", default=None)
    """The border effect applied to this annotation's border."""

    rect_difference: list[float] | None = field("RD", default=None, encoder=PdfArray, decoder=list)
    """4 non-negative numbers describing the differences between two rectangles: 
    the annotation rectangle and the actual boundaries of the underlying shape.
    Such differences may occur as a result of border effects.
    
    The 4 numbers shall correspond to the differences in default user space between
    the left, top, right, and bottom coordinates of the annotation rectangle and
    those of the shape, respectively.
    """

    def __init__(
        self,
        rect: Iterable[float],
        interior_color: list[float] | None = None,
        border_style: AnnotationBorderStyle | None = None,
        contents: str | None = None,
        name: str | None = None,
        *,
        indirect_ref: PdfReference | None = None,
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> None:
        # the "Square" type here is a placeholder
        super().__init__(
            "Square",
            rect,
            contents,
            name,
            indirect_ref=indirect_ref,
            bound_page=bound_page,
            coord_system=coord_system,
        )

        self.interior_color = interior_color
        self.border_style = border_style

        # honor the post init used by the two classes to replace the subtype
        if (post_init := getattr(self, "__post_init__", None)) is not None:
            post_init()


@dictmodel(init=False)
class RectangleAnnotation(_SquareCircleAnnotation):
    """A rectangle annotation displays a rectangle on the page.

    See ISO 32000-2:2020 § 12.5.6.8 "Square and circle annotations" for details.
    """

    def __post_init__(self) -> None:
        self._raw["Subtype"] = PdfName(b"Square")


@dictmodel(init=False)
class EllipseAnnotation(_SquareCircleAnnotation):
    """An ellipse annotation displays a ellipse on the page.

    See ISO 32000-2:2020 § 12.5.6.8 "Square and circle annotations" for details.
    """

    def __post_init__(self) -> None:
        self._raw["Subtype"] = PdfName(b"Circle")
