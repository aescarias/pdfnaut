from __future__ import annotations

from io import BytesIO

import pytest

from pdfnaut import PdfDocument
from pdfnaut.objects import Page
from pdfnaut.objects.page_labels import PageLabelRange, PageNumberingStyle


def test_get_object() -> None:
    # Document with traditional xref table
    with PdfDocument(r"tests\docs\pdf2-incremental.pdf") as pdf:
        assert pdf.objects[1] is pdf.catalog
        assert pdf.get_object((1, 0), cache=False) is not pdf.objects[1]

    # Document with compressed xref table
    with PdfDocument(r"tests\docs\compressed-xref.pdf") as pdf:
        assert pdf.objects[1] is pdf.page_tree
        assert pdf.get_object((1, 0), cache=False) is not pdf.objects[1]


def test_insert_pages_to_new_doc() -> None:
    with PdfDocument.new() as pdf:
        page1 = Page(size=(595, 842))
        page1._raw["Ident"] = b"It is me!"

        page2 = Page(size=(595, 842))
        page2._raw["Ident"] = b"I'm another page!"

        pdf.pages.insert(0, page1)
        pdf.pages.insert(0, page2)

        assert pdf.pages[0]._raw["Ident"] == page2._raw["Ident"]
        assert pdf.pages[1]._raw["Ident"] == page1._raw["Ident"]


def test_add_pages_to_doc_with_flat_tree() -> None:
    docdata = BytesIO()
    with PdfDocument(r"tests\docs\pdf2-incremental.pdf") as origin_pdf:
        origin_pdf.pages.append(Page(size=(500, 500)))
        origin_pdf.pages.insert(0, Page(size=(300, 300)))
        origin_pdf.save(docdata)

    with PdfDocument(docdata) as new_pdf:
        assert len(new_pdf.pages) == 3
        assert new_pdf.pages[0].mediabox == [0, 0, 300, 300]
        assert new_pdf.pages[-1].mediabox == [0, 0, 500, 500]


def test_add_pages_to_doc_with_nested_tree() -> None:
    docdata = BytesIO()
    with PdfDocument(r"tests\docs\pdf-with-page-tree.pdf") as orig_pdf:
        orig_pdf.pages.append(p1 := Page(size=(500, 500)))
        orig_pdf.pages.insert(0, p2 := Page(size=(300, 300)))

        assert p1.indirect_ref is not None and p2.indirect_ref is not None
        orig_pdf.save(docdata)

    # saved changes
    with PdfDocument(docdata) as saved_pdf:
        assert len(saved_pdf.pages) == 6
        assert saved_pdf.pages[0].mediabox == [0, 0, 300, 300]
        assert saved_pdf.pages[-1].mediabox == [0, 0, 500, 500]


def test_remove_pages_from_doc() -> None:
    # flat tree
    with PdfDocument(r"tests\docs\pdf2-incremental.pdf") as pdf:
        last_page = pdf.pages[-1]
        assert pdf.pages.pop() is last_page
        assert last_page.indirect_ref is None
        assert len(pdf.pages) == 0

    # nested tree
    with PdfDocument(r"tests\docs\pdf-with-page-tree.pdf") as pdf:
        second_page = pdf.pages[1]
        assert pdf.pages.pop(1) is second_page
        assert second_page.indirect_ref is None
        assert len(pdf.pages) == 3

    # nested tree via delitem
    with PdfDocument(r"tests\docs\pdf-with-page-tree.pdf") as pdf:
        second_page = pdf.pages[1]
        del pdf.pages[1]

        assert second_page.indirect_ref is None
        assert len(pdf.pages) == 3


def test_replace_page() -> None:
    with PdfDocument("tests/docs/pdf-with-page-tree.pdf") as pdf:
        prev_page = pdf.pages[0]
        new_page = Page(size=(612.4, 791))
        new_page._raw["Ident"] = b"It is me!"

        pdf.pages[0] = new_page

        # check if the replacement invalidated the previous page's reference
        assert prev_page.indirect_ref is None
        assert new_page.indirect_ref is not None

        # check our work
        assert pdf.pages[0] is new_page


def test_replace_page_from_doc_to_doc() -> None:
    origin_pdf = PdfDocument(r"tests\docs\pdf-with-page-tree.pdf")
    replacing_pdf = PdfDocument(r"tests\docs\pdf2-incremental.pdf")

    origin_pdf.pages[0] = replacing_pdf.pages[0]

    replaced_page = origin_pdf.pages[0]
    source_page = replacing_pdf.pages[0]

    assert replaced_page.indirect_ref != source_page.indirect_ref

    origin_pdf.close()
    replacing_pdf.close()


def test_index_page() -> None:
    with PdfDocument(r"tests\docs\usenix-example-paper.pdf") as origin_pdf:
        page = origin_pdf.pages[2]
        assert origin_pdf.pages.index(page) == 2
        assert origin_pdf.pages.count(page) == 1  # page is present


def test_page_labels() -> None:
    with PdfDocument.new() as pdf:
        for _ in range(14):
            page = Page((595, 842))
            pdf.pages.append(page)

        # page 1-3
        pdf.page_labels[0] = PageLabelRange(PageNumberingStyle.DECIMAL_ARABIC)

        # page 4-8
        pdf.page_labels[3] = PageLabelRange(PageNumberingStyle.UPPERCASE_ROMAN, prefix="Annex-")

        # page 9-15
        pdf.page_labels[8] = PageLabelRange(PageNumberingStyle.LOWERCASE_LETTER, start=10)

        assert list(pdf.page_labels.get_all()) == [
            "1",
            "2",
            "3",
            "Annex-I",
            "Annex-II",
            "Annex-III",
            "Annex-IV",
            "Annex-V",
            "j",
            "k",
            "l",
            "m",
            "n",
            "o",
        ]

        assert pdf.page_labels.get_label_for(0) == "1"
        assert pdf.page_labels.get_label_for(5) == "Annex-III"
        assert pdf.page_labels.get_label_for(9) == "k"

        with pytest.raises(IndexError):
            pdf.page_labels.get_label_for(-1)
            pdf.page_labels.get_label_for(15)

        assert list(pdf.page_labels.get_labels_in_range(0)) == ["1", "2", "3"]
        assert sum(1 for _ in pdf.page_labels.get_ranges()) == 3
