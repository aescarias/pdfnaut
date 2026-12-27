from collections.abc import Iterable
from datetime import datetime
from typing import Annotated

from pdfnaut.common.coords import CoordMode, CoordSystem
from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfReference
from pdfnaut.objects.annotations.base import AnnotationFlags
from pdfnaut.objects.annotations.markup import MarkupAnnotation
from pdfnaut.objects.page import Page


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

    def __init__(
        self,
        rect: Iterable[float],
        *,
        # text specific
        is_open: bool = False,
        icon: str = "Note",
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
            "Text",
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

        self.is_open = is_open
        self.icon = icon
