from __future__ import annotations

from pdfnaut import PdfDocument
from pdfnaut.cos import PdfReader
from pdfnaut.cos.objects import PdfArray, PdfDictionary, PdfName, PdfStream


def test_tracked_dict_mutations() -> None:
    hits = 0

    def on_change() -> None:
        nonlocal hits
        hits += 1

    d = PdfDictionary({"a": 1})
    d._add_observer(on_change)
    assert hits == 0

    # each operation should trigger a call to on_change
    d["b"] = 2
    d.data["c"] = 3
    del d["a"]
    d.pop("b")
    d.data.update({"d": 4, "e": 5})
    d.data.clear()
    assert hits == 6

    # no-op mutations should not notify
    d.clear()
    d.pop("missing", None)
    assert hits == 6


def test_tracked_array_mutations() -> None:
    hits = 0

    def on_change() -> None:
        nonlocal hits
        hits += 1

    arr = PdfArray([3, 1])
    arr._add_observer(on_change)
    assert hits == 0

    # each operation should trigger a call to on_change
    arr.append(2)
    arr.data.extend([4, 5])
    arr[0] = 9
    arr[1:3] = [8]
    arr.sort()
    arr.reverse()
    arr.pop()
    arr.remove(9)
    del arr[0]
    arr.clear()
    assert hits == 10

    arr.clear()
    assert hits == 10


def test_nested_bubbling_detach_and_cycles() -> None:
    hits = 0

    def on_change() -> None:
        nonlocal hits
        hits += 1

    child = PdfDictionary({"x": 1})
    arr = PdfArray([child])
    root = PdfDictionary({"arr": arr})
    root._add_observer(on_change)

    child["x"] = 2
    assert hits == 1

    # duplicate reference: removing one should keep bubbling via the other
    arr.append(child)
    arr.pop(0)
    assert hits == 3  # append + pop

    child["x"] = 3
    assert hits == 4

    # removing the last reference detaches child from arr
    arr.pop()
    assert hits == 5
    child["x"] = 4
    assert hits == 5

    # self-referential cycle must not cause RecursionError
    cycle = PdfDictionary()
    cycle["self"] = cycle
    cycle._add_observer(on_change)
    cycle["k"] = 1
    assert hits == 6


def test_stream_tracking() -> None:
    hits = 0

    def on_change() -> None:
        nonlocal hits
        hits += 1

    stm = PdfStream(PdfDictionary({"Length": 3}), b"abc")
    stm._add_observer(on_change)

    stm.details["Filter"] = PdfName(b"FlateDecode")
    stm.modify(b"defg")
    assert hits >= 2


def test_object_map_dirty_tracking_and_compressed_objects() -> None:
    with PdfReader("tests/docs/compressed-xref.pdf") as reader:
        assert reader.objects.dirty_objects == set()

        # resolving Root (from an ObjectStream) and reading pages should not dirty anything
        root_ref = reader.trailer.data["Root"]
        root = reader.trailer["Root"]
        _ = root["Pages"]["Kids"][0]
        assert reader.objects.dirty_objects == set()

        # mutating a nested direct dict inside compressed Root marks Root dirty
        vp = PdfDictionary({"DisplayDocTitle": True})
        root["ViewerPreferences"] = vp
        assert root_ref.object_number in reader.objects.dirty_objects

        reader.objects.dirty_objects.clear()
        reader.trailer["Root"]["ViewerPreferences"]["DisplayDocTitle"] = False
        assert root_ref.object_number in reader.objects.dirty_objects


def test_object_map_add_free_delete() -> None:
    with PdfReader("tests/docs/sample.pdf") as reader:
        assert reader.objects.dirty_objects == set()

        ref = reader.objects.add(PdfDictionary({"Test": 1}))
        assert ref.object_number in reader.objects.dirty_objects

        reader.objects.dirty_objects.clear()
        reader.objects.free(ref.object_number)
        assert ref.object_number in reader.objects.dirty_objects

        reader.objects.dirty_objects.clear()
        reader.objects.delete(ref.object_number)
        assert ref.object_number in reader.objects.dirty_objects


def test_page_list_version_cache_and_invalidation() -> None:
    with PdfDocument("tests/docs/pdf-with-page-tree.pdf") as pdf:
        pages = pdf.pages
        initial_count = len(pages)
        first_page = pages[0]
        initial_version = pages._version

        # repeated reads hit the cache without bumping _version
        assert len(pages) == initial_count
        assert pages[0] is first_page
        assert list(pages)[0] is first_page
        assert pages._version == initial_version

        # direct mutation on a nested /Pages node's /Kids invalidates PageList
        nested_pages = pdf.page_tree["Kids"][0]
        assert nested_pages["Type"] == PdfName(b"Pages")
        nested_kids = nested_pages["Kids"]
        popped_ref = nested_kids.data.pop()

        assert pages._version > initial_version
        assert len(pages) == initial_count - 1

        # re-inserting via /Kids invalidates again and restores count
        nested_kids.append(popped_ref)
        assert len(pages) == initial_count
