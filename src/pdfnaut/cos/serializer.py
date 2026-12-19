from io import BytesIO
from math import isfinite
from typing import Literal

from ..cos.objects.base import PdfHexString, PdfName, PdfNull, PdfObject, PdfReference, is_null_like
from ..cos.objects.containers import PdfArray, PdfDictionary
from ..cos.objects.stream import PdfStream
from ..cos.objects.xref import (
    CompressedXRefEntry,
    FreeXRefEntry,
    InUseXRefEntry,
    PdfXRefEntry,
    PdfXRefSection,
    PdfXRefSubsection,
)
from ..exceptions import PdfWriteError
from .lexer import DELIMITERS, ESCAPE_MAP

REVERSE_ESCAPE_MAP = {v: k for k, v in ESCAPE_MAP.items()}
NAME_DELIMITERS = DELIMITERS + b"#{}"


def serialize_null(_) -> bytes:
    return b"null"


def serialize_bool(boolean: bool) -> bytes:
    return b"true" if boolean else b"false"


def serialize_literal_string(byte_str: bytes, *, keep_ascii: bool = False) -> bytes:
    output = bytearray()

    for char in byte_str:
        char = char.to_bytes(1, "big")

        if (esc := REVERSE_ESCAPE_MAP.get(char)) is not None:
            # character needs to be escaped
            output += b"\\" + esc
        elif keep_ascii and not char.isascii():
            # octal \ddd notation
            output += rf"\{ord(char):0>3o}".encode()
        else:
            # character does not need escaping
            output += char

    return b"(" + output + b")"


def serialize_name(name: PdfName) -> bytes:
    output = bytearray(b"/")

    for byte in name.value:
        if 0x21 <= byte <= 0x7E and byte not in NAME_DELIMITERS:
            output.append(byte)
        else:
            output.extend(f"#{byte:02x}".encode("ascii"))

    return bytes(output)


def serialize_hex_string(string: PdfHexString) -> bytes:
    return b"<" + string.raw + b">"


def serialize_indirect_ref(reference: PdfReference) -> bytes:
    return f"{reference.object_number} {reference.generation} R".encode("ascii")


def serialize_numeric(number: int | float) -> bytes:
    if isinstance(number, bool):
        raise PdfWriteError("bool is not a valid numeric type")

    if not isfinite(number):
        raise PdfWriteError(f"cannot represent non-finite number: {number}")

    if isinstance(number, int):
        return str(number).encode("ascii")

    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")

    return (text or "0").encode("ascii")


def serialize_array(array: PdfArray, *, ascii_strings: bool = False) -> bytes:
    return b"[" + b" ".join(serialize(item, keep_ascii=ascii_strings) for item in array.data) + b"]"


def serialize_dictionary(dictionary: PdfDictionary, *, ascii_strings: bool = False) -> bytes:
    items = []
    for key, val in dictionary.data.items():
        items.append(serialize(PdfName(key.encode())))
        items.append(serialize(val, keep_ascii=ascii_strings))

    return b"<<" + b" ".join(items) + b">>"


EolMarker = Literal[b"\r\n", b"\r", b"\n"]


def serialize_stream(stream: PdfStream, eol: EolMarker, *, ascii_strings: bool = False) -> bytes:
    details = serialize_dictionary(stream.details, ascii_strings=ascii_strings)
    return eol.join([details, b"stream", stream.raw, b"endstream"])


def serialize(obj: PdfObject, eol: EolMarker | None = None, *, keep_ascii: bool = False) -> bytes:
    """Serializes a PDF object.

    Arguments:
        obj:
            The PDF object to serialize.

        eol:
            The end-of-line marker used when writing streams. Required if the
            object to serialize is a stream; optional otherwise.

        keep_ascii:
            Whether to keep literal strings in ASCII. Defaults to ``False``.
    """
    if isinstance(obj, PdfName):
        return serialize_name(obj)
    elif isinstance(obj, bytes):
        return serialize_literal_string(obj, keep_ascii=keep_ascii)
    elif isinstance(obj, bool):
        return serialize_bool(obj)
    elif isinstance(obj, PdfNull):
        return serialize_null(obj)
    elif isinstance(obj, PdfHexString):
        return serialize_hex_string(obj)
    elif isinstance(obj, PdfReference):
        return serialize_indirect_ref(obj)
    elif isinstance(obj, (int, float)):
        return serialize_numeric(obj)
    elif isinstance(obj, PdfArray):
        return serialize_array(obj, ascii_strings=keep_ascii)
    elif isinstance(obj, PdfDictionary):
        return serialize_dictionary(obj, ascii_strings=keep_ascii)
    elif isinstance(obj, PdfStream):
        if eol is None:
            raise ValueError("eol is required to serialize streams")
        return serialize_stream(obj, eol=eol, ascii_strings=keep_ascii)

    raise PdfWriteError(f"cannot serialize type {type(obj)}")


def _max_byte_width(col: tuple[int, ...]) -> int:
    max_val = max(col, default=0)
    return ((max_val.bit_length() + 7) // 8) or 1


class PdfSerializer:
    """A serializer that is able to produce a valid PDF document.

    Arguments:
        eol:
            The end of line sequence used when serializing. Valid values are
            ``\\r\\n``, ``\\r``, and ``\\n``. Defaults to ``\\r\\n``.

        ascii_strings:
            Whether to encode literal strings in ASCII. Defaults to ``False``.
    """

    def __init__(self, *, eol: EolMarker = b"\r\n", ascii_strings: bool = False) -> None:
        self.content = BytesIO()
        """The buffer containing the serialized content to be written."""

        self.eol: EolMarker = eol
        self.ascii_strings = ascii_strings

    def write_header(self, version: str, *, with_binary_marker: bool = True) -> None:
        """Writes the PDF file header to the document.

        See ISO 32000-2:2020 § 7.5.2 "File header" for details.

        Arguments:
            version:
                The minimum PDF version this file conforms to.

            with_binary_marker:
                Whether to append the recommended binary marker comment.
                Defaults to ``True``. Set to ``False`` only if the PDF file
                contains only ASCII bytes.
        """

        self.content.write(f"%PDF-{version}".encode("ascii") + self.eol)

        if with_binary_marker:
            self.content.write(b"%\xee\xe1\xf5\xf4" + self.eol)

    def write_object(self, reference: PdfReference | tuple[int, int], contents: PdfObject) -> int:
        """Writes an indirect object and returns the byte offset where its
        header starts.

        See ISO 32000-2:2020 § 7.3.10 "Indirect objects" for details.

        Arguments:
            reference: The object number and generation of the indirect object.
            contents: The body of the indirect object.
        """
        if isinstance(reference, tuple):
            reference = PdfReference(*reference)

        start_offset = self.content.tell()

        self.content.writelines(
            [
                f"{reference.object_number} {reference.generation} obj".encode("ascii") + self.eol,
                serialize(contents, eol=self.eol, keep_ascii=self.ascii_strings) + self.eol,
                b"endobj" + self.eol,
            ]
        )

        return start_offset

    def generate_xref_section(
        self, rows: list[tuple[int, PdfXRefEntry]]
    ) -> list[PdfXRefSubsection]:
        """Generates cross-reference subsections from a list of ``rows``.

        Each row is a ``(objnum, entry)`` tuple pairing an object number with
        its cross-reference entry. Contiguous object numbers are grouped into
        a single subsection, gaps between object numbers split entries into
        separate subsections, and an empty input returns an empty list.

        The returned subsections can then be serialized with either
        :meth:`.write_standard_xref_section` or
        :meth:`.write_compressed_xref_section`.

        Arguments:
            rows:
                Sequence or list of ``(objnum, entry)`` tuples to organize
                into cross-reference subsections.

        Raises:
            PdfWriteError:
                If ``rows`` contains duplicate object numbers.
        """
        if not rows:
            return []

        sorted_rows = sorted(rows, key=lambda item: item[0])

        subsections: list[PdfXRefSubsection] = []
        current_first_objnum: int | None = None
        current_entries: list[PdfXRefEntry] = []
        prev_objnum: int | None = None

        for objnum, entry in sorted_rows:
            if prev_objnum is not None:
                if objnum == prev_objnum:
                    raise PdfWriteError(f"duplicate xref object number: {objnum}")

                if objnum != prev_objnum + 1:
                    # the else clause must have set current_first_objnum
                    assert current_first_objnum is not None
                    subsections.append(
                        PdfXRefSubsection(
                            first_obj_number=current_first_objnum,
                            count=len(current_entries),
                            entries=current_entries,
                        )
                    )
                    current_first_objnum = objnum
                    current_entries = []
            else:
                current_first_objnum = objnum

            current_entries.append(entry)
            prev_objnum = objnum

        if current_first_objnum is not None:
            subsections.append(
                PdfXRefSubsection(
                    first_obj_number=current_first_objnum,
                    count=len(current_entries),
                    entries=current_entries,
                )
            )

        return subsections

    def write_standard_xref_section(self, subsections: list[PdfXRefSubsection]) -> int:
        """Writes a standard cross-reference section to the document.

        See ISO 32000-2:2020 § 7.5.4 "Cross-Reference table" for details.

        Arguments:
            subsections:
                Cross-reference subsections to serialize into the table.

        Returns:
            The byte offset (``startxref``) where the ``xref`` keyword begins.

        Raises:
            PdfWriteError:
                If ``subsections`` is empty, a subsection count mismatches its
                entries, a compressed entry is passed, or a field exceeds its
                fixed-width format.
        """
        if not subsections:
            raise PdfWriteError("cannot write an empty standard xref section.")

        chunks: list[bytes] = [b"xref" + self.eol]

        for subsection in subsections:
            entry_count = len(subsection.entries)
            if subsection.count != entry_count:
                raise PdfWriteError(
                    f"xref subsection count ({subsection.count}) does not match "
                    f"entry count ({entry_count})."
                )

            chunks.append(f"{subsection.first_obj_number} {entry_count}".encode("ascii") + self.eol)

            for entry in subsection.entries:
                if isinstance(entry, InUseXRefEntry):
                    line = f"{entry.offset:010d} {entry.generation:05d} n"
                elif isinstance(entry, FreeXRefEntry):
                    line = f"{entry.next_free_object:010d} {entry.gen_if_used_again:05d} f"
                else:
                    raise PdfWriteError(
                        "cannot write a compressed xref entry within a standard xref section."
                    )

                chunks.append(line.encode("ascii") + self.eol.rjust(2))

        startxref = self.content.tell()
        self.content.write(b"".join(chunks))
        return startxref

    def write_compressed_xref_section(self, section: PdfXRefSection) -> int:
        """Writes a compressed cross-reference stream to the document.

        See ISO 32000-2:2020 § 7.5.8 "Cross-Reference streams" for details.

        Arguments:
            section:
                Cross-reference section and trailer metadata to serialize as a
                cross-reference stream.

        Returns:
            The byte offset (``startxref``) where the cross-reference stream
            object begins.

        Raises:
            PdfWriteError:
                If an unsupported entry type is encountered or a field cannot
                be encoded into the stream.
        """
        index_values: list[int] = []
        table_rows: list[list[int]] = []
        max_objnum = 0

        for subsection in section.subsections:
            entry_count = len(subsection.entries)
            index_values.extend((subsection.first_obj_number, entry_count))

            if entry_count > 0:
                last_objnum = subsection.first_obj_number + entry_count - 1
                if last_objnum > max_objnum:
                    max_objnum = last_objnum

            for entry in subsection.entries:
                if isinstance(entry, FreeXRefEntry):
                    table_rows.append([0, entry.next_free_object, entry.gen_if_used_again])
                elif isinstance(entry, InUseXRefEntry):
                    table_rows.append([1, entry.offset, entry.generation])
                elif isinstance(entry, CompressedXRefEntry):
                    table_rows.append([2, entry.objstm_number, entry.index_within])
                else:
                    raise PdfWriteError(f"cannot write xref entry of type {type(entry)}")

        if table_rows:
            widths = [_max_byte_width(column) for column in zip(*table_rows)]
            contents = b"".join(
                b"".join(item.to_bytes(widths[idx], "big") for idx, item in enumerate(row))
                for row in table_rows
            )
        else:
            widths = [1, 1, 1]
            contents = b""

        xref_objnum = max_objnum + 1
        stream_dict = PdfDictionary(section.trailer)
        existing_size = stream_dict.get("Size")
        size = existing_size if not is_null_like(existing_size) else xref_objnum + 1

        stream_dict |= PdfDictionary(
            Type=PdfName(b"XRef"),
            Size=size,
            W=PdfArray(widths),
            Index=PdfArray(index_values),
            Length=len(contents),
        )
        stream = PdfStream(stream_dict, contents)
        return self.write_object((xref_objnum, 0), stream)

    def write_trailer(
        self, trailer: PdfDictionary | None = None, startxref: int | None = None
    ) -> None:
        """Writes a standard file trailer and ``startxref`` offset to the document.

        See ISO 32000-2:2020 § 7.5.5 "File trailer" for details.

        When a compressed cross-reference stream was written instead of a standard
        cross-reference table, pass ``trailer=None`` because its trailer entries
        live in the cross-reference stream dictionary.

        Arguments:
            trailer:
                Trailer dictionary to serialize after ``trailer``. Pass ``None``
                to omit the ``trailer`` section.

            startxref:
                Byte offset of the cross-reference table or cross-reference
                stream to write after ``startxref``. Pass ``None`` to omit it.

        Raises:
            PdfWriteError:
                If ``startxref`` is negative.
        """
        if startxref is not None and startxref < 0:
            raise PdfWriteError(f"startxref offset cannot be negative: {startxref}")

        if trailer is not None:
            self.content.write(b"trailer" + self.eol)
            self.content.write(
                serialize_dictionary(trailer, ascii_strings=self.ascii_strings) + self.eol
            )

        if startxref is not None:
            self.content.write(b"startxref" + self.eol)
            self.content.write(str(startxref).encode("ascii") + self.eol)

    def write_eof(self) -> None:
        """Writes the end-of-file (``%%EOF``) marker to the document.

        See ISO 32000-2:2020 § 7.5.5 "File trailer" for details.
        """
        self.content.write(b"%%EOF" + self.eol)
