from enum import Enum
from typing import cast

from typing_extensions import Self

from pdfnaut.common.dictmodels import ValueModel, dictmodel, field
from pdfnaut.cos.objects.base import PdfName
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary


class BorderStyleType(str, Enum):
    """The border style type to be applied to an annotation."""

    SOLID = "S"
    """A solid rectangle."""

    DASHED = "D"
    """A dashed rectangle specified by :attr:`.AnnotationBorderStyle.dash_pattern`."""

    BEVELED = "B"
    """A simulated embossed (beveled) rectangle."""

    INSET = "I"
    """A simulated engraved (inset) rectangle."""

    UNDERLINE = "U"
    """An underline."""

    def __str__(self) -> str:
        return self.value


@dictmodel
class AnnotationBorderStyle(ValueModel):
    """The border style for the outline that surrounds an annotation.

    See ISO 32000-2:2020 § 12.5.4 "Border styles" for details.
    """

    @staticmethod
    def _get_style(style_name: PdfName) -> BorderStyleType | str:
        name = cast(PdfName, style_name).value.decode()

        if name in BorderStyleType._value2member_map_:
            return BorderStyleType(name)

        return name

    @staticmethod
    def _set_style(style: BorderStyleType | str) -> PdfName:
        return PdfName(style.encode())

    width: float = field("W", default=1)
    """The border width in points."""

    style: BorderStyleType | str = field(
        "S", default=BorderStyleType.SOLID, encoder=_set_style, decoder=_get_style
    )
    """The border style."""

    dash_pattern: list[float] | None = field("D", default=None, encoder=PdfArray, decoder=list)
    """The dash pattern used to draw the border, given that the border style
    is ``DASHED``. 
    
    The pattern consists of alternating dashes and gaps. For example, 
    ``[2, 3]`` means 2 on, 3 off, 2 on, 3 off, and so on.
    """

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        style = cls.__new__(cls)
        style._raw = mapping
        return style


class BorderEffectType(str, Enum):
    """The border effect type to be applied to an annotation."""

    CLOUDY = "C"
    """The annotation's border shall be drawn as a series of convex curved
    line segments in a manner that resembles the appearance of a cloud."""

    NONE = "S"
    """No effect shall be applied; styling shall be determined by the 
    annotation border style."""

    def __str__(self) -> str:
        return self.value


@dictmodel
class AnnotationBorderEffect(ValueModel):
    """The border effect dictionary.

    See ISO 32000-2:2020 § 12.5.4 "Border styles" for details.
    """

    @staticmethod
    def _get_type(type_name: PdfName) -> BorderEffectType | str:
        name = cast(PdfName, type_name).value.decode()

        if name in list(BorderEffectType):
            return BorderEffectType(name)

        return name

    @staticmethod
    def _set_type(type_: BorderEffectType | str) -> PdfName:
        return PdfName(type_.encode())

    type: BorderEffectType | str | None = field(
        "S", default=None, encoder=_set_type, decoder=_get_type
    )
    """The border effect that will be applied to the annotation."""

    intensity: int = field("I", default=0)
    """For :attr:`.BorderEffectType.CLOUDY`, the intensity of the effect, in the 
    range of 0 to 2."""

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        effect = cls.__new__(cls)
        effect._raw = mapping
        return effect
