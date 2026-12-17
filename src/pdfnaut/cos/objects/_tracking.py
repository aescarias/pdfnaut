from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, Protocol, SupportsIndex, overload
from weakref import ref


def _contains_identity(items: Iterable[object], target: object) -> bool:
    """Reports whether any item in ``items`` is the exact same object as ``target``."""
    return any(item is target for item in items)


class Trackable:
    """Mixin for mutable COS containers that provides dirty tracking."""

    def __init__(self) -> None:
        self._parents: dict[int, ref[Trackable]] = {}
        self._observers: set[Callable[[], None]] = set()

    def _add_observer(self, observer: Callable[[], None]) -> None:
        self._observers.add(observer)

    def _remove_observer(self, observer: Callable[[], None]) -> None:
        self._observers.discard(observer)

    def _notify(self, _seen: set[int] | None = None) -> None:
        if _seen is None:
            _seen = set()

        obj_id = id(self)
        if obj_id in _seen:
            return
        _seen.add(obj_id)

        for observer in tuple(self._observers):
            observer()

        for pid, parent_ref in tuple(self._parents.items()):
            parent = parent_ref()
            if parent is not None:
                parent._notify(_seen)
            else:
                self._parents.pop(pid, None)

    def _attach(self, child: object) -> None:
        if isinstance(child, Trackable):
            child._parents[id(self)] = ref(self)

    def _detach(self, child: object) -> None:
        if isinstance(child, Trackable):
            child._parents.pop(id(self), None)


class _TDSupportsKeysAndGetItem(Protocol):
    def keys(self) -> Iterable[Any]: ...
    def __getitem__(self, key: Any, /) -> Any: ...


class _TrackedDict(dict[Any, Any]):
    """A dict that attaches/detaches Trackable children and notifies its owner on mutation."""

    def __init__(self, owner: Trackable, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._owner_ref = ref(owner)
        for value in self.values():
            owner._attach(value)

    def _notify_owner(self) -> Trackable | None:
        owner = self._owner_ref()
        if owner is not None:
            owner._notify()
        return owner

    def _detach_if_unused(self, owner: Trackable | None, value: object) -> None:
        if owner is not None and isinstance(value, Trackable):
            if not _contains_identity(self.values(), value):
                owner._detach(value)

    def __setitem__(self, key: Any, value: Any) -> None:
        had_key = key in self
        old = self[key] if had_key else None
        super().__setitem__(key, value)

        owner = self._owner_ref()
        if owner is not None:
            owner._attach(value)
            if had_key and old is not value:
                self._detach_if_unused(owner, old)
            owner._notify()

    def __delitem__(self, key: Any) -> None:
        old = self[key]
        super().__delitem__(key)
        owner = self._owner_ref()
        self._detach_if_unused(owner, old)
        if owner is not None:
            owner._notify()

    def pop(self, key: Any, *default: Any) -> Any:
        if key not in self:
            if default:
                return default[0]
            return super().pop(key)  # raises KeyError without notifying

        old = super().pop(key)
        owner = self._owner_ref()
        self._detach_if_unused(owner, old)
        if owner is not None:
            owner._notify()
        return old

    def popitem(self) -> tuple[Any, Any]:
        key, old = super().popitem()
        owner = self._owner_ref()
        self._detach_if_unused(owner, old)
        if owner is not None:
            owner._notify()
        return key, old

    def clear(self) -> None:
        if not self:
            return
        old_values = list(self.values())
        super().clear()
        owner = self._owner_ref()
        if owner is not None:
            for value in old_values:
                owner._detach(value)
            owner._notify()

    def setdefault(self, key: Any, default: Any = None) -> Any:
        if key in self:
            return self[key]
        self[key] = default
        return default

    def update(self, *args: Any, **kwargs: Any) -> None:
        incoming = dict(*args, **kwargs)
        if not incoming:
            return

        owner = self._owner_ref()
        old_values: list[Any] = []
        for key, value in incoming.items():
            if key in self and self[key] is not value:
                old_values.append(self[key])
            super().__setitem__(key, value)
            if owner is not None:
                owner._attach(value)

        if owner is not None:
            for old in old_values:
                self._detach_if_unused(owner, old)
            owner._notify()

    def __ior__(self, other: _TDSupportsKeysAndGetItem | Iterable[tuple[Any, Any]]) -> _TrackedDict:
        self.update(other)
        return self


class _TrackedList(list[Any]):
    """A list that attaches/detaches Trackable children and notifies its owner on mutation."""

    def __init__(self, owner: Trackable, iterable: Iterable[Any] = ()) -> None:
        super().__init__(iterable)
        self._owner_ref = ref(owner)
        for item in self:
            owner._attach(item)

    def _detach_if_unused(self, owner: Trackable | None, value: object) -> None:
        if owner is not None and isinstance(value, Trackable):
            if not _contains_identity(self, value):
                owner._detach(value)

    @overload
    def __setitem__(self, index: SupportsIndex, value: Any) -> None: ...

    @overload
    def __setitem__(self, index: slice, value: Iterable[Any]) -> None: ...

    def __setitem__(self, index: SupportsIndex | slice, value: Any) -> None:
        owner = self._owner_ref()

        if isinstance(index, slice):
            old_items = list(self[index])
            new_items = list(value)
            super().__setitem__(index, new_items)

            if owner is not None:
                for item in new_items:
                    owner._attach(item)

                for old in old_items:
                    self._detach_if_unused(owner, old)

                owner._notify()
        else:
            old = self[index]
            super().__setitem__(index, value)

            if owner is not None:
                owner._attach(value)
                if old is not value:
                    self._detach_if_unused(owner, old)

                owner._notify()

    def __delitem__(self, index: SupportsIndex | slice) -> None:
        old_items = list(self[index]) if isinstance(index, slice) else [self[index]]
        super().__delitem__(index)

        owner = self._owner_ref()
        if owner is not None:
            for old in old_items:
                self._detach_if_unused(owner, old)

            owner._notify()

    def append(self, value: Any) -> None:
        super().append(value)

        owner = self._owner_ref()
        if owner is not None:
            owner._attach(value)
            owner._notify()

    def extend(self, iterable: Iterable[Any]) -> None:
        items = list(iterable)
        if not items:
            return
        super().extend(items)
        owner = self._owner_ref()
        if owner is not None:
            for item in items:
                owner._attach(item)
            owner._notify()

    def insert(self, index: SupportsIndex, value: Any) -> None:
        super().insert(index, value)
        owner = self._owner_ref()
        if owner is not None:
            owner._attach(value)
            owner._notify()

    def pop(self, index: SupportsIndex = -1) -> Any:
        old = super().pop(index)
        owner = self._owner_ref()
        self._detach_if_unused(owner, old)
        if owner is not None:
            owner._notify()
        return old

    def remove(self, value: Any) -> None:
        idx = self.index(value)
        del self[idx]

    def clear(self) -> None:
        if not self:
            return
        old_items = list(self)
        super().clear()
        owner = self._owner_ref()
        if owner is not None:
            for old in old_items:
                owner._detach(old)
            owner._notify()

    def sort(self, *, key: Any = None, reverse: bool = False) -> None:
        super().sort(key=key, reverse=reverse)
        if len(self) > 1:
            owner = self._owner_ref()
            if owner is not None:
                owner._notify()

    def reverse(self) -> None:
        super().reverse()
        if len(self) > 1:
            owner = self._owner_ref()
            if owner is not None:
                owner._notify()

    def __iadd__(self, other: Iterable[Any]) -> _TrackedList:
        self.extend(other)
        return self

    def __imul__(self, n: SupportsIndex) -> _TrackedList:
        count = n.__index__()
        if count <= 0:
            self.clear()
            return self
        super().__imul__(count)
        if count != 1 and self:
            owner = self._owner_ref()
            if owner is not None:
                owner._notify()
        return self
