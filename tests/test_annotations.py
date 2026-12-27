from pdfnaut.common.coords import CoordSystem
from pdfnaut.document import PdfDocument
from pdfnaut.objects import Page
from pdfnaut.objects.actions import URIAction
from pdfnaut.objects.annotations import Annotation, LinkAnnotation
from pdfnaut.objects.annotations.markup import LineAnnotation


def test_annotation_rect_is_normalized_when_added_to_page() -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        pdf.pages.append(page)
        page.new_annotations()

        annot = Annotation("Text", [10, 20, 30, 40], coord_system=CoordSystem.IMAGE)
        annotations = page.annotations
        assert annotations is not None
        annotations.append(annot)

        assert annot._raw["Rect"] == [10, 160, 30, 180]
        assert annot.rect == [10, 20, 30, 40]

        # Fresh wrappers obtained from the page list have the same transform context.
        assert page.annotations is not None
        assert page.annotations[0].rect == [10, 20, 30, 40]

        annot.rect = [15, 25, 35, 45]
        assert annot._raw["Rect"] == [15, 155, 35, 175]


def test_link_quad_points_are_transformed_through_page() -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        pdf.pages.append(page)
        page.new_annotations()

        annot = LinkAnnotation(
            [0, 0, 100, 200], URIAction("https://example.com"), coord_system=CoordSystem.IMAGE
        )
        annot.quad_points = [10, 20, 30, 40, 50, 60, 70, 80]
        annotations = page.annotations
        assert annotations is not None
        annotations.append(annot)

        assert annot._raw["QuadPoints"] == [10, 180, 30, 160, 50, 140, 70, 120]
        assert annot.quad_points == [10, 20, 30, 40, 50, 60, 70, 80]

        fetched = page.annotations[0] if page.annotations is not None else None
        assert isinstance(fetched, LinkAnnotation)
        assert fetched.quad_points == [10, 20, 30, 40, 50, 60, 70, 80]

        annot.quad_points = [5, 15, 25, 35, 45, 55, 65, 75]
        assert annot._raw["QuadPoints"] == [5, 185, 25, 165, 45, 145, 65, 125]


def test_line_path_is_normalized_when_added_to_page() -> None:
    with PdfDocument.new() as pdf:
        page = Page(size=(100, 200), coord_system=CoordSystem.IMAGE)
        pdf.pages.append(page)
        page.new_annotations()

        annot = LineAnnotation([10, 20, 30, 40], (10, 20), (30, 40), coord_system=CoordSystem.IMAGE)
        annotations = page.annotations
        assert annotations is not None
        annotations.append(annot)

        assert annot._raw["L"] == [10, 180, 30, 160]
        assert annot._raw["Rect"] == [10, 160, 30, 180]  # normalized rectangle
        assert annot.path == [10, 20, 30, 40]
        assert annot.rect == [10, 20, 30, 40]

        fetched = page.annotations[0] if page.annotations is not None else None
        assert isinstance(fetched, LineAnnotation)
        assert fetched.rect == [10, 20, 30, 40]
        assert fetched.path == [10, 20, 30, 40]

        annot.path = [5, 10, 15, 20]
        assert annot._raw["L"] == [5, 190, 15, 180]
