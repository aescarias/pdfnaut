from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Literal, cast

from typing_extensions import Self

from pdfnaut.common.coords import CoordSystem
from pdfnaut.cos.objects import PdfArray, PdfHexString, PdfName, PdfNull, PdfObject, PdfReference

if TYPE_CHECKING:
    from pdfnaut.objects import Page

DestinationKind = Literal["XYZ", "Fit", "FitH", "FitV", "FitR", "FitB", "FitBH", "FitBV"]


def nullify(*objs: PdfObject | None) -> list[PdfObject]:
    return [obj if obj is not None else PdfNull() for obj in objs]


def _xyz_coordinates(
    page: Page, left: int | float | None, top: int | float | None
) -> tuple[int | float | None, int | float | None]:
    if page.coord_system is CoordSystem.PDF or (left is None and top is None):
        return left, top

    transformer = page.transformer
    if left is not None and top is not None:
        return transformer.to_pdf_point((left, top), CoordSystem.IMAGE)

    swaps_axes = transformer.rotation in (90, 270)
    if left is not None:
        pdf_x, pdf_y = transformer.to_pdf_point((left, 0), CoordSystem.IMAGE)
        # At 90/270 deg rotation, image x maps to PDF y (top); keep the other axis None.
        return (None, pdf_y) if swaps_axes else (pdf_x, None)

    assert top is not None
    pdf_x, pdf_y = transformer.to_pdf_point((0, top), CoordSystem.IMAGE)
    # At 90/270 deg rotation, image y maps to PDF x (left); keep the other axis None.
    return (pdf_x, None) if swaps_axes else (None, pdf_y)


def _fit_axis_coordinate(
    page: Page,
    axis: Literal["horizontal", "vertical"],
    coordinate: int | float | None,
) -> int | float | None:
    if page.coord_system is CoordSystem.PDF or coordinate is None:
        return coordinate

    transformer = page.transformer
    if transformer.rotation in (90, 270):
        raise ValueError(
            f"cannot convert image-space {axis} coordinate at {transformer.rotation} "
            "degree rotation because coordinate axes do not align with the "
            "destination's PDF axis."
        )

    # At 0/180 deg rotation, /FitH and /FitBH use PDF y, while /FitV and /FitBV use PDF x.
    if axis == "horizontal":
        _, pdf_y = transformer.to_pdf_point((0, coordinate), CoordSystem.IMAGE)
        return pdf_y

    pdf_x, _ = transformer.to_pdf_point((coordinate, 0), CoordSystem.IMAGE)
    return pdf_x


class Destination(PdfArray):
    """A explicit destination points to a page within a PDF document with a specified
    location and zoom factor.

    See ISO 32000-2:2020 § 12.3.2 "Destinations" for details.
    """

    @classmethod
    def xyz(
        cls,
        page: Page,
        left: int | float | None = None,
        top: int | float | None = None,
        zoom: int | float | None = None,
    ) -> Self:
        """Creates an XYZ destination to ``page``.

        ``left`` and ``top`` are interpreted in ``page.coord_system`` and converted to
        PDF user space. If only one coordinate is provided, it is assigned to the
        corresponding PDF axis after accounting for page rotation. ``zoom`` is unchanged.
        A ``None`` coordinate means that the viewer should retain its current value.
        """
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        left, top = _xyz_coordinates(page, left, top)
        return cls([page.indirect_ref, PdfName(b"XYZ"), *nullify(left, top, zoom)])

    @classmethod
    def fit(cls, page: Page) -> Self:
        """Creates a destination to ``page`` with its contents magnified enough to fit
        the entire page within the window."""
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        return cls([page.indirect_ref, PdfName(b"Fit")])

    @classmethod
    def fit_horizontal(cls, page: Page, top: int | float | None = None) -> Self:
        """Fits the displayed page horizontally, positioning its top edge at ``top``.

        ``top`` is interpreted in ``page.coord_system``. A non-null image-space value
        raises :class:`ValueError` when the page is rotated by 90 or 270 degrees, since
        the image vertical axis does not align with the PDF y-axis required by ``FitH``.
        """
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        coord = _fit_axis_coordinate(page, "horizontal", top)
        return cls([page.indirect_ref, PdfName(b"FitH"), *nullify(coord)])

    @classmethod
    def fit_vertical(cls, page: Page, left: int | float | None = None) -> Self:
        """Fits the displayed page vertically, positioning its left edge at ``left``.

        ``left`` is interpreted in ``page.coord_system``. A non-null image-space value
        raises :class:`ValueError` when the page is rotated by 90 or 270 degrees, since
        the image horizontal axis does not align with the PDF x-axis required by ``FitV``.
        """
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        coord = _fit_axis_coordinate(page, "vertical", left)
        return cls([page.indirect_ref, PdfName(b"FitV"), *nullify(coord)])

    @classmethod
    def fit_rectangle(
        cls,
        page: Page,
        left: int | float,
        bottom: int | float,
        right: int | float,
        top: int | float,
    ) -> Self:
        """Fits the rectangle ``(left, bottom, right, top)`` to the window.

        The rectangle values are interpreted in ``page.coord_system`` (``left``, ``bottom``,
        ``right``, ``top`` in PDF coordinates; ``x0``, ``y0``, ``x1``, ``y1`` in image
        coordinates) and converted to a normalized PDF-space rectangle.
        """
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        rect = page.transformer.to_pdf_rect((left, bottom, right, top), page.coord_system)
        return cls([page.indirect_ref, PdfName(b"FitR"), *rect])

    @classmethod
    def fit_bbox(cls, page: Page) -> Self:
        """Creates a destination to ``page`` with its contents magnified enough to fit the
        page bounding box."""
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        return cls([page.indirect_ref, PdfName(b"FitB")])

    @classmethod
    def fit_bbox_horizontal(cls, page: Page, top: int | float | None = None) -> Self:
        """Fits the displayed page bounding box horizontally, positioning its
        top edge at ``top``.

        ``top`` is interpreted in ``page.coord_system``. A non-null image-space value
        raises :class:`ValueError` when the page is rotated by 90 or 270 degrees, since
        the image vertical axis does not align with the PDF y-axis required by ``FitBH``.
        """
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        coord = _fit_axis_coordinate(page, "horizontal", top)
        return cls([page.indirect_ref, PdfName(b"FitBH"), *nullify(coord)])

    @classmethod
    def fit_bbox_vertical(cls, page: Page, left: int | float | None = None) -> Self:
        """Fits the displayed page bounding box vertically, positioning its
        left edge at ``left``.

        ``left`` is interpreted in ``page.coord_system``. A non-null image-space value
        raises :class:`ValueError` when the page is rotated by 90 or 270 degrees, since
        the image horizontal axis does not align with the PDF x-axis required by ``FitBV``.
        """
        if page.indirect_ref is None:
            raise ValueError("page must be in document")

        coord = _fit_axis_coordinate(page, "vertical", left)
        return cls([page.indirect_ref, PdfName(b"FitBV"), *nullify(coord)])

    @property
    def page(self) -> Page:
        """The page the destination jumps to."""
        from pdfnaut.objects import Page

        page_ref = cast(PdfReference, self.data[0])
        return Page.from_dict(page_ref.get(), indirect_ref=page_ref)

    @property
    def kind(self) -> DestinationKind:
        """The kind of destination."""
        name = cast(PdfName, self[1]).value.decode()
        return cast(DestinationKind, name)

    @property
    def args(self) -> Sequence[PdfObject]:
        """The arguments provided to the destination, such as coordinates or the zoom factor."""
        return self[2:]


NamedDestination = PdfName | PdfHexString | bytes
DestType = NamedDestination | Destination
