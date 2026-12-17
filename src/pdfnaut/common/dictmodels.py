from collections.abc import Callable
from inspect import getattr_static
from typing import TYPE_CHECKING, Any, ClassVar, TypeVar, cast, get_args, get_origin

from typing_extensions import Annotated, dataclass_transform, get_type_hints

from ..cos.objects.containers import PdfDictionary
from .accessors import (
    _MISSING_TYPE,
    HAS_DEFAULT_FACTORY,
    MISSING,
    Accessor,
    lookup_accessor_by_field,
)

if TYPE_CHECKING:
    from ..cos.objects.base import PdfReference
    from ..cos.reader import PdfReader


_T = TypeVar("_T")


class PdfModel:
    _raw: PdfDictionary

    def __init__(self) -> None:
        self._raw = PdfDictionary()


class ValueModel(PdfModel):
    """Base class for value-like PDF models compared by their underlying dictionary."""

    def __eq__(self, other: object) -> bool:
        if type(self) is not type(other):
            return NotImplemented

        return isinstance(other, ValueModel) and self._raw == other._raw


class IndirectModel(PdfModel):
    """Base class for PDF domain objects backed by an indirect object in a document."""

    def __init__(self) -> None:
        super().__init__()
        self.pdf: PdfReader | None = None
        self.indirect_ref: PdfReference | None = None

    def __eq__(self, other: object) -> bool:
        if type(self) is not type(other):
            return NotImplemented

        if not isinstance(other, IndirectModel):
            return False

        if (
            self.pdf is not None
            and other.pdf is not None
            and self.indirect_ref is not None
            and other.indirect_ref is not None
        ):
            return self.pdf is other.pdf and self.indirect_ref == other.indirect_ref

        return self._raw is other._raw


class Field:
    def __init__(
        self,
        key: str | None = None,
        default_value: Any = MISSING,
        default_factory: Callable[[], Any] | _MISSING_TYPE = MISSING,
        encoder: Callable[[Any], Any] | None = None,
        decoder: Callable[[Any], Any] | None = None,
        init: bool | None = None,
        repr_: bool | None = None,
        metadata: dict[str, Any] | None = None,
        kw_only: bool = False,
    ) -> None:
        # To be filled in later
        self.name: str | None = None
        self.type_: type | None = None

        self._key = key
        self.default_value = default_value
        self.default_factory = default_factory
        self.encoder = encoder
        self.decoder = decoder
        self.init = init
        self.repr_ = repr_
        self.metadata = metadata
        self.kw_only = kw_only

    @property
    def key(self) -> str:
        if self._key is None:
            raise ValueError(f"no key assigned to field {self.name!r}.")

        return self._key

    @property
    def default(self) -> Any:
        if (df := self.default_factory) and callable(df):
            return df()

        return self.default_value


def field(
    key: str | None = None,
    default: Any = MISSING,
    default_factory: Callable[[], Any] | _MISSING_TYPE = MISSING,
    encoder: Callable[[Any], Any] | None = None,
    decoder: Callable[[Any], Any] | None = None,
    init: bool | None = None,
    repr_: bool | None = None,
    metadata: dict[str, Any] | None = None,
    kw_only: bool = False,
) -> Any:
    """Defines a field in a dictmodel.

    Arguments:
        key (str, optional):
            The name of the key that will be accessed by this field. If not specified,
            the key will be the title-cased version of the field name.

        default (Any, optional):
            The default value of the field if it is not specified. If no default is
            specified, the field is assumed to be required.

        default_factory (Callable[[], Any], optional):
            A callable that takes no arguments and produces the default value of the field.
            This can be used to specify default mutable values.

        encoder (Callable[[Any], Any], optional):
            A callable that takes one argument and transforms the value that will be set
            for the field in the underlying dictionary.

        decoder (Callable[[Any], Any], optional):
            A callable that takes one argument and transforms the value returned when
            getting the field from the underlying dictionary.

        init (bool | None, optional):
            Whether this field will appear as part of the class constructor. If not specified,
            it defaults to the value of the ``init`` argument in the dictmodel.

        repr_ (bool | None, optional):
            Whether this field will appear as part of the class representation.
            If not specified, it defaults to the value of the ``repr_`` argument
            in the dictmodel.

        kw_only (bool, optional):
            Whether this field must be passed as a keyword argument to the
            generated constructor.

        metadata (dict[str, Any], optional):
            Additional metadata for this field which may be used by the accessor.

    .. note::
        default and default_factory are mutually exclusive. If both are specified,
        default_factory takes precedence.

        The encoder and decoder argument must both be specified if used. These values
        are only honored if the field type is not itself already handled by an accessor;
        otherwise, it is ignored.
    """
    return Field(key, default, default_factory, encoder, decoder, init, repr_, metadata, kw_only)


T = TypeVar("T")


def defaultize(cls: type[T]) -> T:
    """Returns an instance of a dictmodel ``cls`` initialized with default accessor values."""
    accessors = getattr(cls, "__accessors__", MISSING)

    if accessors is MISSING:
        raise TypeError(f"type {cls!r} is not a dictmodel")

    mapping: dict[str, Any] = {}
    for acc in cast(list[Accessor], accessors):
        assert acc.field.name is not None
        if not acc.field.init:
            continue

        if (factory := acc.field.default_factory) is not MISSING and callable(factory):
            mapping[acc.field.name] = factory()
        elif acc.field.default is not MISSING:
            mapping[acc.field.name] = acc.field.default
        else:
            mapping[acc.field.name] = None

    return cls(**mapping)


def snake_to_title_case(value: str) -> str:
    return "".join(val.title() for val in value.split("_"))


T = TypeVar("T")


def build_repr(cls: type[T], repr_accessors: list[Accessor]):
    def _repr(self: T) -> str:
        attrs: list[str] = []

        for acc in repr_accessors:
            assert acc.field.name is not None

            value = getattr(self, acc.field.name, acc.field.default)
            if value == acc.field.default:
                continue

            attrs.append(f"{acc.field.name}={value!r}")

        return f"{cls.__name__}({', '.join(attrs)})"

    return _repr


def _is_classvar(type_: Any) -> bool:
    origin = get_origin(type_)
    if origin is ClassVar:
        return True
    elif origin is Annotated:
        wrapped, *_ = get_args(type_)
        if get_origin(wrapped) is ClassVar:
            return True

    return False


def create_accessors(cls, *, parent_init: bool = True, parent_repr: bool = True) -> list[Accessor]:
    accessors = []

    for attr, type_ in get_type_hints(
        cls, include_extras=True, localns={cls.__name__: cls}
    ).items():
        if attr == "_raw" or _is_classvar(type_):
            continue

        default = getattr_static(cls, attr, MISSING)

        if isinstance(default, Field):
            model_field = default
        elif hasattr(default, "field"):
            # inherited field from an accessor
            model_field = default.field
        else:
            model_field = Field(default_value=default)

        if model_field._key is None:
            model_field._key = snake_to_title_case(attr)

        model_field.name = attr
        model_field.type_ = type_
        if model_field.init is None:
            model_field.init = parent_init

        if model_field.repr_ is None:
            model_field.repr_ = parent_repr

        accessor, metadata = lookup_accessor_by_field(model_field)
        if accessor is None:
            raise ValueError(f"no accessor registered for type {type_!r}")

        if metadata:
            if model_field.metadata is not None:
                model_field.metadata |= metadata
            else:
                model_field.metadata = metadata

        accessors.append(accessor(model_field))

    return accessors


@dataclass_transform(field_specifiers=(field,))
def dictmodel(
    _cls: type[_T] | None = None, *, init: bool = True, repr_: bool = True, kw_only: bool = False
):
    def wrapper(cls: type[_T]) -> type[_T]:
        if not issubclass(cls, PdfModel):
            raise TypeError("cls must be a subclass of PdfModel")

        accessors = create_accessors(cls, parent_init=init, parent_repr=repr_)

        positional_init_args = ["self"]
        kw_only_init_args: list[str] = []
        default_map: dict[str, Any] = {}

        for accessor in accessors:
            assert accessor.field.name is not None

            setattr(cls, accessor.field.name, accessor)

            if not accessor.field.init:
                continue

            init_arg_string = accessor.field.name
            if accessor.field.default_factory is not MISSING:
                init_arg_string += " = HAS_DEFAULT_FACTORY"
            elif accessor.field.default_value is not MISSING:
                default_map[accessor.field.name] = accessor.field.default
                init_arg_string += f" = _dflt[{accessor.field.name!r}]"

            if kw_only or accessor.field.kw_only:
                kw_only_init_args.append(init_arg_string)
            else:
                positional_init_args.append(init_arg_string)

        if kw_only_init_args:
            positional_init_args.append("*")

        init_args = positional_init_args + kw_only_init_args

        required_subcls_args: list[str] = []
        for acc in getattr(cls, "__accessors__", []):
            if not acc.field.init:
                continue

            if acc.field.default is not MISSING or acc.field.kw_only:
                required_subcls_args.append(f"{acc.field.name}={acc.field.name}")
            else:
                required_subcls_args.append(acc.field.name)

        init_fn_body = [
            f"def __init__({', '.join(init_args)}):",
            f"    super({cls.__name__}, self).__init__({', '.join(required_subcls_args)})",
        ]

        for acc in accessors:
            if not acc.field.init or not acc.field.name:
                continue

            fname = acc.field.name
            if (df := acc.field.default_factory) is not MISSING and callable(df):
                default_map[fname] = df()
                init_fn_body.append(
                    f"    self.{fname} = "
                    f"{fname} if {fname} is not HAS_DEFAULT_FACTORY else _dflt[{fname!r}]\n"
                )
            else:
                init_fn_body.append(f"    self.{fname} = {fname}\n")

        repr_fn = build_repr(cls, [acc for acc in accessors if acc.field.repr_])
        namespace = {}

        if "__post_init__" in cls.__dict__:
            init_fn_body.append("    self.__post_init__()")

        exec(
            "\n".join(init_fn_body),
            {cls.__name__: cls, "_dflt": default_map, "HAS_DEFAULT_FACTORY": HAS_DEFAULT_FACTORY},
            namespace,
        )

        if init and "__init__" not in cls.__dict__:
            cls.__init__ = namespace["__init__"]
            cls.__init__.__name__ = "__init__"
            cls.__init__.__qualname__ = f"{cls.__qualname__}.__init__"

        if repr_ and "__repr__" not in cls.__dict__:
            cls.__repr__ = repr_fn
            cls.__repr__.__name__ = "__repr__"
            cls.__repr__.__qualname__ = f"{cls.__qualname__}.__repr__"

        setattr(cls, "__accessors__", accessors)

        return cls

    return wrapper(_cls) if callable(_cls) else wrapper
