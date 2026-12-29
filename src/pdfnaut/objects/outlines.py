from __future__ import annotations

import sys
from collections.abc import Generator, Iterable, Iterator, MutableSequence
from enum import IntFlag
from typing import Any, cast, overload

from typing_extensions import Self

from pdfnaut.common.dictmodels import IndirectModel, dictmodel, field
from pdfnaut.cos.objects.base import PdfName, PdfReference
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary
from pdfnaut.cos.reader import PdfReader
from pdfnaut.objects.actions import Action, action_into
from pdfnaut.objects.destinations import Destination, DestType, NamedDestination

_ITEM_ONLY_KEYS = ("Title", "Parent", "Prev", "Next", "Dest", "A", "SE", "C", "F")
_TREE_KEYS = ("First", "Last", "Count")


def _count_or_zero(mapping: PdfDictionary) -> int:
    return cast(int, mapping.get("Count", 0))


def is_outline_tree(item: PdfDictionary) -> bool:
    """Reports whether a dictionary ``item`` is an outline tree."""
    type_ = item.get("Type")
    if type_ == PdfName(b"Outlines"):
        return True

    if any(key in item for key in _ITEM_ONLY_KEYS):
        return False

    return any(key in item for key in _TREE_KEYS)


def get_visible_items_in_outline(item: _Outline) -> int:
    """Returns the number of visible descendant outline items within ``item``."""
    count = len(item.children)
    for child in item.children:
        if child.visible_items >= 0:
            count += get_visible_items_in_outline(child)

    return count


def _recalculate_counts(outline: _Outline) -> int:
    """Recomputes visible item counts bottom-up and returns visible count under ``outline``."""
    visible_here = 0

    for child in outline.children:
        child_visible = _recalculate_counts(child)
        visible_here += 1

        if child.first is not None:
            is_open = _count_or_zero(child._raw) >= 0
            child._raw["Count"] = child_visible if is_open else -child_visible
            if is_open:
                visible_here += child_visible
        else:
            child._raw["Count"] = 0

    if isinstance(outline, OutlineTree):
        outline._raw["Count"] = visible_here

    return visible_here


def update_ancestor_count_in_outline(item: _Outline) -> None:
    """Recalculates the visible item count for ``item`` and reflects it in ancestors."""
    new_count = get_visible_items_in_outline(item)
    current_count = _count_or_zero(item._raw)
    item._raw["Count"] = -new_count if current_count < 0 else new_count

    if isinstance(item, OutlineItem) and item.parent is not None:
        update_ancestor_count_in_outline(item.parent)
    elif isinstance(item, OutlineTree):
        _recalculate_counts(item)


def _set_subtree_open(item: OutlineItem, is_open: bool) -> None:
    for child in item.children:
        _set_subtree_open(child, is_open)

    if item.first is not None:
        descendant_count = get_visible_items_in_outline(item)
        item._raw["Count"] = descendant_count if is_open else -descendant_count


def flatten_outlines(item: _Outline, *, raise_on_cycle: bool = False) -> Generator[OutlineItem]:
    """Yields the immediate children of ``item``.

    ``raise_on_cycle`` determines whether to raise :exc:`ValueError` when a
    cycle is detected. By default, it is ``False``, meaning that the function
    breaks out of the cycle without raising.
    """
    if isinstance(item, OutlineTree) and item.indirect_ref is None and item.first is None:
        return

    seen: set[tuple[str, object]] = set()
    current = item.first

    while current is not None:
        key = _outline_key(current)
        if key in seen:
            if raise_on_cycle:
                raise ValueError(f"cycle detected in outline sibling chain at {key!r}")
            break

        seen.add(key)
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
    if not isinstance(item, PdfDictionary):
        return

    item_ref = cast(PdfReference, outline._raw.data.get(key))
    return OutlineItem.from_dict(item, pdf=outline.pdf, indirect_ref=item_ref)


def _require_indirect_ref(item: OutlineItem) -> PdfReference:
    if item.indirect_ref is None:
        raise ValueError("outline item has no indirect reference")
    return item.indirect_ref


def _outline_key(item: OutlineItem) -> tuple[str, object]:
    if item.indirect_ref is not None:
        return ("ref", item.indirect_ref)
    return ("id", id(item._raw))


@dictmodel
class OutlineItem(IndirectModel):
    """An outline item within the outline tree.

    See ISO 32000-2:2020 Table 151 "Entries in an outline item dictionary"
    for details.
    """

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
        action_or_dest: DestType | Action | None = None,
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
        elif action_or_dest is not None:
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
        - If the outline item is open, the number of visible descendant outline items.
        - If the outline item is closed, a negative number representing the number of
          descendants that would be visible if the item were opened.
        - If the outline item has no children, zero.
        """
        return _count_or_zero(self._raw)

    @property
    def parent(self) -> OutlineItem | OutlineTree | None:
        """The parent of this outline item."""
        parent_dict = cast(PdfDictionary | None, self._raw.get("Parent"))
        if parent_dict is None:
            return None

        parent_ref = cast(PdfReference | None, self._raw.data.get("Parent"))

        if is_outline_tree(parent_dict):
            if self.pdf is None:
                raise ValueError(
                    "outline item is part of a document outline tree "
                    "but no document is attached to this item."
                )
            return OutlineTree(self.pdf, parent_dict, parent_ref)

        return OutlineItem.from_dict(parent_dict, pdf=self.pdf, indirect_ref=parent_ref)

    @property
    def destination(self) -> DestType | None:
        """The destination that shall be displayed when the item is activated, either
        a named destination (a name or byte string) or an explicit destination
        (a :class:`Destination` object)."""
        dest = self._raw.get("Dest")
        if dest is None:
            return

        if isinstance(dest, PdfArray):
            return Destination(dest)

        return cast(NamedDestination, dest)

    @destination.setter
    def destination(self, dest: DestType | None = None) -> None:
        if dest is None:
            self._raw.pop("Dest", None)
        else:
            self._raw.pop("A", None)
            self._raw["Dest"] = PdfArray(dest.data) if isinstance(dest, Destination) else dest

    @property
    def action(self) -> Action | None:
        """The action that shall be triggered when the item is activated."""
        act = self._raw.get("A")
        if act is None:
            return
        return action_into(cast(PdfDictionary, act))

    @action.setter
    def action(self, act: Action | None) -> None:
        if act is None:
            self._raw.pop("A", None)
        else:
            self._raw.pop("Dest", None)
            self._raw["A"] = act._raw

    @property
    def children(self) -> OutlineList:
        """The immediate children of the outline item."""
        if self._cached_items is None:
            self._cached_items = OutlineList(self.pdf, self)

        return self._cached_items

    def open(self) -> None:
        """If the item has children, opens the outline item and displays its
        immediate children (and its descendants if they are also visible)."""
        if self.first is None:
            return

        self._raw["Count"] = get_visible_items_in_outline(self)
        update_ancestor_count_in_outline(self)

    def close(self) -> None:
        """If the item has children, closes the outline item and hides its immediate children."""
        if self.first is None:
            return

        self._raw["Count"] = -get_visible_items_in_outline(self)
        update_ancestor_count_in_outline(self)


class OutlineTree(IndirectModel):
    """The document outline tree containing a hierarchy of outline items.

    See ISO 32000-2:2020 § 12.3.3 "Document outline" for details.
    """

    def __init__(
        self,
        pdf: PdfReader | None = None,
        tree: PdfDictionary | None = None,
        tree_ref: PdfReference | None = None,
    ) -> None:
        super().__init__()

        self.pdf = pdf
        self.indirect_ref = tree_ref
        self._raw = tree if tree is not None else PdfDictionary(Type=PdfName(b"Outlines"))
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
        return _count_or_zero(self._raw)

    @property
    def children(self) -> OutlineList:
        """The immediate children of the outline tree."""
        if self._cached_items is None:
            self._cached_items = OutlineList(self.pdf, self)

        return self._cached_items

    def open(self) -> None:
        """If the item has children, opens all outline items within the tree."""
        for child in self.children:
            _set_subtree_open(child, True)
        _recalculate_counts(self)

    def close(self) -> None:
        """If the item has children, closes all outline items within the tree."""
        for child in self.children:
            _set_subtree_open(child, False)
        _recalculate_counts(self)

    def attach_to_pdf(self, pdf: PdfReader, tree_ref: PdfReference | None = None) -> None:
        """Attaches an unattached or pre-populated tree to ``pdf`` and flushes children."""
        buffered_items = list(self._cached_items) if self._cached_items is not None else []

        self.pdf = pdf
        self._raw["Type"] = PdfName(b"Outlines")

        if self.indirect_ref is None:
            self.indirect_ref = tree_ref if tree_ref is not None else pdf.objects.add(self._raw)
        elif tree_ref is not None:
            self.indirect_ref = tree_ref

        self._cached_items = OutlineList(parent=self, pdf=pdf)

        for item in buffered_items:
            self._cached_items.append(item)

        self._cached_items.attach_to_pdf(pdf)


class OutlineList(MutableSequence[OutlineItem]):
    """Mutable sequence of immediate children for an :class:`OutlineTree`
    or :class:`OutlineItem`."""

    def __init__(self, pdf: PdfReader | None, parent: OutlineItem | OutlineTree) -> None:
        super().__init__()

        self._pdf = pdf
        self._parent = parent
        self._version = 0
        self._cached_version = 0
        self._pending_items: list[OutlineItem] = []

        self._parent._raw._add_observer(self._bump_version)
        self._cached_items: list[OutlineItem] = []
        if self._pdf is not None:
            self._cached_items = self._rebuild()

    def _bump_version(self) -> None:
        self._version += 1

    def _watch_item(self, item: OutlineItem) -> None:
        if isinstance(item._raw, PdfDictionary):
            item._raw._add_observer(self._bump_version)

    def _rebuild(self) -> list[OutlineItem]:
        old = {_outline_key(item): item for item in self._cached_items}
        items: list[OutlineItem] = []
        for item in flatten_outlines(self._parent):
            self._watch_item(item)
            items.append(old.get(_outline_key(item), item))
        return items

    def _get_cached_items(self) -> list[OutlineItem]:
        if self._pdf is None:
            return self._pending_items

        if self._cached_version != self._version:
            self._cached_items = self._rebuild()
            self._cached_version = self._version

        return self._cached_items

    def _ensure_tree_attached(self) -> None:
        if self._pdf is None:
            raise ValueError("outline list must be attached to a PDF document")

        if isinstance(self._parent, OutlineTree) and self._parent.indirect_ref is None:
            tree_ref = self._pdf.objects.add(self._parent._raw)
            self._parent.indirect_ref = tree_ref
            catalog = cast(PdfDictionary, self._pdf.trailer["Root"])
            catalog["Outlines"] = tree_ref

    def _remove_from_any_pending(self, value: OutlineItem) -> None:
        for candidate in (value._cached_items, self._parent._cached_items):
            if candidate is not None and value in candidate._pending_items:
                candidate._pending_items.remove(value)

    def _detach_item(self, item: OutlineItem) -> None:
        if self._pdf is None:
            if item in self._pending_items:
                self._pending_items.remove(item)
            return

        parent_raw = item._raw.get("Parent")
        prev_raw = item._raw.get("Prev")
        next_raw = item._raw.get("Next")

        parent_dict = parent_raw if isinstance(parent_raw, PdfDictionary) else None
        prev_dict = prev_raw if isinstance(prev_raw, PdfDictionary) else None
        next_dict = next_raw if isinstance(next_raw, PdfDictionary) else None

        if prev_dict is not None:
            if next_dict is not None:
                prev_dict.data["Next"] = item._raw.data.get("Next")
            else:
                prev_dict.pop("Next", None)
                if parent_dict is not None and "Last" in parent_dict:
                    parent_dict.data["Last"] = item._raw.data.get("Prev")

        if next_dict is not None:
            if prev_dict is not None:
                next_dict.data["Prev"] = item._raw.data.get("Prev")
            else:
                next_dict.pop("Prev", None)
                if parent_dict is not None and "First" in parent_dict:
                    parent_dict.data["First"] = item._raw.data.get("Next")

        if prev_dict is None and next_dict is None and parent_dict is not None:
            parent_dict.pop("First", None)
            parent_dict.pop("Last", None)

        item._raw.pop("Parent", None)
        item._raw.pop("Prev", None)
        item._raw.pop("Next", None)

    def _prepare_for_attach(self, value: OutlineItem) -> bool:
        """Prepares ``value`` for attachment.

        Returns ``True`` if materialized in ``self._pdf``, or ``False`` if
        buffered in ``self._pending_items`` while ``self._pdf`` is ``None``.
        """
        if value.pdf is not None and value.indirect_ref is None:
            raise ValueError("outline item belongs to a document but has no indirect reference")

        if self._pdf is None:
            if value.pdf is not None:
                raise ValueError(
                    "cannot attach an item already bound to a PDF document to an unattached list"
                )
            self._remove_from_any_pending(value)
            return False

        if value.pdf is not None and value.pdf is not self._pdf:
            raise ValueError("outline item belongs to a different PDF document")

        if any(k in value._raw for k in ("Parent", "Prev", "Next")):
            self._detach_item(value)

        if value.indirect_ref is None or value.indirect_ref.object_number not in self._pdf.objects:
            value.indirect_ref = self._pdf.objects.add(value._raw)
        if value.pdf is None:
            value.pdf = self._pdf

        self._ensure_tree_attached()
        return True

    def _link_item(
        self,
        item: OutlineItem,
        *,
        prev_item: OutlineItem | None = None,
        next_item: OutlineItem | None = None,
    ) -> None:
        item_ref = _require_indirect_ref(item)
        parent_ref = (
            self._parent.indirect_ref
            if isinstance(self._parent, OutlineTree)
            else _require_indirect_ref(self._parent)
        )
        item._raw.data["Parent"] = parent_ref

        if prev_item is not None:
            prev_item._raw.data["Next"] = item_ref
            item._raw.data["Prev"] = _require_indirect_ref(prev_item)
        else:
            item._raw.pop("Prev", None)
            self._parent._raw.data["First"] = item_ref

        if next_item is not None:
            next_item._raw.data["Prev"] = item_ref
            item._raw.data["Next"] = _require_indirect_ref(next_item)
        else:
            item._raw.pop("Next", None)
            self._parent._raw.data["Last"] = item_ref

    def attach_to_pdf(self, pdf: PdfReader) -> None:
        """Attaches buffered or existing children of this list to ``pdf``."""
        self._pdf = pdf

        if isinstance(self._parent, OutlineItem):
            if self._parent.pdf is None:
                self._parent.pdf = pdf

            if self._parent.indirect_ref is None:
                self._parent.indirect_ref = pdf.objects.add(self._parent._raw)

        # 1. Materialize items that were buffered while unattached (pdf is None)
        pending = list(self._pending_items)
        self._pending_items.clear()
        for child in pending:
            self.append(child)
            if child._cached_items is not None:
                child._cached_items.attach_to_pdf(pdf)

        # 2. If items were already linked (e.g., from another tree/document), bind & re-link them
        existing = self._rebuild() if not pending else list(self._cached_items)
        self._cached_items = []
        self._cached_version = self._version

        for idx, child in enumerate(existing):
            if child.pdf is not None and child.pdf is not pdf:
                raise ValueError("outline item belongs to a different PDF document")

            if child.indirect_ref is None:
                child.indirect_ref = pdf.objects.add(child._raw)
            child.pdf = pdf

            prev_item = existing[idx - 1] if idx > 0 else None
            next_item = existing[idx + 1] if idx + 1 < len(existing) else None
            self._link_item(child, prev_item=prev_item, next_item=next_item)
            self._watch_item(child)
            self._cached_items.append(child)

            if child._cached_items is not None:
                child._cached_items.attach_to_pdf(pdf)

        update_ancestor_count_in_outline(self._parent)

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
        if not isinstance(value, OutlineItem):
            raise TypeError(f"expected OutlineItem, got {type(value).__name__}")

        items = self._get_cached_items()
        if isinstance(index, int):
            target = items[index]
            if target is value:
                return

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
        attached = self._prepare_for_attach(value)
        norm_index = self._norm_idx_of(index)

        if not attached:
            self._pending_items.insert(norm_index, value)
            return

        items = self._get_cached_items()
        if not items:
            self._link_item(value)
            self._cached_items.append(value)
        elif norm_index == 0:
            self._link_item(value, next_item=items[0])
            self._cached_items.insert(0, value)
        elif norm_index >= len(items):
            self._link_item(value, prev_item=items[-1])
            self._cached_items.append(value)
        else:
            self._link_item(value, prev_item=items[norm_index - 1], next_item=items[norm_index])
            self._cached_items.insert(norm_index, value)

        self._watch_item(value)
        if value._cached_items is not None and self._pdf is not None:
            value._cached_items.attach_to_pdf(self._pdf)
        update_ancestor_count_in_outline(self._parent)

    def index(self, value: Any, start: int = 0, stop: int = sys.maxsize) -> int:
        return self._get_cached_items().index(value, start, stop)

    def count(self, value: Any) -> int:
        return self._get_cached_items().count(value)

    def append(self, value: OutlineItem) -> None:
        attached = self._prepare_for_attach(value)
        if not attached:
            self._pending_items.append(value)
            return

        items = self._get_cached_items()
        prev_item = items[-1] if items else None
        self._link_item(value, prev_item=prev_item)
        self._watch_item(value)
        self._cached_items.append(value)
        if value._cached_items is not None and self._pdf is not None:
            value._cached_items.attach_to_pdf(self._pdf)
        update_ancestor_count_in_outline(self._parent)

    def clear(self) -> None:
        items = (
            list(self._get_cached_items())
            if self._cached_items is not None or self._parent.pdf is not None
            else []
        )
        for item in items:
            item._raw.pop("Parent", None)
            item._raw.pop("Prev", None)
            item._raw.pop("Next", None)

        if self._cached_items is not None:
            self._cached_items.clear()

        # Clear First/Last pointers on the parent container if present
        parent_item = self._parent._raw
        parent_item.pop("First", None)
        parent_item.pop("Last", None)

        # Only recompute ancestor counts for nested OutlineItem lists
        if not isinstance(self._parent, OutlineTree):
            update_ancestor_count_in_outline(self._parent)
        elif parent_item is not None and "Count" in parent_item:
            parent_item["Count"] = 0

    def reverse(self) -> None:
        raise NotImplementedError

    def extend(self, values: Iterable[OutlineItem]) -> None:
        for value in values:
            self.append(value)

    def pop(self, index: int = -1) -> OutlineItem:
        items = self._get_cached_items()
        if not items:
            raise IndexError("pop from empty outline list")

        norm_index = index if index >= 0 else len(items) + index
        if norm_index < 0 or norm_index >= len(items):
            raise IndexError("outline list index out of range")

        if self._pdf is None:
            return self._pending_items.pop(norm_index)

        item = items[norm_index]
        self._detach_item(item)
        self._cached_items.pop(norm_index)
        update_ancestor_count_in_outline(self._parent)

        if item.indirect_ref is not None:
            self._pdf.objects.delete(item.indirect_ref.object_number)
            item.indirect_ref = None

        return item

    def remove(self, value: OutlineItem) -> None:
        self.pop(self.index(value))

    def _norm_idx_of(self, index: int) -> int:
        if index >= 0:
            return min(index, len(self))
        return max(0, len(self) + index)


_Outline = OutlineItem | OutlineTree
