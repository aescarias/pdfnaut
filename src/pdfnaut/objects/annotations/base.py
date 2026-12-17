from __future__ import annotations

import enum
from collections.abc import Iterable, MutableSequence
from typing import TYPE_CHECKING, Literal, cast, get_args, overload

from typing_extensions import Self

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import IndirectModel, ValueModel, dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary
from pdfnaut.cos.reader import PdfReader
from pdfnaut.exceptions import PdfParseError, PdfWriteError

if TYPE_CHECKING:
    from pdfnaut.objects.page import Page

MarkupAnnotationKind = Literal[
    "Text",
    "FreeText",
    "Line",
    "Square",
    "Circle",
    "Polygon",
    "PolyLine",
    "Highlight",
    "Underline",
    "Squiggly",
    "StrikeOut",
    "Caret",
    "Stamp",
    "Ink",
    "FileAttachment",
    "Sound",
    "Redact",
    "Projection",
]

NonMarkupAnnotationKind = Literal[
    "Link",
    "Popup",
    "Movie",
    "Screen",
    "Widget",
    "PrinterMark",
    "TrapNet",
    "Watermark",
    "3D",
    "RichMedia",
]

AnnotationKind = Literal[MarkupAnnotationKind | NonMarkupAnnotationKind]


class AnnotationFlags(enum.IntFlag):
    """Flags for a particular annotation.

    See ISO 32000-2:2020 § 12.5.3 "Annotation flags" for details.
    """

    NULL = 0
    """A default value meaning that no flags are set."""

    INVISIBLE = 1 << 0
    """If the annotation is non-standard, do not render or print the annotation.
    
    If this flag is clear, the annotation shall be rendered according to its 
    appearance stream.
    """

    HIDDEN = 1 << 1
    """Do not render the annotation or allow user interaction with it."""

    PRINT = 1 << 2
    """Print the annotation when the page is printed unless :attr:`.AnnotationFlags.HIDDEN` 
    is set. If clear, do not print the annotation."""

    NO_ZOOM = 1 << 3
    """Do not scale the annotation's appearance to the page's zoom factor."""

    NO_ROTATE = 1 << 4
    """Do not rotate the annotation to match the page's rotation."""

    NO_VIEW = 1 << 5
    """Do not render the annotation or allow user interaction with it, but still
    allow printing according to the :attr:`.AnnotationFlags.PRINT` flag."""

    READ_ONLY = 1 << 6
    """Do not allow user interaction with the annotation. This is ignored for Widget
    annotations."""

    LOCKED = 1 << 7
    """Do not allow the annotation to be removed or its properties to be modified
    but still allow its contents to be modified."""

    TOGGLE_NO_VIEW = 1 << 8
    """Toggle the :attr:`.AnnotationFlags.NO_VIEW` flag when selecting or hovering 
    over the annotation."""

    LOCKED_CONTENTS = 1 << 9
    """Do not allow the contents of the annotation to be modified."""


@dictmodel(init=False)
class Annotation(IndirectModel):
    """An annotation associates an object such as a note, link, or multimedia element
    with a location on a page of a PDF document.

    See ISO 32000-2:2020 § 12.5 "Annotations" for details.
    """

    kind: AnnotationKind = field("Subtype")
    """The kind of annotation. See ISO 32000-2:2020 "Table 171 — Annotation types" for details."""

    contents: str | None = None
    """The text contents displayed when the annotation is open or, if this annotation 
    type does not display text, an alternative description of the annotation's contents."""

    name: str | None = field("NM", default=None)
    """An annotation name uniquely identifying the annotation among others in its page."""

    last_modified: str | None = field("M", default=None)
    """The date and time the annotation was most recently modified.

    This should be a valid PDF date string, though processors are expected to accept 
    and display strings of any format."""

    language: str | None = field("Lang", default=None)
    """(PDF 2.0) A language identifier specifying the natural language for all 
    text in the annotation except where overridden by other explicit language 
    specifications.
    
    See ISO 32000-2:2020 § 14.9.2 "Natural language specification" for details.
    """

    flags: AnnotationFlags = field("F", default=AnnotationFlags.NULL)
    """Flags specifying various characteristics of the annotation."""

    color: list[float] | None = field("C", default=None, encoder=PdfArray, decoder=list)
    """An array of 0 to 4 numbers in the range 0.0 to 1.0, representing a color used
    for the following purposes:

    - The background of the annotation's icon when closed.
    - The title bar of the annotation's popup window.
    - The border of a link annotation.

    The number of array elements determines the color space in which the color shall
    be defined: 0 is no color or transparent, 1 is grayscale, 3 is RGB, and 4 is CMYK.
    """

    @classmethod
    def from_dict(
        cls,
        mapping: PdfDictionary,
        *,
        indirect_ref: PdfReference | None = None,
    ) -> Self:
        dictionary = cls("Text", [0, 0, 0, 0], "", "", indirect_ref=indirect_ref)
        dictionary._raw = mapping

        return dictionary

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
        super().__init__()

        self.indirect_ref = indirect_ref

        self._bound_page = None
        source = CoordSystem(coord_system)
        self._pending_coord_system = source if source is not CoordSystem.PDF else None
        self.rect = list(rect)

        if bound_page is not None:
            self._attach_to_page(bound_page)

        self.kind = kind
        self.contents = contents
        self.name = name

    def _attach_to_page(self, page: Page) -> None:
        if self._pending_coord_system is not None:
            rect = tuple(self._raw["Rect"])
            self._raw["Rect"] = PdfArray(
                page._transformer.to_pdf_rect(rect, self._pending_coord_system)
            )
            self._pending_coord_system = None

        self._bound_page = page

    @property
    def rect(self) -> list[float]:
        """A rectangle specifying the location of the annotation in the page."""
        rect = tuple(self._raw["Rect"])
        if self._bound_page is None:
            return list(rect)

        return list(
            self._bound_page._transformer.from_pdf_rect(rect, self._bound_page.coord_system)
        )

    @rect.setter
    def rect(self, value: Iterable[float]) -> None:
        rect = tuple(value)
        if self._bound_page is None:
            pdf_rect = rect
        else:
            pdf_rect = self._bound_page._transformer.to_pdf_rect(
                rect, self._bound_page.coord_system
            )

        self._raw["Rect"] = PdfArray(pdf_rect)


def annotation_into(
    annot: PdfDictionary, *, indirect_ref: PdfReference | None = None
) -> Annotation:
    """Converts a mapping ``annot`` into an instance of :class:`.Annotation` or
    one of its subclasses according to the annotation subtype."""

    from . import markup, non_markup

    subtype = cast(PdfName, annot["Subtype"]).value.decode()

    if subtype == "Link":
        return non_markup.LinkAnnotation.from_dict(annot, indirect_ref=indirect_ref)
    elif subtype == "Text":
        return markup.TextAnnotation.from_dict(annot, indirect_ref=indirect_ref)
    elif subtype == "Line":
        return markup.LineAnnotation.from_dict(annot, indirect_ref=indirect_ref)
    elif subtype == "Square":
        return markup.RectangleAnnotation.from_dict(annot, indirect_ref=indirect_ref)
    elif subtype in get_args(MarkupAnnotationKind):
        return markup.MarkupAnnotation.from_dict(annot, indirect_ref=indirect_ref)
    else:
        return Annotation.from_dict(annot, indirect_ref=indirect_ref)


class BorderStyleType(str, enum.Enum):
    """The border style type applied to an annotation via :class:`.AnnotationBorderStyle`."""

    SOLID = "S"
    """A solid rectangle."""

    DASHED = "D"
    """A dashed rectangle specified by :attr:`.AnnotationBorderStyle.dash_pattern`."""

    BEVELED = "B"
    """A simulated embossed (beveled) rectangle."""

    INSET = "I"
    """A simulated engraved (inset) rectangle."""

    UNDERLINE = "U"
    """An underline."""

    def __str__(self) -> str:
        return self.value


@dictmodel
class AnnotationBorderStyle(ValueModel):
    """The border style for the outline that surrounds an annotation.

    See ISO 32000-2:2020 § 12.5.4 "Border styles" for details.
    """

    width: float = field("W", default=1)
    """The border width in points."""

    @staticmethod
    def _get_style(style_name: PdfName) -> BorderStyleType | str:
        name = cast(PdfName, style_name).value.decode()

        if name in list(BorderStyleType):
            return BorderStyleType(name)

        return name

    @staticmethod
    def _set_style(style: BorderStyleType | str) -> PdfName:
        return PdfName(style.encode())

    style: BorderStyleType | str = field(
        "S", default=BorderStyleType.SOLID, encoder=_set_style, decoder=_get_style
    )
    """The border style."""

    dash_pattern: list[int] | None = field("D", default=None, encoder=PdfArray, decoder=list)
    """The dash pattern that will be used for the border if the style specified
    is dashed. The array consists of alternating dashes and gaps. The dash phase
    is not specified and is assumed to be zero."""

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        border_style = cls()
        border_style._raw = mapping
        return border_style


class BorderEffectType(str, enum.Enum):
    """The border effect type to be applied to an annotation."""

    CLOUDY = "C"
    """The annotation's border shall be drawn as a series of convex curved
    line segments in a manner that resembles the appearance of a cloud."""

    NONE = "S"
    """No effect shall be applied; styling shall be determined by the 
    annotation border style."""

    def __str__(self) -> str:
        return self.value


@dictmodel
class AnnotationBorderEffect(ValueModel):
    """The border effect dictionary, as described in ISO 32000-2:2020 § 12.5.4 "Border styles"."""

    @staticmethod
    def _get_type(type_name: PdfName) -> BorderEffectType | str:
        name = cast(PdfName, type_name).value.decode()

        if name in list(BorderEffectType):
            return BorderEffectType(name)

        return name

    @staticmethod
    def _set_type(type_: BorderEffectType | str) -> PdfName:
        return PdfName(type_.encode())

    type: BorderEffectType | str | None = field(
        "S", default=None, encoder=_set_type, decoder=_get_type
    )
    """The border effect that will be applied to the annotation."""

    intensity: int = field("I", default=0)
    """For :attr:`.BorderEffectType.CLOUDY`, the intensity of the effect, in the 
    range of 0 to 2."""

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        effect = cls()
        effect._raw = mapping
        return effect


class AnnotationList(MutableSequence[Annotation]):
    """A mutable sequence representing the list of annotations (the ``Annots`` key)
    in a page object."""

    def __init__(
        self, array: PdfArray, pdf: PdfReader | None = None, page: Page | None = None
    ) -> None:
        self.pdf = pdf
        self.array = array
        self.page = page

    @overload
    def __getitem__(self, index: int) -> Annotation: ...
    @overload
    def __getitem__(self, index: slice) -> MutableSequence[Annotation]: ...

    def __getitem__(self, index: int | slice) -> Annotation | MutableSequence[Annotation]:
        # TODO: implement caching similar to page list
        if isinstance(index, int):
            ref = cast(PdfReference, self.array.data[index])
            return self._annotation_from_ref(ref)

        return [
            self._annotation_from_ref(ref)
            for ref in cast(list[PdfReference], self.array.data[index])
        ]

    def _annotation_from_ref(self, ref: PdfReference) -> Annotation:
        annot = annotation_into(ref.get(), indirect_ref=ref)
        if self.page is not None:
            annot._attach_to_page(self.page)
        return annot

    @overload
    def __setitem__(self, index: int, value: Annotation) -> None: ...
    @overload
    def __setitem__(self, index: slice, value: Iterable[Annotation]) -> None: ...

    def __setitem__(self, index: int | slice, value: Annotation | Iterable[Annotation]) -> None:
        if isinstance(index, slice):
            value = cast(Iterable[Annotation], value)
            self.array[index] = self._ensure_annots_in_pdf(*value)
        else:
            value = cast(Annotation, value)
            self.array[index] = self._ensure_annots_in_pdf(value)[0]

    @overload
    def __delitem__(self, index: int) -> None: ...
    @overload
    def __delitem__(self, index: slice) -> None: ...

    def __delitem__(self, index: int | slice) -> None:
        del self.array[index]  # TODO: consider also deleting the associated annotation

    def insert(self, index: int, value: Annotation) -> None:
        """Inserts an annotation ``value`` at ``index``."""
        self.array.insert(index, self._ensure_annots_in_pdf(value)[0])

    def append(self, value: Annotation) -> None:
        """Appends an annotation ``value`` to the list."""
        self.array.append(self._ensure_annots_in_pdf(value)[0])

    def clear(self) -> None:
        """Clears the annotation list."""
        self.array.clear()

    def extend(self, values: Iterable[Annotation]) -> None:
        """Extends the annotation list by appending ``values`` to its end."""
        self.array.extend(self._ensure_annots_in_pdf(*values))

    def reverse(self) -> None:
        """Reverses the annotation list."""
        self.array.reverse()

    def pop(self, index: int = -1) -> Annotation:
        """Pops an annotation at ``index``."""
        value = cast(PdfReference, self.array.pop(index))
        return self._annotation_from_ref(value)

    def remove(self, value: Annotation) -> None:
        """Removes an annotation ``value`` from the list."""

        if value.indirect_ref is None:
            raise PdfParseError("annotation has no indirect reference")

        self.array.remove(value.indirect_ref)

    def __iadd__(self, values: Iterable[Annotation]) -> Self:
        self.extend(values)
        return self

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.array.data}>"

    def __len__(self) -> int:
        return len(self.array)

    def _ensure_annots_in_pdf(self, *annots: Annotation) -> list[PdfReference]:
        references: list[PdfReference] = []

        for annot in annots:
            if self.pdf is None and annot.indirect_ref is None:
                raise PdfWriteError("annotation list must belong to a pdf")

            if self.page is not None:
                annot._attach_to_page(self.page)
                if self.page.indirect_ref is not None:
                    annot._raw["P"] = self.page.indirect_ref

            if annot.indirect_ref is not None:
                references.append(annot.indirect_ref)
                continue

            assert self.pdf is not None
            annot.indirect_ref = self.pdf.objects.add(annot._raw)
            references.append(annot.indirect_ref)

        return references
