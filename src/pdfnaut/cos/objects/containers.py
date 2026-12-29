from __future__ import annotations

from collections import UserDict, UserList
from collections.abc import Iterable, Iterator, Mapping
from typing import SupportsIndex, cast, overload

from typing_extensions import TypeVar

from pdfnaut.cos.objects._tracking import Trackable, _TrackedDict, _TrackedList

from ...exceptions import PdfResolutionError
from .base import PdfObject, PdfReference, is_null_like

DictKey = TypeVar("DictKey", default=str, infer_variance=True)
DictVal = TypeVar("DictVal", default=PdfObject, infer_variance=True)


class PdfDictionary(UserDict[DictKey, DictVal], Trackable):
    """An associative table of key-value entries mapping keys to PDF objects
    (see ISO 32000-2:2020 § 7.3.7 "Dictionary objects").

    :class:`PdfDictionary` behaves like a mutable mapping that automatically
    resolves :class:`PdfReference` values on lookup, membership checks, and
    iteration. If resolving a reference raises :class:`PdfResolutionError`, the
    unresolved reference is returned instead.

    Entries whose resolved value is null-like are treated as absent: indexing
    or deleting them raises :exc:`KeyError`, and they are excluded from
    ``__contains__``, ``__iter__``, ``__len__``, and mapping views.
    ``__repr__`` formats present (non-null) keys with their unresolved
    values from :attr:`data`.

    Underlying entries are stored in unresolved form in :attr:`data` (wrapped to
    support :class:`Trackable` change tracking).
    """

    def __init__(self, data: Mapping[DictKey, DictVal] | None = None, /, **kwargs: DictVal) -> None:
        UserDict.__init__(self, data, **kwargs)
        Trackable.__init__(self)

        self.data = _TrackedDict(self, self.data)

    def _resolve(self, key: DictKey) -> PdfObject:
        item = self.data[key]
        if isinstance(item, PdfReference):
            try:
                return item.get()
            except PdfResolutionError:
                return item

        return cast(PdfObject, item)

    def __getitem__(self, key: DictKey) -> DictVal:
        resolved = self._resolve(key)
        if is_null_like(resolved):
            raise KeyError(key)

        return cast(DictVal, resolved)

    def __setitem__(self, key: DictKey, value: DictVal) -> None:
        self.data[key] = cast(DictVal, value)

    def __delitem__(self, key: DictKey) -> None:
        if key not in self:
            raise KeyError(key)

        del self.data[key]

    def __contains__(self, key: object) -> bool:
        if key not in self.data:
            return False

        return not is_null_like(self._resolve(cast(DictKey, key)))

    def __iter__(self) -> Iterator[DictKey]:
        for key in self.data:
            if not is_null_like(self._resolve(key)):
                yield key

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def __repr__(self) -> str:
        return repr({key: self.data[key] for key in self})


ArrVal = TypeVar("ArrVal", default=PdfObject)


class PdfArray(UserList[ArrVal], Trackable):
    """A heterogeneous sequence of PDF objects indexed by integer position
    (see ISO 32000-2:2020 § 7.3.6 "Array objects").

    :class:`PdfArray` behaves like a mutable sequence that automatically resolves
    :class:`PdfReference` items on integer indexing. If resolving a reference
    raises :class:`PdfResolutionError`, the unresolved reference is returned.
    Slicing returns a new :class:`PdfArray` from the underlying items without
    dereferencing them.

    Underlying items are stored in unresolved form in :attr:`data` (wrapped to
    support :class:`Trackable` change tracking).
    """

    def __init__(self, initlist: Iterable[ArrVal] | None = None, /) -> None:
        UserList.__init__(self, initlist)
        Trackable.__init__(self)

        self.data = _TrackedList(self, self.data)

    @overload
    def __getitem__(self, i: SupportsIndex) -> ArrVal: ...

    @overload
    def __getitem__(self, i: slice) -> PdfArray[ArrVal]: ...

    def __getitem__(self, i: SupportsIndex | slice) -> ArrVal | PdfArray[ArrVal]:
        item = self.data[i]
        if isinstance(i, slice):
            return PdfArray(cast(list[ArrVal], item))

        if isinstance(item, PdfReference):
            try:
                return cast(ArrVal, item.get())
            except PdfResolutionError:
                pass

        return cast(ArrVal, item)
