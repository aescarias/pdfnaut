from typing import Literal, cast

from typing_extensions import Self

from pdfnaut.common.coords import CoordinateTransformer, CoordMode, CoordSystem, RectTuple

from ..common.dictmodels import IndirectModel, dictmodel, field
from ..cos.cstm_parser import ContentStreamParser
from ..cos.objects.base import PdfName, PdfReference, is_null_like
from ..cos.objects.containers import PdfArray, PdfDictionary
from ..cos.objects.stream import PdfStream
from ..cos.reader import PdfReader
from .annotations import AnnotationList

TabOrder = Literal["R", "C", "S", "A", "W"]


class _PageBoxName:
    MEDIA_BOX = "MediaBox"
    CROP_BOX = "CropBox"
    BLEED_BOX = "BleedBox"
    TRIM_BOX = "TrimBox"
    ART_BOX = "ArtBox"


@dictmodel(init=False)
class Page(IndirectModel):
    """A page in a PDF document (see ISO 32000-2:2020 § 7.7.3.3 "Page objects").

    Arguments:
        size (tuple[float, float]):
            The width and height of the physical medium in which the page should
            be printed or displayed. Values shall be provided in multiples of
            1/72 of an inch (points).

        pdf (PdfReader, optional):
            The PDF document that this page belongs to.

            In typical usage, this value need not be specified.
            pdfnaut will take care of populating it.

        indirect_ref (PdfReference, optional):
            The indirect reference that this page object is referred to by.

            As with ``pdf``, this value need not be specified in typical usage.
    """

    def _get_page_box(self, name: str) -> list[float] | None:
        box = self._raw.get(name)
        if box is None:
            return

        box = RectTuple(cast(PdfArray[float], box))
        return list(self._transformer.from_pdf_rect(box, self.coord_system))

    def _set_page_box(self, name: str, value: list[float] | None) -> None:
        if value is None:
            self._raw.data.pop(name, None)
        else:
            pdf_box = self._transformer.to_pdf_rect(RectTuple(value), self.coord_system)
            self._raw[name] = PdfArray(pdf_box)

        if name in {_PageBoxName.MEDIA_BOX, _PageBoxName.CROP_BOX}:
            self._set_transformer()

    @property
    def mediabox(self) -> list[float]:
        """A rectangle defining the boundaries of the physical medium in which the page
        should be printed or displayed."""

        mediabox = self._get_page_box(_PageBoxName.MEDIA_BOX)
        # this assert is unlikely to fail since a missing MediaBox would be
        # caught on page init operations
        assert mediabox is not None
        return mediabox

    @mediabox.setter
    def mediabox(self, value: list[float]) -> None:
        self._set_page_box(_PageBoxName.MEDIA_BOX, value)

    @property
    def cropbox(self) -> list[float] | None:
        """A rectangle defining the visible region of the page.

        If none, the cropbox is the same as the mediabox.
        """
        return self._get_page_box(_PageBoxName.CROP_BOX)

    @cropbox.setter
    def cropbox(self, value: list[float] | None) -> None:
        self._set_page_box(_PageBoxName.CROP_BOX, value)

    @property
    def bleedbox(self) -> list[float] | None:
        """A rectangle defining the region to which the contents of the page shall be
        clipped when output in a production environment.

        If none, the bleedbox is the same as the cropbox.
        """
        return self._get_page_box(_PageBoxName.BLEED_BOX)

    @bleedbox.setter
    def bleedbox(self, value: list[float] | None) -> None:
        self._set_page_box(_PageBoxName.BLEED_BOX, value)

    @property
    def trimbox(self) -> list[float] | None:
        """A rectangle defining the intended dimensions of the finished page after trimming.

        If none, the trimbox is the same as the cropbox.
        """
        return self._get_page_box(_PageBoxName.TRIM_BOX)

    @trimbox.setter
    def trimbox(self, value: list[float] | None) -> None:
        self._set_page_box(_PageBoxName.TRIM_BOX, value)

    @property
    def artbox(self) -> list[float] | None:
        return self._get_page_box(_PageBoxName.ART_BOX)

    @artbox.setter
    def artbox(self, value: list[float] | None) -> None:
        """A rectangle defining the extent of the page's meaningful content as intended
        by the page's creator.

        If none, the artbox is the same as the cropbox.
        """
        self._set_page_box(_PageBoxName.ART_BOX, value)

    resources: PdfDictionary | None = None
    """Resources required by the page contents.

    If the page requires no resources, this should return an empty resource
    dictionary. If the page inherits its resources from an ancestor,
    this should return None.
    """

    tab_order: TabOrder | None = field("Tabs", default=None)
    """(optional; PDF 1.5) The tab order to be used for annotations on the page.
    If present, it shall be one of the following values:

    - R: Row order
    - C: Column order
    - S: Logical structure order
    - A: Annotations array order (PDF 2.0)
    - W: Widget order (PDF 2.0)
    """

    user_unit: float = 1
    """The size of a user space unit, in multiples of 1/72 of an inch (by default, 1)."""

    metadata: PdfStream | None = None
    """A metadata stream, generally written in XMP, containing information about this page."""

    @property
    def rotation(self) -> int:
        """The number of degrees by which the page shall be visually rotated clockwise."""
        rotate = self._raw.get("Rotate")
        if is_null_like(rotate):
            return 0

        return cast(int, rotate)

    @rotation.setter
    def rotation(self, value: int) -> None:
        normalized = value % 360
        if normalized not in (0, 90, 180, 270):
            raise ValueError(f"unsupported rotation: {value}")

        self._raw["Rotate"] = value
        self._set_transformer()

    @classmethod
    def from_dict(
        cls,
        mapping: PdfDictionary,
        pdf: PdfReader | None = None,
        indirect_ref: PdfReference | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> Self:
        page = cls.__new__(cls)
        IndirectModel.__init__(page)
        page.pdf = pdf
        page.indirect_ref = indirect_ref
        page._raw = mapping
        page._coord_system = CoordSystem(coord_system)
        page._set_transformer()
        return page

    def __init__(
        self,
        size: tuple[float, float],
        *,
        pdf: PdfReader | None = None,
        indirect_ref: PdfReference | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> None:
        super().__init__()

        self.pdf = pdf
        self.indirect_ref = indirect_ref

        self._raw["Type"] = PdfName(b"Page")
        self._raw["MediaBox"] = PdfArray([0, 0, *size])
        self._coord_system = CoordSystem(coord_system)
        self._set_transformer()

    def _current_transformer_inputs(self) -> tuple[tuple[float, float, float, float], int, float]:
        raw_crop = self._raw.get("CropBox")
        raw_media = self._raw.get("MediaBox")
        box_obj = raw_crop if not is_null_like(raw_crop) else raw_media
        if is_null_like(box_obj):
            raise ValueError("Page is missing MediaBox")

        box_vals = tuple(float(v) for v in cast(PdfArray[float], box_obj))
        if len(box_vals) != 4:
            raise ValueError(f"Page box must have 4 coordinates, got {len(box_vals)}")

        box: RectTuple = (box_vals[0], box_vals[1], box_vals[2], box_vals[3])
        return box, self.rotation, 1.0

    def _set_transformer(self) -> None:
        box, rotation, scale = self._current_transformer_inputs()
        self._transformer = CoordinateTransformer(*box, rotation=rotation, scale=scale)
        self._transformer_key = (box, rotation, scale)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} mediabox={self.mediabox!r} rotation={self.rotation!r}>"

    @property
    def transformer(self) -> CoordinateTransformer:
        current_key = self._current_transformer_inputs()
        if getattr(self, "_transformer_key", None) != current_key:
            self._transformer = CoordinateTransformer(
                *current_key[0], rotation=current_key[1], scale=current_key[2]
            )
            self._transformer_key = current_key
        return self._transformer

    @property
    def coord_system(self) -> CoordSystem:
        return self._coord_system

    @coord_system.setter
    def coord_system(self, value: CoordMode) -> None:
        self._coord_system = CoordSystem(value)

    @property
    def content_stream(self) -> ContentStreamParser | None:
        """An iterator over the instructions producing the contents of this page."""
        contents = self._raw.get("Contents")
        if is_null_like(contents):
            return

        contents = cast("PdfStream | PdfArray[PdfStream]", contents)

        if isinstance(contents, PdfArray):
            # when Contents is an array, it shall be concatenated into a single
            # content stream with at least one whitespace character in between.
            return ContentStreamParser(b"\n".join(stm.decode() for stm in contents))

        return ContentStreamParser(contents.decode())

    @property
    def annotations(self) -> AnnotationList | None:
        """All annotations associated with this page. If a page does not specify
        a list of annotations, this field is none."""
        annots = self._raw.get("Annots")
        if is_null_like(annots):
            return

        annots = cast(PdfArray, annots)
        return AnnotationList(annots, pdf=self.pdf, page=self)

    def new_annotations(self) -> None:
        """Creates a new annotation list."""
        self._raw["Annots"] = PdfArray()
