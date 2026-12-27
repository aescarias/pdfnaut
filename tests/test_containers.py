from pdfnaut.cos.objects import PdfDictionary, PdfNull, PdfReference
from pdfnaut.document import PdfDocument


def test_pdf_dictionary_treats_direct_null_as_missing() -> None:
    d = PdfDictionary({"A": 1, "B": PdfNull(), "C": 3})

    assert "A" in d
    assert "B" not in d
    assert d.get("B") is None
    assert d.get("B", "fallback") == "fallback"

    assert len(d) == 2
    assert list(d) == ["A", "C"]
    assert list(d.keys()) == ["A", "C"]
    assert list(d.values()) == [1, 3]
    assert list(d.items()) == [("A", 1), ("C", 3)]
    assert d == {"A": 1, "C": 3}

    # Raw stored entries remain inspectable via .data
    assert "B" in d.data
    assert isinstance(d.data["B"], PdfNull)

    # Deleting or popping a null entry behaves as missing
    assert d.pop("B", "missing") == "missing"
    try:
        del d["B"]
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError when deleting null entry")

    # setdefault overwrites a null entry
    assert d.setdefault("B", 2) == 2
    assert d["B"] == 2


def test_pdf_dictionary_treats_indirect_null_as_missing() -> None:
    with PdfDocument.new() as pdf:
        null_ref = pdf.objects.add(PdfNull())
        missing_ref = PdfReference(9999, 0, lambda _: PdfNull())
        d = PdfDictionary({"A": 1, "NullRef": null_ref, "MissingRef": missing_ref})

        assert "A" in d
        assert "NullRef" not in d
        assert "MissingRef" not in d
        assert len(d) == 1
        assert list(d.items()) == [("A", 1)]
