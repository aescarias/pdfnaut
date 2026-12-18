from __future__ import annotations

from binascii import hexlify, unhexlify
from codecs import BOM_UTF8, BOM_UTF16_BE
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Generic, Union, cast

from typing_extensions import Self, TypeIs, TypeVar

from ...exceptions import PdfResolutionError

if TYPE_CHECKING:
    from .containers import PdfArray, PdfDictionary
    from .stream import PdfStream


class PdfNull:
    """A PDF 'null' object, distinct from all other PDF objects (see ISO 32000-2:2020
    § 7.3.9 "Null Object")."""

    def __repr__(self) -> str:
        return "null"

    def __bool__(self) -> bool:
        return False


@dataclass(frozen=True, order=True)
class PdfName:
    """An atomic symbol uniquely defined by a sequence of 8-bit characters
    (see ISO 32000-2:2020 § 7.3.5 "Name Objects")."""

    value: bytes
    """The value of this name."""

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.value!r})"

    def __str__(self) -> str:
        # UTF-8 can generally be assumed for name objects.
        return "/" + self.value.decode("utf-8", errors="replace")


@dataclass(frozen=True, order=True)
class PdfHexString:
    """A string of characters encoded in hexadecimal useful for including arbitrary
    binary data in a PDF (see ISO 32000-2:2020 § 7.3.4.3 "Hexadecimal Strings")."""

    raw: bytes
    """The hex value of the string."""

    @classmethod
    def from_raw(cls, data: bytes) -> Self:
        """Creates a hexadecimal string from ``data``."""
        return cls(hexlify(data))

    @property
    def value(self) -> bytes:
        """The decoded value of the hex string."""
        return unhexlify(self.raw)

    def __bytes__(self) -> bytes:
        return self.value


T = TypeVar("T", bound="PdfObject")


@dataclass(frozen=True)
class PdfReference(Generic[T]):
    """A reference to a PDF indirect object (see ISO 32000-2:2020 § 7.3.10 "Indirect objects")."""

    object_number: int
    """The object number of the object being referenced."""

    generation: int
    """The generation of the object being referenced."""

    _resolver: ObjectGetter | None = field(default=None, compare=False, hash=False, repr=False)

    def with_resolver(self, resolver: ObjectGetter) -> Self:
        """Returns a copy of this reference that resolves through ``resolver``."""
        return replace(self, _resolver=resolver)

    def get(self) -> T:
        """Returns the object this reference points to."""
        if self._resolver is not None:
            return self._resolver(self)

        raise PdfResolutionError(
            f"cannot resolve {self.object_number!r} {self.generation!r} R to object."
        )

    def __str__(self) -> str:
        return f"{self.object_number} {self.generation} R"

    def __iter__(self) -> Iterator[int]:
        yield self.object_number
        yield self.generation


Operand = Union[
    bool, int, float, bytes, "PdfArray", "PdfDictionary", PdfHexString, PdfName, PdfNull
]


@dataclass(frozen=True)
class PdfOperator:
    """A PDF operator within a content stream (see ISO 32000-2:2020 § 7.8.2 "Content streams")."""

    name: bytes
    """The name of this operator."""

    args: list[Operand]
    """The arguments provided to this operator."""


# TODO: convert this into a PdfStream-like class
@dataclass
class PdfInlineImage:
    """A PDF inline image within a content stream (see ISO 32000-2:2020 § 8.9.7 "Inline images")."""

    details: PdfDictionary
    """Details about the inline image."""

    raw: bytes = field(repr=False)
    """The raw contents of the inline image."""


def parse_text_string(encoded: BytesLike) -> str:
    """Parses a text string as described in ISO 32000-2:2020 § 7.9.2.2 "Text string type".

    Text strings may either be encoded in PDFDocEncoding, UTF-16BE, or (PDF 2.0) UTF-8.
    Each encoding is indicated by a byte-order mark at the beginning (``FE FF`` for
    UTF-16BE and ``EF BB BF`` for UTF-8). PDFDocEncoded strings have no such mark.
    """
    value = cast(bytes, encoded.value if isinstance(encoded, PdfHexString) else encoded)

    if value.startswith(BOM_UTF16_BE):
        return value.decode("utf-16")
    elif value.startswith(BOM_UTF8):
        return value.decode("utf-8")

    return value.decode("pdfdoc")


def encode_text_string(text: str, *, utf8: bool = False) -> bytes:
    """Encodes a text string to either PDFDocEncoding or UTF-16BE. Strings are encoded
    with PDFDoc first then UTF-16BE if ``text`` cannot be encoded with PDFDoc.

    If ``utf8`` is True, ``text`` will be encoded in UTF-8 as fallback instead of UTF-16BE.
    Note that UTF-8 text strings are a PDF 2.0 feature which may not be supported by all
    PDF processors.
    """
    try:
        return text.encode("pdfdoc")
    except UnicodeEncodeError:
        if utf8:
            return BOM_UTF8 + text.encode("utf-8")

        return BOM_UTF16_BE + text.encode("utf-16be")


PdfObject = Union[
    bool,
    int,
    float,
    bytes,
    "PdfArray",
    "PdfDictionary",
    "PdfStream",
    PdfHexString,
    PdfName,
    PdfReference,
    PdfNull,
]
ObjectGetter = Callable[[PdfReference], T]

_R = TypeVar("_R", bound=PdfObject)
BytesLike = PdfHexString | bytes


def is_null_like(obj: PdfObject | None) -> TypeIs[PdfNull | None]:
    """Reports whether an object ``obj`` is the PDF null type or the Python ``None`` type."""
    return isinstance(obj, PdfNull) or obj is None


def deref(obj: PdfReference[_R] | _R) -> _R:
    """Resolves and returns an object ``obj`` if it is a reference, otherwise
    returns it directly."""
    if isinstance(obj, PdfReference):
        return obj.get()

    return obj


def into_bytes(obj: BytesLike) -> bytes:
    """Returns the decoded value of ``contents`` if it is an instance of
    :class:`.PdfHexString`, otherwise returns ``contents`` as is."""
    return obj.value if isinstance(obj, PdfHexString) else obj
