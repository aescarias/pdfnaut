from __future__ import annotations

import sys
from collections.abc import Generator, Iterable, Iterator, MutableSequence
from enum import IntFlag
from typing import Any, cast, overload

from typing_extensions import Self

from pdfnaut.common._utils import ensure
from pdfnaut.common.dictmodels import IndirectModel, dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference, is_null_like
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary
from pdfnaut.cos.reader import PdfReader
from pdfnaut.objects.actions import Action, action_into
from pdfnaut.objects.destinations import Destination, DestType, NamedDestination


def is_outline_tree(item: PdfDictionary) -> bool:
    """Reports whether a dictionary ``item`` is an outline tree."""
    type_ = item.get("Type", PdfName(b""))
    if type_ == PdfName(b"Outlines"):
        return True

    # these keys should only appear in an outline item
    item_keys = ["Title", "Parent", "Prev", "Next", "Dest", "A", "SE", "C", "F"]
    for key in item_keys:
        if key in item:
            return False

    return True


def get_visible_items_in_outline(item: _Outline) -> int:
    """Returns the number of visible items within an outline ``item`` or tree."""
    count = len(item.children)
    for child in item.children:
        if child.visible_items >= 0:
            count += get_visible_items_in_outline(child)

    return count


def update_ancestor_count_in_outline(item: _Outline) -> None:
    """Recalculates the visible item count for the outline ``item``, reflecting
    this count in the ancestors."""
    new_count = get_visible_items_in_outline(item)

    if cast(int, item._raw.get("Count", 0)) < 0:
        item._raw["Count"] = -new_count
    else:
        item._raw["Count"] = new_count

    if isinstance(item, OutlineItem):
        update_ancestor_count_in_outline(item.parent)


def flatten_outlines(item: _Outline) -> Generator[OutlineItem, None, None]:
    """Yields the immediate children of the outline ``item``."""
    current = item.first
    while current is not None:
        yield current
        current = current.next


class OutlineItemFlags(IntFlag):
    """Flags specifying style characteristics for an outline item.

    See ISO 32000-2:2020 Table 152 "Outline item flags" for details.
    """

    NULL = 0
    """No flags."""

    ITALIC = 1 << 0
    """Display the outline item text in italic."""

    BOLD = 1 << 1
    """Display the outline item text in bold."""


def _get_outline_item_from_key(outline: _Outline, key: str) -> OutlineItem | None:
    item = outline._raw.get(key)
    if is_null_like(item):
        return

    item = cast(PdfDictionary, item)
    item_ref = cast(PdfReference, outline._raw.data[key])

    return OutlineItem.from_dict(item, pdf=outline.pdf, indirect_ref=item_ref)


def _require_indirect_ref(item: OutlineItem) -> PdfReference:
    if item.indirect_ref is None:
        raise ValueError("outline item has no indirect reference")

    return item.indirect_ref


def _get_parent_dictionary(item: OutlineItem) -> PdfDictionary:
    return ensure(item._raw["Parent"], PdfDictionary)


@dictmodel
class OutlineItem(IndirectModel):
    """An outline item within the outline tree.

    See ISO 32000-2:2020 "Table 151 - Entries in an outline item dictionary"
    for details."""

    text: str = field("Title")
    """The display text for this outline item."""

    color: list[float] = field(
        "C", default_factory=lambda: [0, 0, 0], encoder=PdfArray, decoder=list
    )
    """The color used for the outline item, as an array of RGB color
    components in the range 0.0 to 1.0."""

    flags: OutlineItemFlags = field("F", default=OutlineItemFlags.NULL)
    """Flags describing characteristics of the outline item text."""

    @classmethod
    def from_dict(
        cls,
        mapping: PdfDictionary,
        *,
        pdf: PdfReader | None = None,
        indirect_ref: PdfReference | None = None,
    ) -> Self:
        item = cls.__new__(cls)
        IndirectModel.__init__(item)

        item._raw = mapping
        item.pdf = pdf
        item.indirect_ref = indirect_ref
        item._cached_items = None

        return item

    def __init__(
        self,
        text: str,
        action_or_dest: DestType | Action,
        *,
        flags: OutlineItemFlags = OutlineItemFlags.NULL,
        color: list[float] | None = None,
        pdf: PdfReader | None = None,
        indirect_ref: PdfReference | None = None,
    ) -> None:
        super().__init__()

        self.indirect_ref = indirect_ref
        self.pdf = pdf

        self.text = text
        self.flags = flags

        if color is not None:
            self.color = color

        if isinstance(action_or_dest, Action):
            self.action = action_or_dest
        else:
            self.destination = action_or_dest

        self._cached_items: OutlineList | None = None

    @property
    def first(self) -> OutlineItem | None:
        """The first child item of the outline if any."""
        return _get_outline_item_from_key(self, "First")

    @property
    def last(self) -> OutlineItem | None:
        """The last child item of the outline if any."""
        return _get_outline_item_from_key(self, "Last")

    @property
    def previous(self) -> OutlineItem | None:
        """The previous item at the current outline level if any."""
        return _get_outline_item_from_key(self, "Prev")

    @property
    def next(self) -> OutlineItem | None:
        """The next item at the current outline level if any."""
        return _get_outline_item_from_key(self, "Next")

    @property
    def visible_items(self) -> int:
        """
        - If the outline item is open, the number of visible descendent outline items.
        - If the outline item is closed, a negative number representing the number of
          descendants that would be visible if the item were opened.
        - If the outline item has no children, zero.
        """
        return cast(int, self._raw.get("Count", 0))

    @property
    def parent(self) -> OutlineItem | OutlineTree:
        """The parent of this outline item."""
        parent = cast(PdfDictionary, self._raw["Parent"])
        parent_ref = cast(PdfReference, self._raw.data["Parent"])

        if is_outline_tree(parent):
            if self.pdf is None:
                raise ValueError(
                    "outline item is part of a document outline tree "
                    "but no document is attached to this item."
                )

            return OutlineTree(self.pdf, parent, parent_ref)

        return OutlineItem.from_dict(parent, pdf=self.pdf, indirect_ref=parent_ref)

    @property
    def destination(self) -> DestType | None:
        """The destination that shall be displayed when the item is activated, either
        a named destination (a name or byte string) or an explicit destination
        (a :class:`Destination` object)."""

        dest = self._raw.get("Dest")
        if is_null_like(dest):
            return

        if isinstance(dest, PdfArray):
            return Destination(dest)

        return cast(NamedDestination, dest)

    @destination.setter
    def destination(self, dest: DestType | None = None) -> None:
        if dest is None:
            self._raw.pop("Dest", None)
        elif isinstance(dest, Destination):
            self._raw["Dest"] = PdfArray(dest.data)
        else:
            self._raw["Dest"] = dest

    @property
    def action(self) -> Action | None:
        """The action that shall be triggered when the item is activated."""
        act = self._raw.get("A")
        if is_null_like(act):
            return

        act = cast(PdfDictionary, act)
        return action_into(act)

    @action.setter
    def action(self, act: Action | None) -> None:
        if act is None:
            self._raw.pop("A", None)
        else:
            self._raw["A"] = act._raw

    @property
    def children(self) -> OutlineList:
        """The immediate children of the outline item."""
        if not self._cached_items:
            if self.pdf is None:
                raise ValueError(
                    "cannot resolve children because no document is attached to this item."
                )

            self._cached_items = OutlineList(self.pdf, self)

        return self._cached_items

    def open(self) -> None:
        """If the item has children, opens the outline item and displays the immediate
        children (and its descendants if they are also visible)."""
        if not self.visible_items:
            return

        self._raw["Count"] = get_visible_items_in_outline(self)
        update_ancestor_count_in_outline(self)

    def close(self) -> None:
        """If the item has children, closes the outline item and hides the immediate children."""
        if not self.visible_items:
            return

        self._raw["Count"] = -get_visible_items_in_outline(self)
        update_ancestor_count_in_outline(self)


class OutlineTree(IndirectModel):
    """The document outline tree containing a hierarchy of outline items that allow
    navigating throughout the document.

    See ISO 32000-2:2020 § 12.3.3 "Document outline" for details.

    .. warning::
        This class is not designed to be constructed by a user.
    """

    def __init__(
        self,
        pdf: PdfReader,
        tree: PdfDictionary,
        tree_ref: PdfReference | None = None,
    ) -> None:
        super().__init__()

        self.pdf = pdf
        self.indirect_ref = tree_ref

        self._raw = tree
        self._cached_items: OutlineList | None = None

    @property
    def first(self) -> OutlineItem | None:
        """The first outline item in the tree."""
        return _get_outline_item_from_key(self, "First")

    @property
    def last(self) -> OutlineItem | None:
        """The last outline item in the tree."""
        return _get_outline_item_from_key(self, "Last")

    @property
    def visible_items(self) -> int:
        """The total number of visible outline items at all levels of the tree."""
        return cast(int, self._raw.get("Count", 0))

    @property
    def children(self) -> OutlineList:
        """The immediate children of the outline tree."""
        if not self._cached_items:
            if self.pdf is None:
                raise ValueError(
                    "cannot resolve children because no document is attached to this tree."
                )

            self._cached_items = OutlineList(self.pdf, self)

        return self._cached_items

    def open(self) -> None:
        """If the item has children, opens all outline items within the tree."""
        for item in self.children:
            item.open()

    def close(self) -> None:
        """If the item has children, closes all outline items within the tree."""
        for item in self.children:
            item.close()


def _outline_key(item: OutlineItem) -> tuple[str, object]:
    if item.indirect_ref is not None:
        return ("ref", item.indirect_ref)
    return ("id", id(item._raw))


class OutlineList(MutableSequence[OutlineItem]):
    """The outline list representing the children of an outline tree or item.

    .. warning::
        This class is not designed to be constructed by a user. Using the outline
        list should be done via :class:`OutlineTree` and :class:`OutlineItem`.
    """

    def __init__(
        self,
        pdf: PdfReader,
        parent: OutlineItem | OutlineTree,
    ) -> None:
        super().__init__()

        self._pdf = pdf
        self._parent = parent
        self._version = 0
        self._cached_version = 0

        self._parent._raw._add_observer(self._bump_version)
        self._cached_items: list[OutlineItem] = []
        self._cached_items = self._rebuild()

    def _bump_version(self) -> None:
        self._version += 1

    def _watch_item(self, item: OutlineItem) -> None:
        item._raw._add_observer(self._bump_version)

    def _rebuild(self) -> list[OutlineItem]:
        old = {_outline_key(item): item for item in self._cached_items}
        items: list[OutlineItem] = []
        for item in flatten_outlines(self._parent):
            self._watch_item(item)
            items.append(old.get(_outline_key(item), item))
        return items

    def _get_cached_items(self) -> list[OutlineItem]:
        if self._cached_version != self._version:
            self._cached_items = self._rebuild()
            self._cached_version = self._version

        return self._cached_items

    def _ensure_tree_attached(self) -> None:
        if isinstance(self._parent, OutlineTree) and self._parent.indirect_ref is None:
            tree_ref = self._pdf.objects.add(self._parent._raw)
            self._parent.indirect_ref = tree_ref
            catalog = cast(PdfDictionary, self._pdf.trailer["Root"])
            catalog["Outlines"] = tree_ref

    def __repr__(self) -> str:
        return repr(self._get_cached_items())

    def __len__(self) -> int:
        return len(self._get_cached_items())

    def __contains__(self, value: object) -> bool:
        return value in self._get_cached_items()

    def __iter__(self) -> Iterator[OutlineItem]:
        return iter(self._get_cached_items())

    def __reversed__(self) -> Iterator[OutlineItem]:
        return reversed(self._get_cached_items())

    @overload
    def __getitem__(self, index: int) -> OutlineItem: ...

    @overload
    def __getitem__(self, index: slice) -> list[OutlineItem]: ...

    def __getitem__(self, index: int | slice) -> OutlineItem | list[OutlineItem]:
        return self._get_cached_items()[index]

    @overload
    def __setitem__(self, index: int, value: OutlineItem) -> None: ...

    @overload
    def __setitem__(self, index: slice, value: Iterable[OutlineItem]) -> None: ...

    def __setitem__(self, index: int | slice, value: OutlineItem | Iterable[OutlineItem]) -> None:
        if isinstance(index, slice):
            raise NotImplementedError

        assert isinstance(value, OutlineItem)

        self.pop(index)
        self.insert(index, value)

    def __delitem__(self, index: int | slice) -> None:
        if isinstance(index, slice):
            raise NotImplementedError

        self.pop(index)

    def __iadd__(self, _values: Iterable[OutlineItem]) -> Self:
        del _values
        raise NotImplementedError

    def insert(self, index: int, value: OutlineItem) -> None:
        if self._parent.first is None and self._parent.last is None:
            # no items, simply append
            self.append(value)
            return

        if self._pdf is None:
            raise ValueError("outline must be in document")

        if value.pdf is not None and value.indirect_ref is None:
            raise ValueError("outline item belongs to a document but has no indirect reference")

        item_ref = self._pdf.objects.add(it := value._raw)
        if value.pdf is None:
            value.pdf = self._pdf
            value.indirect_ref = item_ref
            value._raw = it

        self._ensure_tree_attached()

        value_ref = _require_indirect_ref(value)
        index = self._pos_idx_of(index)
        items = self._get_cached_items()
        current = items[min(index, len(items) - 1)]
        current_ref = _require_indirect_ref(current)

        if index == len(items):
            current._raw.data["Next"] = value_ref
            value._raw.data["Prev"] = current_ref
            _get_parent_dictionary(current).data["Last"] = value_ref
        elif index == 0:
            value._raw.data["Next"] = current_ref
            current._raw.data["Prev"] = value_ref
            _get_parent_dictionary(current).data["First"] = value_ref
        else:
            prev_item = items[index - 1]
            prev_item._raw.data["Next"] = value_ref
            value._raw.data["Next"] = current_ref
            current._raw.data["Prev"] = value_ref

        if isinstance(p := self._parent, OutlineTree):
            value._raw.data["Parent"] = p.indirect_ref
        else:
            value._raw.data["Parent"] = _require_indirect_ref(p)

        self._watch_item(value)
        self._cached_items.insert(index, value)
        update_ancestor_count_in_outline(self._parent)

    def index(self, value: Any, start: int = 0, stop: int = sys.maxsize) -> int:
        """Returns the index at which outline item ``value`` was first found in the
        range of ``start`` included to ``stop`` excluded."""
        return self._get_cached_items().index(value, start, stop)

    def count(self, value: Any) -> int:
        """Returns the amount of times outline item ``value`` appears in the page list."""
        return self._get_cached_items().count(value)

    def append(self, value: OutlineItem) -> None:
        """Appends an outline item ``value`` to the immediate children of the list."""
        if self._pdf is None:
            raise ValueError("outline list must be in document")

        if value.pdf is not None and value.indirect_ref is None:
            raise ValueError("outline item belongs to a document but has no indirect reference")

        item_ref = self._pdf.objects.add(it := value._raw)
        if value.pdf is None:
            value.pdf = self._pdf
            value.indirect_ref = item_ref
            value._raw = it

        self._ensure_tree_attached()

        value_ref = _require_indirect_ref(value)
        if self._parent.first is None and self._parent.last is None:
            # no top-level items
            self._parent._raw.data["First"] = value_ref
            self._parent._raw.data["Last"] = value_ref
        else:
            # link the new item to the previous last item
            last_ref = ensure(self._parent._raw.data["Last"], PdfReference)
            last_item = ensure(self._parent._raw["Last"], PdfDictionary)
            last_item.data["Next"] = value_ref
            value._raw.data["Prev"] = last_ref
            # set the new last item
            self._parent._raw.data["Last"] = value_ref

        if isinstance(p := self._parent, OutlineTree):
            value._raw.data["Parent"] = p.indirect_ref
        else:
            value._raw.data["Parent"] = _require_indirect_ref(p)

        self._watch_item(value)
        self._cached_items.append(value)
        update_ancestor_count_in_outline(self._parent)

    def clear(self) -> None:
        """Removes all children in the outline item."""
        while self._get_cached_items():
            self.pop()

    def reverse(self) -> None:
        raise NotImplementedError

    def extend(self, values: Iterable[OutlineItem]) -> None:
        """Appends a list of outline items ``values`` to the end of the outline list."""
        for value in values:
            self.append(value)

    def pop(self, index: int = -1) -> OutlineItem:
        """Removes the outline item at ``index`` from the immediate children
        of this outline list.

        Raises:
            IndexError: The outline list is empty or the item is not in the list.

        Returns:
            OutlineItem: The outline item that was popped.
        """
        index = self._pos_idx_of(index)
        items = self._get_cached_items()
        item = items[index]
        parent = _get_parent_dictionary(item)

        if index == len(items) - 1:
            new_last = items[index - 1]
            new_last._raw.pop("Next", None)

            parent.data["Last"] = _require_indirect_ref(new_last)
        elif index == 0:
            new_first = items[index + 1]
            new_first._raw.pop("Prev", None)

            parent.data["First"] = _require_indirect_ref(new_first)
        else:
            next_item = items[index + 1]
            prev_item = items[index - 1]

            prev_item._raw.data["Next"] = _require_indirect_ref(next_item)

        self._cached_items.pop(index)

        if not self._cached_items:
            # pop removed all items
            parent.pop("First", None)
            parent.pop("Last", None)

        update_ancestor_count_in_outline(self._parent)

        if item.indirect_ref is not None:
            self._pdf.objects.delete(item.indirect_ref.object_number)
            item.indirect_ref = None

        item._raw.pop("Parent", None)
        return item

    def remove(self, value: OutlineItem) -> None:
        """Removes the first occurrence of outline item ``value`` in the immediate
        children of this tree.

        Raises:
            IndexError: The outline list is empty or the item is not in the list.
        """
        index = self.index(value)
        self.pop(index)

    def _pos_idx_of(self, index: int) -> int:
        # positive index is within 0 and len(self), both inclusive
        # if index < 0, index = len(self) - abs(index)

        if index >= 0:
            return min(index, len(self))

        return len(self) - abs(index)


_Outline = OutlineItem | OutlineTree
