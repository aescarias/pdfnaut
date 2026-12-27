from __future__ import annotations

import enum
from collections.abc import Iterable, MutableSequence
from typing import TYPE_CHECKING, Literal, cast, get_args, overload

from typing_extensions import Self

from pdfnaut.common.coords import CoordMode, CoordSystem, RectTuple
from pdfnaut.common.dictmodels import IndirectModel, dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference, is_null_like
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
    """Flags defining the characteristics of an annotation.

    See ISO 32000-2:2020 § 12.5.3 "Annotation flags" for details.
    """

    NULL = 0
    """A default value meaning that no flags are set."""

    INVISIBLE = 1 << 0
    """If set, do not render or print the annotation. If clear, render the
    annotation according to its appearance stream, if any.
    
    Applies only to annotations which do not belong to any of the standard
    annotation types and for which no handler is available.
    """

    HIDDEN = 1 << 1
    """Do not render the annotation or allow user interaction with it."""

    PRINT = 1 << 2
    """If set, print the annotation when the page is printed, unless 
    :attr:`AnnotationFlags.HIDDEN` is also set. If clear, do not print 
    the annotation."""

    NO_ZOOM = 1 << 3
    """Do not scale the annotation's appearance to match the page's zoom factor."""

    NO_ROTATE = 1 << 4
    """Do not rotate the annotation's appearance to match the page's rotation."""

    NO_VIEW = 1 << 5
    """Do not render the annotation or allow user interaction with it, but still
    allow printing according to the :attr:`AnnotationFlags.PRINT` flag."""

    READ_ONLY = 1 << 6
    """Do not allow user interaction with the annotation. This flag is ignored 
    for widget annotations."""

    LOCKED = 1 << 7
    """Do not allow the annotation to be deleted or its properties (such as
    position and size) to be modified, but still allow its contents to be
    modified."""

    TOGGLE_NO_VIEW = 1 << 8
    """Toggle the :attr:`.AnnotationFlags.NO_VIEW` flag when selecting or 
    hovering over the annotation."""

    LOCKED_CONTENTS = 1 << 9
    """Do not allow the contents of the annotation to be modified."""


@dictmodel(init=False)
class Annotation(IndirectModel):
    """An annotation associates an object such as a note, link, or multimedia element
    with a location on a page of a PDF document.

    See ISO 32000-2:2020 § 12.5 "Annotations" for details.
    """

    kind: AnnotationKind = field("Subtype")
    """The kind of annotation. 
    
    ISO 32000-2:2020 Table 171 lists the standardized annotation types.
    """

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
        bound_page: Page | None = None,
        coord_system: CoordMode = CoordSystem.PDF,
    ) -> Self:
        annotation = cls.__new__(cls)
        IndirectModel.__init__(annotation)

        annotation._raw = mapping
        annotation.indirect_ref = indirect_ref

        annotation._bound_page = None
        source = CoordSystem(coord_system)
        annotation._pending_coord_system = source if source is not CoordSystem.PDF else None

        if bound_page is not None:
            annotation._attach_to_page(bound_page)

        return annotation

    def __init__(
        self,
        kind: AnnotationKind,
        rect: Iterable[float],
        *,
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
        self.last_modified = last_modified
        self.flags = flags
        self.color = color
        self.language = language

    def _attach_to_page(self, page: Page) -> None:
        if self._pending_coord_system is not None:
            rect = RectTuple(cast(PdfArray[float], self._raw["Rect"]))
            self._raw["Rect"] = PdfArray(
                page._transformer.to_pdf_rect(rect, self._pending_coord_system)
            )
            self._pending_coord_system = None

        self._bound_page = page

    @property
    def rect(self) -> list[float]:
        """A rectangle specifying the location of the annotation in the page."""
        rect = RectTuple(cast(PdfArray[float], self._raw["Rect"]))
        if self._bound_page is None:
            return list(rect)

        return list(
            self._bound_page._transformer.from_pdf_rect(rect, self._bound_page.coord_system)
        )

    @rect.setter
    def rect(self, value: Iterable[float]) -> None:
        rect = RectTuple(value)
        if self._bound_page is None:
            pdf_rect = rect
        else:
            pdf_rect = self._bound_page._transformer.to_pdf_rect(
                rect, self._bound_page.coord_system
            )

        self._raw["Rect"] = PdfArray(pdf_rect)


def annotation_into(
    annot: PdfDictionary,
    *,
    indirect_ref: PdfReference | None = None,
    bound_page: Page | None = None,
    coord_system: CoordMode = CoordSystem.PDF,
) -> Annotation:
    """Converts a mapping ``annot`` into an instance of :class:`.Annotation` or
    one of its subclasses according to the annotation subtype."""

    from . import markup, non_markup

    subtype = cast(PdfName, annot["Subtype"]).value.decode()

    kwargs = {"indirect_ref": indirect_ref, "bound_page": bound_page, "coord_system": coord_system}

    if subtype == "Link":
        return non_markup.LinkAnnotation.from_dict(annot, **kwargs)
    elif subtype == "Text":
        return markup.TextAnnotation.from_dict(annot, **kwargs)
    elif subtype == "Line":
        return markup.LineAnnotation.from_dict(annot, **kwargs)
    elif subtype == "Square":
        return markup.RectangleAnnotation.from_dict(annot, **kwargs)
    elif subtype == "Circle":
        return markup.EllipseAnnotation.from_dict(annot, **kwargs)
    elif subtype in get_args(MarkupAnnotationKind):
        return markup.MarkupAnnotation.from_dict(annot, **kwargs)
    else:
        return Annotation.from_dict(annot, **kwargs)


class AnnotationList(MutableSequence[Annotation]):
    """A mutable sequence representing the list of annotations (the ``Annots``
    key) in a page object."""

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
        if self.page is not None and is_null_like(self.page._raw.get("Annots")):
            return f"<{self.__class__.__name__} [] (unattached)>"

        return f"<{self.__class__.__name__} {self.array.data}>"

    def __len__(self) -> int:
        return len(self.array)

    def _ensure_annots_in_pdf(self, *annots: Annotation) -> list[PdfReference]:
        if annots and self.page is not None and is_null_like(self.page._raw.get("Annots")):
            self.page._raw["Annots"] = self.array

        references: list[PdfReference] = []

        for annot in annots:
            if self.pdf is None and annot.indirect_ref is None:
                raise PdfWriteError("annotation list must belong to a pdf")

            if self.page is not None:
                annot._attach_to_page(self.page)

            if annot.indirect_ref is not None:
                references.append(annot.indirect_ref)
                continue

            assert self.pdf is not None
            annot.indirect_ref = self.pdf.objects.add(annot._raw)
            references.append(annot.indirect_ref)

        return references
