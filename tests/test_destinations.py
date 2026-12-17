import pytest

from pdfnaut.common.coords import CoordSystem
from pdfnaut.cos.objects import PdfNull
from pdfnaut.document import PdfDocument
from pdfnaut.objects import Page
from pdfnaut.objects.destinations import Destination


@pytest.mark.parametrize(
    "rotation",
    [90, 270],
)
def test_fit_destinations_reject_misaligned_image_coordinates(rotation: int) -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        page.rotation = rotation
        pdf.pages.append(page)

        with pytest.raises(ValueError, match="axes do not align"):
            Destination.fit_horizontal(page, top=20)
        with pytest.raises(ValueError, match="axes do not align"):
            Destination.fit_vertical(page, left=10)
        with pytest.raises(ValueError, match="axes do not align"):
            Destination.fit_bbox_horizontal(page, top=20)
        with pytest.raises(ValueError, match="axes do not align"):
            Destination.fit_bbox_vertical(page, left=10)


@pytest.mark.parametrize(
    ("rotation", "horizontal_value", "vertical_value"),
    [(0, 180, 10), (180, 20, 90)],
)
def test_fit_destinations_transform_aligned_image_coordinates(
    rotation: int, horizontal_value: float, vertical_value: float
) -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        page.rotation = rotation
        pdf.pages.append(page)

        horizontal = Destination.fit_horizontal(page, top=20)
        assert horizontal.kind == "FitH"
        assert list(horizontal.args) == [horizontal_value]

        vertical = Destination.fit_vertical(page, left=10)
        assert vertical.kind == "FitV"
        assert list(vertical.args) == [vertical_value]


def test_coordinate_destinations_transform_image_coordinates() -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        page.rotation = 90
        pdf.pages.append(page)

        xyz = Destination.xyz(page, left=10, top=20, zoom=1.5)
        assert list(xyz.args) == [20, 10, 1.5]

        partial_xyz = Destination.xyz(page, left=10)
        assert partial_xyz.kind == "XYZ"
        assert isinstance(partial_xyz.args[0], PdfNull)
        assert partial_xyz.args[1] == 10

        rectangle = Destination.fit_rectangle(page, 10, 20, 30, 40)
        assert rectangle.kind == "FitR"
        assert list(rectangle.args) == [20, 10, 40, 30]


def test_fit_destinations_preserve_null_coordinates_when_axes_do_not_align() -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        page.rotation = 90
        pdf.pages.append(page)

        destinations = [
            (Destination.fit_horizontal(page), "FitH"),
            (Destination.fit_vertical(page), "FitV"),
            (Destination.fit_bbox_horizontal(page), "FitBH"),
            (Destination.fit_bbox_vertical(page), "FitBV"),
        ]
        for destination, expected_kind in destinations:
            assert destination.kind == expected_kind
            assert isinstance(destination.args[0], PdfNull)
