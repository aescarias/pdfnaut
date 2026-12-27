from collections.abc import Iterable
from datetime import datetime
from enum import Enum
from typing import cast

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference, is_null_like
from pdfnaut.objects.annotations.base import (
    Annotation,
    AnnotationFlags,
    AnnotationKind,
    annotation_into,
)
from pdfnaut.objects.page import Page


class AnnotationReplyType(str, Enum):
    """The reply type or relationship between an annotation and its
    annotation's :attr:`.MarkupAnnotation.in_reply_to` value."""

    REPLY = "R"
    """The annotation is considered a reply to another annotation."""

    GROUP = "Group"
    """The annotation shall be grouped with the annotation replied to."""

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
        *,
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
            kind,
            rect,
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

        self.title = title
        self.creation_date = creation_date
        self.subject = subject

    @property
    def in_reply_to(self) -> Annotation | None:
        """The annotation this annotation is replying to."""
        irt = self._raw.get("IRT")
        if is_null_like(irt):
            return

        irt = cast(PdfReference, self._raw.data["IRT"])
        return annotation_into(irt.get(), indirect_ref=irt, bound_page=self._bound_page)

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
