from __future__ import annotations

from collections import UserDict, UserList
from collections.abc import Iterable, Mapping
from typing import SupportsIndex, cast, overload

from typing_extensions import TypeVar

from pdfnaut.cos.objects._tracking import Trackable, _TrackedDict, _TrackedList

from ...exceptions import PdfResolutionError
from .base import PdfObject, PdfReference

DictKey = TypeVar("DictKey", default=str, infer_variance=True)
DictVal = TypeVar("DictVal", default=PdfObject, infer_variance=True)


class PdfDictionary(UserDict[DictKey, DictVal], Trackable):
    """An associative table containing pairs of objects or entries where each entry is
    composed of a key which is a name object and a value which is any PDF object
    (see ISO 32000-2:2020 § 7.3.7 "Dictionary objects").

    :class:`PdfDictionary` is effectively a Python dictionary. Its keys are strings and
    its values are any PDF object. The main difference from a typical dictionary is that
    PdfDictionary automatically resolves references on key access.

    The underlying data in unresolved form is stored in :attr:`.PdfDictionary.data`.
    """

    def __init__(self, data: Mapping[DictKey, DictVal] | None = None, /, **kwargs: DictVal) -> None:
        UserDict.__init__(self, data, **kwargs)
        Trackable.__init__(self)

        self.data = _TrackedDict(self, self.data)

    def __getitem__(self, key: DictKey) -> DictVal:
        item = self.data[key]
        if isinstance(item, PdfReference):
            try:
                return cast(DictVal, item.get())
            except PdfResolutionError:
                pass

        return cast(DictVal, item)

    def __setitem__(self, key: DictKey, value: DictVal) -> None:
        self.data[key] = cast(DictVal, value)


ArrVal = TypeVar("ArrVal", default=PdfObject)


class PdfArray(UserList[ArrVal], Trackable):
    """A heterogeneous collection of sequentially arranged items (see ISO 32000-2:2020
    § 7.3.6 "Array objects").

    :class:`PdfArray` is effectively a Python list. The main difference from a typical list
    is that PdfArray automatically resolves references when indexing.

    The underlying data in unresolved form is stored in :attr:`.PdfArray.data`.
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
