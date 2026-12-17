from enum import IntEnum
from typing import Annotated, ClassVar, Literal, Union

import pytest
from typing_extensions import Self

from pdfnaut.common.dictmodels import ValueModel, dictmodel, field
from pdfnaut.cos.objects import PdfArray, PdfDictionary, PdfName

NumberingStyle = Literal["D", "R", "r", "A", "a"]


def test_basic_dictmodel() -> None:
    @dictmodel()
    class Point(ValueModel):
        x: int
        y: int
        z: Union[int, None] = None

    assert hasattr(Point, "__accessors__")

    p = Point(x=10, y=20)
    assert p._raw == {"X": 10, "Y": 20}

    p.z = -10
    assert "Z" in p._raw and p._raw["Z"] == -10


def test_dictmodel_with_defaults() -> None:
    @dictmodel()
    class PageLabelScheme(ValueModel):
        style: Union[NumberingStyle, None] = field("S", default=None)
        prefix: Union[str, None] = field("P", default=None)
        start: int = field("St", default=1)

    scheme = PageLabelScheme(style="D")
    assert scheme.style == "D" and scheme.prefix is None and scheme.start == 1

    scheme._raw["St"] = 10
    assert scheme.start == 10


def test_dictmodel_keyword_only_field() -> None:
    @dictmodel
    class Config(ValueModel):
        name: str
        enabled: bool = field(default=True, kw_only=True)

    config = Config("viewer", enabled=False)

    assert config._raw == {"Name": b"viewer", "Enabled": False}
    assert config.enabled is False

    with pytest.raises(TypeError):
        # done this way so the IDE doesn't throw an error
        getattr(Config, "__init__")(config, "viewer", False)


def test_dictmodel_inherited_keyword_only_field() -> None:
    @dictmodel
    class BaseConfig(ValueModel):
        name: str = field(kw_only=True)

    @dictmodel
    class ViewerConfig(BaseConfig):
        enabled: bool

    config = ViewerConfig(True, name="viewer")

    assert config._raw == {"Name": b"viewer", "Enabled": True}


def test_dictmodel_default_factory() -> None:
    @dictmodel
    class OutlineItem(ValueModel):
        title: str = field("T")
        color: PdfArray[float] = field("C", default_factory=lambda: PdfArray([0, 0, 0]))

    item_1 = OutlineItem("Title")

    assert item_1.title == "Title" and item_1.color == PdfArray([0, 0, 0])

    item_2 = OutlineItem("Another Title", PdfArray([0.5, 0.5, 0.5]))
    assert item_2._raw["T"] == b"Another Title" and item_2._raw["C"] == PdfArray([0.5, 0.5, 0.5])


def test_dictmodel_post_init() -> None:
    @dictmodel
    class GeoCoordSystem(ValueModel):
        epsg: int | None = field("EPSG", default=None)
        wkt: str | None = field("WKT", default=None)

        def __post_init__(self) -> None:
            self._raw["Type"] = PdfName(b"GEOGCS")

    gcs = GeoCoordSystem(epsg=4122)
    assert gcs._raw["EPSG"] == 4122 and gcs._raw["Type"] == PdfName(b"GEOGCS")


def test_inherited_dictmodel() -> None:
    @dictmodel()
    class Point2D(ValueModel):
        x: int
        y: int

    @dictmodel()
    class Point3D(Point2D):
        z: int

    p2 = Point2D(10, 20)
    assert p2._raw == {"X": 10, "Y": 20}

    p3 = Point3D(10, 20, 30)
    assert p3._raw == {"X": 10, "Y": 20, "Z": 30}


def test_dictmodel_model() -> None:
    @dictmodel
    class Foo(ValueModel):
        bar: int
        baz: int

        @classmethod
        def from_dict(cls, mapping: PdfDictionary) -> Self:
            foo = cls(0, 0)
            foo._raw = mapping
            return foo

    @dictmodel
    class FooWrap(ValueModel):
        foo: Foo

        @classmethod
        def from_dict(cls, mapping: PdfDictionary) -> Self:
            wrap = cls(Foo(0, 0))
            wrap._raw = mapping
            return wrap

    foo = Foo(bar=10, baz=20)
    wrap = FooWrap(foo)

    assert wrap.foo == foo
    assert wrap._raw["Foo"] == foo._raw


def test_dictmodel_transform() -> None:
    class Color(IntEnum):
        NONE = 0
        RED = 1
        GREEN = 2
        BLUE = 3

    @dictmodel
    class Bar(ValueModel):
        color: Color = field(encoder=int, decoder=Color)

    bar = Bar(Color.RED)
    assert bar.color == Color.RED
    assert bar._raw["Color"] == 1


def test_dictmodel_classvar() -> None:
    @dictmodel
    class Point(ValueModel):
        magic: ClassVar[int] = 10
        super_magic: Annotated[ClassVar[str], "annotation"] = "Hello, world!"

        x: int
        y: int

    # assert that only x and y were made accessors
    assert len(getattr(Point, "__accessors__")) == 2
