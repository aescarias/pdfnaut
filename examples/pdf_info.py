"""This script prints basic document information."""

from __future__ import annotations

import sys
from getpass import getpass
from typing import cast

from pdfnaut import PdfDocument
from pdfnaut.cos.objects.containers import PdfDictionary
from pdfnaut.cos.reader import PermsAcquired
from pdfnaut.objects.catalog import PageLayout, PageMode, UserAccessPermissions


def humanize_page_layout(page_layout: PageLayout) -> str:
    if page_layout == "SinglePage":
        return "Single page (default)"
    elif page_layout == "OneColumn":
        return "One column"
    elif page_layout == "TwoColumnLeft":
        return "Two column, odd-numbered left"
    elif page_layout == "TwoColumnRight":
        return "Two column, odd-numbered right"
    elif page_layout == "TwoPageLeft":
        return "Two page, odd-numbered left"
    elif page_layout == "TwoPageRight":
        return "Two page, odd-numbered right"

    return f"/{page_layout}"


def humanize_page_mode(page_mode: PageMode) -> str:
    if page_mode == "FullScreen":
        return "Full-screen mode"
    elif page_mode == "UseAttachments":
        return "Attachments panel visible"
    elif page_mode == "UseNone":
        return "Default"
    elif page_mode == "UseOC":
        return "Optional content group panel visible"
    elif page_mode == "UseOutlines":
        return "Document outline visible"
    elif page_mode == "UseThumbs":
        return "Thumbnail images visible"

    return f"/{page_mode}"


def print_permissions(flags: UserAccessPermissions) -> None:
    perm_titles = {
        UserAccessPermissions.PRINT: "Print document",
        UserAccessPermissions.MODIFY: "Modify document",
        UserAccessPermissions.COPY_CONTENT: "Copy/extract content",
        UserAccessPermissions.MANAGE_ANNOTATIONS: "Manage annotations",
        UserAccessPermissions.FILL_FORM_FIELDS: "Fill form fields",
        UserAccessPermissions.ACCESSIBILITY: "Accessibility override",
        UserAccessPermissions.ASSEMBLE_DOCUMENT: "Assemble document",
        UserAccessPermissions.FAITHFUL_PRINT: "Print document in high quality",
    }

    maxlen = len(max(perm_titles.values(), key=len))

    for flag in UserAccessPermissions:
        status = "Allowed" if flags & flag == flag else "Not allowed"

        print(f"{perm_titles[flag]:>{maxlen}}: {status}")


def humanize_access_level(level: PermsAcquired) -> str:
    if level == PermsAcquired.OWNER:
        return "Owner (full access)"
    elif level == PermsAcquired.USER:
        return "User (under permissions)"

    return "No access"  # this one shouldn't happen though


def get_metadata_status(pdf: PdfDocument) -> str:
    return "Yes" if pdf.xmp_info is not None else "No"


def get_acroform_status(pdf: PdfDocument) -> str:
    acroform = cast(PdfDictionary | None, pdf.catalog.get("AcroForm"))
    if not acroform:
        return "No"

    if acroform.get("XFA"):
        return "Yes (XFA)"

    return "Yes (AcroForm)"


def get_javascript_status(pdf: PdfDocument) -> str:
    names = cast(PdfDictionary | None, pdf.catalog.get("Names"))

    if not names:
        return "No"

    return "Yes" if names.get("JavaScript") else "No"


def get_embfile_status(pdf: PdfDocument) -> str:
    names = cast(PdfDictionary | None, pdf.catalog.get("Names"))
    if not names:
        return "No"

    return "Yes" if names.get("EmbeddedFiles") else "No"


def get_tagged_status(pdf: PdfDocument) -> str:
    info = pdf.mark_info

    if info and info.marked:
        if info.suspects and info.user_properties:
            return "Yes (partial, with user properties)"
        elif info.suspects:
            return "Yes (partial)"

        return "Yes"
    elif pdf.catalog.get("StructTreeRoot"):
        return "Yes"

    return "No"


def print_doc_info(pdf: PdfDocument) -> None:
    if pdf.doc_info is None:
        print("Document has no information dictionary.")
        return

    if pdf.doc_info.title is not None:
        print(f"Title:            {pdf.doc_info.title}")

    if pdf.doc_info.subject is not None:
        print(f"Subject:          {pdf.doc_info.subject}")

    if pdf.doc_info.author is not None:
        print(f"Author:           {pdf.doc_info.author}")

    if pdf.doc_info.keywords is not None:
        print(f"Keywords:         {pdf.doc_info.keywords}")

    if pdf.doc_info.creator is not None:
        print(f"Creator:          {pdf.doc_info.creator}")

    if pdf.doc_info.producer is not None:
        print(f"Producer:         {pdf.doc_info.producer}")

    if pdf.doc_info.creation_date is not None:
        print(f"Created:          {pdf.doc_info.creation_date}")

    if pdf.doc_info.modify_date is not None:
        print(f"Modified:         {pdf.doc_info.modify_date}")

    print(f"Trapping:         {pdf.doc_info.trapped}")


if len(sys.argv) < 2:
    print(f"usage: {sys.argv[0]} [filename]")
    sys.exit(1)

with PdfDocument(sys.argv[1]) as doc:
    if not doc.access_level:
        password = getpass("Document password: ")
        if not doc.decrypt(password):
            print("Authentication failed. Try again!")
            sys.exit(1)

    print_doc_info(doc)

    if doc.language is not None:
        print(f"Language:         {doc.language}")

    print(f"Page Layout:      {humanize_page_layout(doc.page_layout)}")
    print(f"Page Mode:        {humanize_page_mode(doc.page_mode)}")
    print(f"Page Count:       {len(doc.pages)}")

    print(f"PDF Version:      {doc.pdf_version}")
    print(f"Tagged:           {get_tagged_status(doc)}")
    print(f"Access Level:     {humanize_access_level(doc.access_level)}")
    print(f"Has Forms:        {get_acroform_status(doc)}")
    print(f"Has Javascript:   {get_javascript_status(doc)}")
    print(f"Has Attachments:  {get_embfile_status(doc)}")
    print(f"Has XMP Metadata: {get_metadata_status(doc)}")

    if (perms := doc.access_permissions) is not None:
        print("Permissions:")
        print_permissions(perms)
