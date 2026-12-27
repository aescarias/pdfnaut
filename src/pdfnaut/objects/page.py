from collections.abc import Iterable, Sequence
from enum import Enum
from typing import cast

from typing_extensions import Self

from ..common.coords import CoordinateTransformer, CoordMode, CoordSystem, RectTuple
from ..common.dictmodels import IndirectModel, dictmodel, field
from ..cos.cstm_parser import ContentStreamParser
from ..cos.objects.base import PdfName, PdfObject, PdfReference, is_null_like
from ..cos.objects.containers import PdfArray, PdfDictionary
from ..cos.objects.stream import PdfStream
from ..cos.reader import PdfReader
from .annotations import Annotation, AnnotationList


class _PageBoxName:
    MEDIA_BOX = "MediaBox"
    CROP_BOX = "CropBox"
    BLEED_BOX = "BleedBox"
    TRIM_BOX = "TrimBox"
    ART_BOX = "ArtBox"


class TabOrder(str, Enum):
    """Tab order used for annotations in a page."""

    ROW = "R"
    """Tab order by row."""

    COLUMN = "C"
    """Tab order by column."""

    STRUCTURE = "S"
    """Tab order by logical structure."""

    ANNOTATIONS_ARRAY = "A"
    """(PDF 2.0) Tab order by annotations array."""

    WIDGET = "W"
    """(PDF 2.0) Tab order by annotations array, widget annotations first."""

    def __str__(self) -> str:
        return self.value


@dictmodel(init=False)
class Page(IndirectModel):
    """A page in a PDF document.

    See ISO 32000-2:2020 § 7.7.3.3 "Page objects" for details.

    Arguments:
        size:
            The width and height of the physical medium in which the page should
            be printed or displayed. The width and height are expressed in points
            (1/72 of an inch).

        coord_system:
            Coordinate system used when reading or setting page boxes.
    """

    @staticmethod
    def _get_tab_order(order_name: PdfName) -> TabOrder | str:
        name = cast(PdfName, order_name).value.decode()
        if name in TabOrder._value2member_map_:
            return TabOrder(name)
        return name

    @staticmethod
    def _set_tab_order(order: TabOrder | str) -> PdfName:
        return PdfName(order.encode())

    tab_order: TabOrder | None = field(
        "Tabs", default=None, encoder=_set_tab_order, decoder=_get_tab_order
    )
    """The tab order to be used for annotations on the page. See :class:`TabOrder`."""

    user_unit: float = 1
    """The size of a user space unit, in multiples of 1/72 of an inch (by default, 1)."""

    metadata: PdfStream | None = None
    """A metadata stream, generally written in XMP, containing information about this page."""

    @classmethod
    def from_dict(
        cls,
        mapping: PdfDictionary,
        *,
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
        self, size: tuple[float, float], *, coord_system: CoordMode = CoordSystem.PDF
    ) -> None:
        super().__init__()

        self.pdf = None
        self.indirect_ref = None

        self._raw["Type"] = PdfName(b"Page")
        self._raw["MediaBox"] = PdfArray([0, 0, *size])
        self._raw["Resources"] = PdfDictionary()
        self._coord_system = CoordSystem(coord_system)
        self._set_transformer()

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} mediabox={self.mediabox!r} rotation={self.rotation!r}>"

    TransformerKey = tuple[RectTuple, int, float, CoordSystem]

    def _current_transformer_inputs(self) -> TransformerKey:
        box_rect = self._resolve_box_rect(_PageBoxName.CROP_BOX)
        if box_rect is None:
            box_rect = self._resolve_box_rect(_PageBoxName.MEDIA_BOX, inherit=True)
        if box_rect is None:
            raise ValueError("Page is missing MediaBox")

        box = RectTuple(float(v) for v in box_rect)
        return box, self.rotation, 1.0, self.coord_system

    def _set_transformer(self) -> None:
        box, rotation, scale, coord_system = self._current_transformer_inputs()
        self._transformer = CoordinateTransformer(*box, rotation=rotation, scale=scale)
        self._transformer_key = (box, rotation, scale, coord_system)

    @property
    def transformer(self) -> CoordinateTransformer:
        current_key = self._current_transformer_inputs()
        if getattr(self, "_transformer_key", None) != current_key:
            box, rotation, scale, _ = current_key
            self._transformer = CoordinateTransformer(*box, rotation=rotation, scale=scale)
            self._transformer_key = current_key
        return self._transformer

    @property
    def coord_system(self) -> CoordSystem:
        return self._coord_system

    @coord_system.setter
    def coord_system(self, value: CoordMode) -> None:
        self._coord_system = CoordSystem(value)
        self._set_transformer()

    def _get_inherited_raw(self, key: str) -> PdfObject | None:
        value = self._raw.get(key)
        if not is_null_like(value):
            return value

        current = self._raw.get("Parent")
        seen: set[int] = set()

        while not is_null_like(current):
            if not isinstance(current, PdfDictionary):
                break

            current = cast(PdfDictionary[str, PdfObject], current)

            node_id = id(current)
            if node_id in seen:
                break
            seen.add(node_id)

            inherited = current.get(key)
            if not is_null_like(inherited):
                return inherited

            current = current.get("Parent")

    def _resolve_box_rect(self, key: str, *, inherit: bool = False) -> RectTuple | None:
        box = self._get_inherited_raw(key) if inherit else self._raw.get(key)
        if is_null_like(box):
            return

        rect = RectTuple(cast(PdfArray[float], box))
        if len(rect) != 4:
            raise ValueError(f"{key} must have 4 coordinates, got {len(rect)}")
        return rect

    def _get_page_box(self, name: str, *, inherit: bool = False) -> list[float] | None:
        rect = self._resolve_box_rect(name, inherit=inherit)
        if rect is None:
            return

        return list(self._transformer.from_pdf_rect(rect, self.coord_system))

    def _set_page_box(self, name: str, value: Sequence[float] | None) -> None:
        if value is None:
            self._raw.data.pop(name, None)
        else:
            if len(value) != 4:
                raise ValueError(f"{name} must have 4 coordinates, got {len(value)}")

            pdf_box = self._transformer.to_pdf_rect(RectTuple(value), self.coord_system)
            self._raw[name] = PdfArray(pdf_box)

        if name in {_PageBoxName.MEDIA_BOX, _PageBoxName.CROP_BOX}:
            self._set_transformer()

    @property
    def mediabox(self) -> list[float]:
        """A rectangle defining the boundaries of the physical medium in which
        the page should be printed or displayed."""
        mediabox = self._get_page_box(_PageBoxName.MEDIA_BOX, inherit=True)
        if mediabox is None:
            raise ValueError("Page is missing MediaBox")
        return mediabox

    @mediabox.setter
    def mediabox(self, value: Sequence[float]) -> None:
        self._set_page_box(_PageBoxName.MEDIA_BOX, value)

    @property
    def cropbox(self) -> list[float] | None:
        """A rectangle defining the visible region of the page.

        If none, the cropbox is the same as the mediabox.
        """
        return self._get_page_box(_PageBoxName.CROP_BOX)

    @cropbox.setter
    def cropbox(self, value: Sequence[float] | None) -> None:
        self._set_page_box(_PageBoxName.CROP_BOX, value)

    @property
    def bleedbox(self) -> list[float] | None:
        """A rectangle defining the region to which the contents of the page shall be
        clipped when output in a production environment.

        If none, the bleedbox is the same as the cropbox.
        """
        return self._get_page_box(_PageBoxName.BLEED_BOX)

    @bleedbox.setter
    def bleedbox(self, value: Sequence[float] | None) -> None:
        self._set_page_box(_PageBoxName.BLEED_BOX, value)

    @property
    def trimbox(self) -> list[float] | None:
        """A rectangle defining the intended dimensions of the finished page after trimming.

        If none, the trimbox is the same as the cropbox.
        """
        return self._get_page_box(_PageBoxName.TRIM_BOX)

    @trimbox.setter
    def trimbox(self, value: Sequence[float] | None) -> None:
        self._set_page_box(_PageBoxName.TRIM_BOX, value)

    @property
    def artbox(self) -> list[float] | None:
        """A rectangle defining the extent of the page's meaningful content as intended
        by the page's creator.

        If none, the artbox is the same as the cropbox.
        """
        return self._get_page_box(_PageBoxName.ART_BOX)

    @artbox.setter
    def artbox(self, value: Sequence[float] | None) -> None:
        self._set_page_box(_PageBoxName.ART_BOX, value)

    @property
    def resources(self) -> PdfDictionary | None:
        """Resources used by this page."""
        resources = self._get_inherited_raw("Resources")
        if is_null_like(resources):
            return
        return cast(PdfDictionary, resources)

    @resources.setter
    def resources(self, value: PdfDictionary) -> None:
        self._raw["Resources"] = value

    @property
    def rotation(self) -> int:
        """The number of degrees by which the page shall be visually rotated clockwise."""
        rotate = self._get_inherited_raw("Rotate")
        if is_null_like(rotate):
            return 0

        return cast(int, rotate) % 360

    @rotation.setter
    def rotation(self, value: int) -> None:
        normalized = value % 360
        if normalized not in (0, 90, 180, 270):
            raise ValueError(f"unsupported rotation: {value}")

        self._raw["Rotate"] = normalized
        self._set_transformer()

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
            return ContentStreamParser(
                b"\n".join(stm.decode() for stm in contents if not is_null_like(stm))
            )

        return ContentStreamParser(contents.decode())

    @property
    def annotations(self) -> AnnotationList:
        """All annotations associated with this page."""
        annots = self._raw.get("Annots")
        if is_null_like(annots):
            return AnnotationList(PdfArray(), pdf=self.pdf, page=self)

        return AnnotationList(cast(PdfArray, annots), pdf=self.pdf, page=self)

    @annotations.setter
    def annotations(self, value: Iterable[Annotation]) -> None:
        array = PdfArray()
        annot_list = AnnotationList(array, pdf=self.pdf, page=self)
        annot_list.extend(value)
        self._raw["Annots"] = array
