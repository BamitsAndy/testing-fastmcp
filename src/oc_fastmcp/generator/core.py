"""Analyse a module's functions and turn each into a FastMCP ``Tool``.

Two paths:
- **Typed** functions (every parameter and the return annotated, no positional-only
  parameters, no overrides): registered as they are, behind a ``functools.wraps`` error
  wrapper, so the schema is exactly what ``@mcp.tool`` would produce.
- **Everything else** (untyped stdlib code, positional-only builtins): a synthesised wrapper
  with an explicit ``__signature__`` whose parameters are all passable by name, with types
  resolved from overrides, annotations, name hints, defaults and fallbacks.
"""

import dataclasses
import fnmatch
import functools
import inspect
import re
import types
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any, Literal, TypedDict, get_args

from fastmcp.exceptions import ToolError
from fastmcp.tools import Tool
from mcp.types import ToolAnnotations

P = inspect.Parameter
EMPTY = inspect.Parameter.empty
PRIMITIVES = (bool, int, float, str)
DescriptionMode = Literal["full", "summary"]


class ToolOverride(TypedDict, total=False):
    """Per-function adjustments, keyed by the function's name in the module."""

    name: str
    description: str
    params: dict[str, Any]
    returns: Any


@dataclasses.dataclass
class ToolPlan:
    """What the generator decided for one function (used by the CLI and tests)."""

    source: str
    name: str
    params: dict[str, Any]
    returns: Any
    synthesised: bool


@dataclasses.dataclass
class GenerationResult:
    tools: list[Tool]
    plans: list[ToolPlan]
    skipped: dict[str, str]
    warnings: list[str]


# --------------------------------------------------------------------------- discovery


def _is_routine(obj: object) -> bool:
    return inspect.isfunction(obj) or inspect.isbuiltin(obj)


def candidate_names(module: types.ModuleType) -> list[str]:
    """``__all__`` if the module has one, else its public routines defined in the module."""
    names = getattr(module, "__all__", None)
    if names is not None:
        return list(names)
    return [
        name
        for name, obj in vars(module).items()
        if not name.startswith("_")
        and _is_routine(obj)
        and getattr(obj, "__module__", None) == module.__name__
    ]


def select(
    names: Sequence[str], include: Sequence[str] | None, exclude: Sequence[str]
) -> list[str]:
    """Apply fnmatch ``include`` / ``exclude`` globs."""
    chosen = []
    for name in names:
        if include and not any(fnmatch.fnmatchcase(name, g) for g in include):
            continue
        if any(fnmatch.fnmatchcase(name, g) for g in exclude):
            continue
        chosen.append(name)
    return chosen


# --------------------------------------------------------------------------- types


def _allows_none(tp: Any) -> bool:
    return tp is Any or tp is None or tp is types.NoneType or types.NoneType in get_args(tp)


def type_name(tp: Any) -> str:
    """Readable name for a type annotation."""
    if tp is Any:
        return "Any"
    if isinstance(tp, type) and not get_args(tp):
        return tp.__name__
    return re.sub(r"\b(?:[A-Za-z_]\w*\.)+(?=[A-Za-z_])", "", repr(tp))  # drop module paths


def _signature(fn: Callable) -> inspect.Signature:
    try:
        return inspect.signature(fn, eval_str=True)
    except NameError:  # a string annotation that can't be resolved
        return inspect.signature(fn)


def summary(doc: str | None) -> str:
    """The first paragraph of a docstring."""
    text = inspect.cleandoc(doc or "")
    return text.split("\n\n", 1)[0].strip()


def coerce_result(value: Any) -> Any:
    """Make a result JSON-friendly: namedtuples and dataclasses → dicts, tuples and sets →
    lists, Fraction / Decimal → float. Applied recursively."""
    if isinstance(value, tuple) and hasattr(value, "_asdict"):
        return {k: coerce_result(v) for k, v in value._asdict().items()}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return coerce_result(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {k: coerce_result(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [coerce_result(v) for v in value]
    if isinstance(value, (Fraction, Decimal)):
        return float(value)
    return value


# --------------------------------------------------------------------------- wrappers


def _error_wrapper(fn: Callable, errors: tuple[type[BaseException], ...]) -> Callable:
    """Same signature as ``fn``; listed exceptions become ToolError."""
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(*args, **kwargs):
            try:
                return await fn(*args, **kwargs)
            except errors as exc:
                raise ToolError(str(exc)) from exc

        return async_wrapper

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except errors as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


def _synthesise(
    fn: Callable,
    name: str,
    sig: inspect.Signature,
    param_types: dict[str, Any],
    returns: Any,
    doc: str,
    errors: tuple[type[BaseException], ...],
) -> Callable:
    """A wrapper whose parameters can all be passed by name, calling ``fn`` correctly."""
    positional = [p for p in sig.parameters.values() if p.kind == P.POSITIONAL_ONLY]
    params = [
        P(
            p.name,
            P.KEYWORD_ONLY if p.kind == P.KEYWORD_ONLY else P.POSITIONAL_OR_KEYWORD,
            default=p.default,
            annotation=param_types[p.name],
        )
        for p in sig.parameters.values()
    ]

    def call(kwargs: dict[str, Any]) -> Any:
        # Positional-only args go back positionally, up to the last one supplied; a gap
        # before it is filled with that parameter's default.
        present = [i for i, p in enumerate(positional) if p.name in kwargs]
        last = present[-1] if present else -1
        args = [kwargs.pop(p.name, p.default) for p in positional[: last + 1]]
        try:
            return fn(*args, **kwargs)
        except errors as exc:
            raise ToolError(str(exc)) from exc

    if inspect.iscoroutinefunction(fn):

        async def wrapper(**kwargs):
            return coerce_result(await call(kwargs))
    else:

        def wrapper(**kwargs):
            return coerce_result(call(kwargs))

    wrapper.__signature__ = inspect.Signature(params, return_annotation=returns)
    wrapper.__annotations__ = {p.name: p.annotation for p in params} | {"return": returns}
    wrapper.__name__ = wrapper.__qualname__ = name
    wrapper.__doc__ = doc
    wrapper.__module__ = getattr(fn, "__module__", None) or __name__
    return wrapper


# --------------------------------------------------------------------------- generation


def generate_tools(
    module: types.ModuleType,
    *,
    include: Sequence[str] | None = None,
    exclude: Sequence[str] = (),
    prefix: str = "",
    type_hints: Mapping[str, Any] | None = None,
    default_type: Any = None,
    returns: Mapping[str, Any] | None = None,
    default_return: Any = None,
    overrides: Mapping[str, ToolOverride] | None = None,
    errors: tuple[type[BaseException], ...] = (ValueError, TypeError),
    description: DescriptionMode = "full",
    tags: set[str] | None = None,
    annotations: ToolAnnotations | Mapping[str, Any] | None = None,
) -> GenerationResult:
    """Build one Tool per selected function of ``module``. See ``ModuleProvider``."""
    type_hints, returns, overrides = (
        dict(type_hints or {}),
        dict(returns or {}),
        dict(overrides or {}),
    )
    if isinstance(annotations, Mapping):
        annotations = ToolAnnotations.model_validate(dict(annotations))
    names = select(candidate_names(module), include, exclude)
    unknown = set(overrides) - set(names)
    if unknown:
        raise ValueError(f"Overrides for functions that are not generated: {sorted(unknown)}")

    result = GenerationResult(tools=[], plans=[], skipped={}, warnings=[])
    for source in names:
        fn = getattr(module, source, None)
        if not _is_routine(fn):
            result.skipped[source] = f"not a function ({type(fn).__name__})"
            continue
        try:
            sig = _signature(fn)
        except (ValueError, TypeError):
            result.skipped[source] = "no inspectable signature"
            continue
        variadic = [
            p for p in sig.parameters.values() if p.kind in (P.VAR_POSITIONAL, P.VAR_KEYWORD)
        ]
        if variadic:
            result.skipped[source] = f"variadic parameter {variadic[0]} (MCP needs named arguments)"
            continue

        override = overrides.get(source, {})
        name = override.get("name", prefix + source)
        doc = inspect.getdoc(fn) or ""
        desc = override.get("description") or (summary(doc) if description == "summary" else None)
        param_overrides = override.get("params", {})
        unknown_params = set(param_overrides) - set(sig.parameters)
        if unknown_params:
            raise ValueError(f"{source}: overrides for unknown parameters {sorted(unknown_params)}")

        typed = all(p.annotation is not EMPTY for p in sig.parameters.values())
        typed = typed and sig.return_annotation is not EMPTY
        posonly = any(p.kind == P.POSITIONAL_ONLY for p in sig.parameters.values())
        adjusted = bool(param_overrides) or "returns" in override or source in returns

        if typed and not posonly and not adjusted:
            fn_to_register = _error_wrapper(fn, errors)
            param_types = {p.name: p.annotation for p in sig.parameters.values()}
            return_type = sig.return_annotation
            synthesised = False
        else:
            param_types = {}
            for p in sig.parameters.values():
                if p.name in param_overrides:
                    tp = param_overrides[p.name]
                elif p.annotation is not EMPTY:
                    tp = p.annotation
                elif p.name in type_hints:
                    tp = type_hints[p.name]
                elif p.default is not EMPTY and isinstance(p.default, PRIMITIVES):
                    tp = type(p.default)
                elif default_type is not None:
                    tp = default_type
                else:
                    tp = Any
                    result.warnings.append(f"{source}({p.name}): no type found, using Any")
                if p.default is None and not _allows_none(tp):
                    tp = tp | None
                param_types[p.name] = tp
            if "returns" in override:
                return_type = override["returns"]
            elif source in returns:
                return_type = returns[source]
            elif sig.return_annotation is not EMPTY:
                return_type = sig.return_annotation
            elif default_return is not None:
                return_type = default_return
            else:
                return_type = Any
                result.warnings.append(f"{source}: no return type, so no structured output")
            text = desc if desc is not None else doc
            fn_to_register = _synthesise(fn, name, sig, param_types, return_type, text, errors)
            synthesised = True

        tool = Tool.from_function(
            fn_to_register, name=name, description=desc, tags=tags, annotations=annotations
        )
        result.tools.append(tool)
        result.plans.append(ToolPlan(source, name, param_types, return_type, synthesised))
    return result
