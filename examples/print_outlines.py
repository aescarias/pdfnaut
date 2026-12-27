"""This script prints the outline tree of a PDF document."""

import sys
from getpass import getpass

from pdfnaut import PdfDocument
from pdfnaut.objects.outlines import OutlineItem, OutlineTree


def print_outline_tree(
    tree: OutlineItem | OutlineTree, *, level: int = 0, indent: str = "  ", indicator: str = ""
) -> None:
    outline = tree.first

    while outline is not None:
        title = outline.text
        print(f"{indent * level}{indicator}{title}")

        if outline.first is not None:
            print_outline_tree(outline, level=level + 1, indent=indent, indicator=indicator)

        outline = outline.next


if len(sys.argv) < 2:
    print(f"usage: {sys.argv[0]} [filename]")
    sys.exit(1)

with PdfDocument(sys.argv[1]) as pdf:
    if not pdf.access_level:
        password = getpass("Document password: ")
        if not pdf.decrypt(password):
            print("Authentication failed. Try again!")
            sys.exit(1)

    if pdf.outline.children:
        print_outline_tree(pdf.outline, indicator="- ")
    else:
        print("This document has no outlines.")
