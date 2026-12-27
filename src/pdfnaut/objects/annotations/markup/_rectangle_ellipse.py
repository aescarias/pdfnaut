from collections.abc import Iterable
from datetime import datetime

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference
from pdfnaut.cos.objects.containers import PdfArray
from pdfnaut.objects.annotations.base import AnnotationFlags
from pdfnaut.objects.annotations.border_style import AnnotationBorderEffect, AnnotationBorderStyle
from pdfnaut.objects.annotations.markup import MarkupAnnotation
from pdfnaut.objects.page import Page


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
        *,
        # square/circle specific
        border_style: AnnotationBorderStyle | None = None,
        border_effect: AnnotationBorderEffect | None = None,
        interior_color: list[float] | None = None,
        rect_difference: list[float] | None = None,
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
            "Square",  # placeholder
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

        self.interior_color = interior_color
        self.border_style = border_style
        self.border_effect = border_effect
        self.rect_difference = rect_difference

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
