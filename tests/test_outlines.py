from io import BytesIO

import pytest

from pdfnaut import PdfDocument
from pdfnaut.objects.actions import URIAction
from pdfnaut.objects.destinations import Destination
from pdfnaut.objects.outlines import OutlineItem, OutlineTree, flatten_outlines, is_outline_tree
from pdfnaut.objects.page import Page


def test_outline_tree_detection() -> None:
    """Tests that the helper function ``is_outline_tree`` correctly distinguishes
    between outline items, outline trees, and other object types."""

    # tree with explicit /Outlines
    tree_1 = OutlineTree()
    assert is_outline_tree(tree_1._raw)

    # tree with no explicit /Outlines, check /First and /Last detection
    with PdfDocument.new() as pdf:
        tree_2 = OutlineTree()
        tree_2.children.append(OutlineItem("One"))
        tree_2.children.append(OutlineItem("Two"))
        pdf.outline = tree_2  # /First and /Last are populated here

        tree_2._raw.pop("Type", None)
        assert "First" in tree_2._raw and "Last" in tree_2._raw
        assert is_outline_tree(tree_1._raw)

    # outline item
    item = OutlineItem("A simple outline")
    assert not is_outline_tree(item._raw)

    # different object
    act = URIAction("https://example.com")
    assert not is_outline_tree(act._raw)


def test_flatten_outlines() -> None:
    """Tests outline flattening order, empty/unattached trees, and cyclic /Next links."""
    unattached_tree = OutlineTree()
    assert list(flatten_outlines(unattached_tree)) == []

    with PdfDocument("tests/docs/wikipedia-xmp.pdf") as pdf:
        pdf.outline = OutlineTree()
        assert list(flatten_outlines(pdf.outline)) == []

        first = OutlineItem("First", Destination.fit(pdf.pages[0]))
        second = OutlineItem("Second", Destination.fit(pdf.pages[1]))
        third = OutlineItem("Third", Destination.fit(pdf.pages[1]))
        pdf.outline.children.extend([first, second, third])

        assert [item.text for item in flatten_outlines(pdf.outline)] == [
            "First",
            "Second",
            "Third",
        ]

        # Introduce a /Next cycle from third back to second
        assert second.indirect_ref is not None
        assert third._raw is not None
        third._raw["Next"] = second.indirect_ref

        # Default behavior breaks safely without infinite recursion
        assert [item.text for item in flatten_outlines(pdf.outline)] == [
            "First",
            "Second",
            "Third",
        ]

        with pytest.raises(ValueError):
            list(flatten_outlines(pdf.outline, raise_on_cycle=True))


def test_outline_item_dest_action() -> None:
    """Tests creation of outline items with a destination, an action, or neither.
    Toggling between destination and action shall clear the opposite key."""

    with PdfDocument.new() as pdf:
        page = Page((595, 842))
        pdf.pages.append(page)

        dest = Destination.fit(page)
        action = URIAction("https://example.com")

        dest_item = OutlineItem("Destination", dest)
        assert dest_item.destination == dest
        assert dest_item.action is None

        act_item = OutlineItem("Action", action)
        assert act_item.action == action
        assert act_item.destination is None

        grouping_item = OutlineItem("Grouping")
        assert grouping_item.action is None
        assert grouping_item.destination is None

        toggle_item = OutlineItem("Toggle", dest)
        toggle_item.action = action
        assert toggle_item.action == action
        assert toggle_item.destination is None

        toggle_item.destination = dest
        assert toggle_item.destination == dest
        assert toggle_item.action is None


def test_read_outlines() -> None:
    """Tests reading an existing outline tree."""
    with PdfDocument("tests/docs/usenix-example-paper.pdf") as pdf:
        assert pdf.outline is not None
        assert len(pdf.outline.children) > 0
        assert pdf.outline.children[0].text == "USENIX Example Paper"


def test_create_and_remove_outline() -> None:
    """Tests creation and removal of an outline tree from a document."""
    out_stream = BytesIO()

    with PdfDocument("tests/docs/wikipedia-xmp.pdf") as pdf:
        pdf.outline = OutlineTree()
        assert pdf.outline is not None
        assert len(pdf.outline.children) == 0
        assert pdf.outline.visible_items == 0

        pdf.outline.children.append(OutlineItem("Chapter 1", Destination.fit(pdf.pages[0])))
        assert pdf.outline.visible_items == 1

        del pdf.outline
        assert pdf.outline is None

        pdf.save(out_stream)

    with PdfDocument(out_stream) as reopened:
        assert reopened.outline is None


def test_outline_linked_list_pointers() -> None:
    """Tests that sibling (Prev/Next) and parent (First/Last) pointers are
    updated accordingly on outline mutations."""

    with PdfDocument("tests/docs/wikipedia-xmp.pdf") as pdf:
        pdf.outline = OutlineTree()

        # appending items
        first = OutlineItem("Data model", Destination.fit(pdf.pages[0]))
        last = OutlineItem("Serialization", Destination.fit(pdf.pages[1]))
        pdf.outline.children.extend([first, last])

        assert len(pdf.outline.children) == 2
        assert pdf.outline.first == first
        assert pdf.outline.last == last
        assert first.previous is None
        assert first.next == last
        assert last.previous == first
        assert last.next is None

        # inserting an item in the middle
        middle = OutlineItem("Middle", Destination.fit(pdf.pages[0]))
        pdf.outline.children.insert(1, middle)
        assert list(pdf.outline.children) == [first, middle, last]
        assert first.next == middle
        assert middle.previous == first
        assert middle.next == last
        assert last.previous == middle

        # popping an item in the middle
        assert pdf.outline.children.pop(1) == middle
        assert first.next == last
        assert last.previous == first

        # popping an item from the front
        assert pdf.outline.children.pop(0) == first
        assert pdf.outline.first == last
        assert last.previous is None

        # popping an item from the back
        assert pdf.outline.children.pop() == last
        assert len(pdf.outline.children) == 0
        assert pdf.outline.first is None
        assert pdf.outline.last is None


def test_unattached_outline_subtree_flushes_on_attach() -> None:
    """Tests that a unattached subtree is flushed when attached to an
    outline tree."""

    with PdfDocument("tests/docs/wikipedia-xmp.pdf") as pdf:
        root = OutlineItem("Part 1")
        child_a = OutlineItem("Section 1.1", Destination.fit(pdf.pages[0]))
        child_b = OutlineItem("Section 1.2", Destination.fit(pdf.pages[1]))
        grandchild = OutlineItem("Detail 1.2.1", Destination.fit(pdf.pages[1]))

        child_b.children.append(grandchild)
        root.children.extend([child_a, child_b])

        assert root.indirect_ref is None
        assert len(root.children) == 2
        assert len(child_b.children) == 1

        tree = OutlineTree()
        tree.children.append(root)
        pdf.outline = tree

        assert pdf.outline is not None
        assert pdf.outline.indirect_ref is not None
        assert root.indirect_ref is not None
        assert child_a.indirect_ref is not None
        assert child_b.indirect_ref is not None
        assert grandchild.indirect_ref is not None
        assert pdf.outline.visible_items == 4
        assert root.visible_items == 3
        assert child_b.visible_items == 1


def test_open_close_outline_and_roundtrip() -> None:
    """Tests opening/closing outline items and round-trip persistence."""

    out_stream = BytesIO()
    with PdfDocument("tests/docs/wikipedia-xmp.pdf") as pdf:
        pdf.outline = OutlineTree()
        metadata = OutlineItem(
            "Extensible Metadata Platform",
            Destination.fit_horizontal(pdf.pages[0], -1),
        )
        support = OutlineItem(
            "Support and acceptance",
            Destination.fit_horizontal(pdf.pages[2], 180),
        )
        support.children.extend(
            [
                OutlineItem("XMP Toolkit", Destination.fit_horizontal(pdf.pages[2], 120)),
                OutlineItem("Licensing", Destination.fit_horizontal(pdf.pages[4], 180)),
            ]
        )
        metadata.children.append(support)
        pdf.outline.children.append(metadata)

        assert support.visible_items == 2
        assert pdf.outline.visible_items == 4

        support.close()
        assert support.visible_items == -2
        assert pdf.outline.visible_items == 2

        support.open()
        assert support.visible_items == 2
        assert pdf.outline.visible_items == 4

        pdf.save(out_stream)

    with PdfDocument(out_stream) as reopened:
        assert reopened.outline is not None
        assert len(reopened.outline.children) == 1

        reopened_meta = reopened.outline.children[0]
        assert reopened_meta.text == "Extensible Metadata Platform"
        assert len(reopened_meta.children) == 1
        assert reopened_meta.children[0].text == "Support and acceptance"
        assert len(reopened_meta.children[0].children) == 2
