from __future__ import annotations

from typing import Annotated, ClassVar, Literal, cast

from typing_extensions import Self

from pdfnaut.common.dictmodels import dictmodel, field
from pdfnaut.cos.objects.base import PdfName
from pdfnaut.cos.objects.containers import PdfArray, PdfDictionary
from pdfnaut.objects.destinations import Destination, DestType, NamedDestination

ActionKind = Literal[
    "GoTo",
    "GoToR",
    "GoToE",
    "GoToDPart",
    "Launch",
    "Thread",
    "URI",
    "Sound",
    "Movie",
    "Hide",
    "Named",
    "SubmitForm",
    "ResetForm",
    "ImportData",
    "SetOCGState",
    "Rendition",
    "Trans",
    "GoTo3DView",
    "JavaScript",
    "RichMediaExecute",
]


def action_into(mapping: PdfDictionary) -> Action:
    """Converts a dictionary ``mapping`` into a corresponding :class:`Action` subclass."""

    subtype_name = cast(PdfName, mapping["S"])
    subtype = cast(ActionKind, subtype_name.value.decode())

    if subtype == "GoTo":
        return GoToAction.from_dict(mapping)
    elif subtype == "URI":
        return URIAction.from_dict(mapping)

    return Action.from_dict(mapping)


@dictmodel
class Action(PdfDictionary):
    """An action instructs the PDF reader to perform an action such as opening an
    application, going to a page in the document, or playing a sound, when activating
    an annotation or outline item.

    See ISO 32000-2:2020 § 12.6 "Actions" for details.
    """

    # this is intended to be overridden by other action types
    ACTION_SUBTYPE: ClassVar[ActionKind]

    @staticmethod
    def _set_next_action(value: list[Action] | Action) -> PdfArray | PdfDictionary:
        if isinstance(value, Action):
            return PdfDictionary(value.data)

        return PdfArray([PdfDictionary(action.data) for action in value])

    @staticmethod
    def _get_next_action(
        value: PdfArray | PdfDictionary,
    ) -> list[Action] | Action:
        if isinstance(value, PdfArray):
            return [action_into(cast(PdfDictionary, item)) for item in value]

        return action_into(value)

    subtype: Annotated[ActionKind, "name"] = field("S", init=False, repr_=False)
    """The type of action.
    
    Refer to ISO 32000-2:2020 "Table 201 - Action types" for available types.
    """

    next_action: list[Action] | Action | None = field(
        "Next", kw_only=True, default=None, encoder=_set_next_action, decoder=_get_next_action
    )
    """The next action or sequence of actions that shall be performed after this action."""

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        action = cls()
        action.data = mapping.data
        return action

    def __init__(
        self, subtype: ActionKind | None = None, *, next_action: list[Action] | Action | None = None
    ) -> None:
        super().__init__()

        if subtype is None:
            subtype = getattr(type(self), "ACTION_SUBTYPE", None)

        if subtype is None:
            raise TypeError("the subclass must declare an action subtype")

        self.subtype = subtype
        self.next_action = next_action

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}(subtype={self.subtype!r}, next_action={self.next_action!r})"
        )


@dictmodel
class GoToAction(Action):
    """A go-to action changes the view to a specified destination.

    See ISO 32000-2:2020 § 12.6.4.2 "Go-To actions" for details.
    """

    ACTION_SUBTYPE: ClassVar[ActionKind] = "GoTo"

    @staticmethod
    def _set_destination(value: DestType) -> PdfArray | NamedDestination:
        if isinstance(value, Destination):
            return PdfArray(value.data)
        return value

    @staticmethod
    def _get_destination(value: PdfArray | NamedDestination) -> DestType:
        if isinstance(value, PdfArray):
            return Destination(value)
        return cast(NamedDestination, value)

    destination: DestType = field(
        "D",
        encoder=_set_destination,
        decoder=_get_destination,
    )
    """The destination to jump to."""

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        action = cls(Destination())
        action.data = mapping.data
        return action


@dictmodel
class URIAction(Action):
    """A URI action causes a URI or uniform resource identifier to be resolved.

    See ISO 32000-2:2020 § 12.6.4.8 "URI actions" for details.
    """

    ACTION_SUBTYPE: ClassVar[ActionKind] = "URI"

    uri: str = field("URI")
    """The uniform resource identifier (URI) to resolve."""

    is_map: bool = False
    """Whether to track the mouse position when the URI is resolved."""

    @classmethod
    def from_dict(cls, mapping: PdfDictionary) -> Self:
        action = cls("")
        action.data = mapping.data
        return action
