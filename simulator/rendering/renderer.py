"""Trusted formatting profiles receive only detached projections."""
import json
from collections.abc import Callable
from dataclasses import dataclass

from .results import Configuration, Diagnostic, Operational, Text


class RenderError(ValueError):
    pass


@dataclass(frozen=True)
class Rendered:
    text: str
    error: bool = False


def _identity(key) -> str:
    return json.dumps([list(key.scope), key.kind, key.name, list(key.parents)])


def _configuration(view: Configuration) -> str:
    rows = [f"{field.name} {field.value}" for field in view.fields]
    if view.one_line:
        return f"{_identity(view.key)} {{ {' '.join(rows)} }}"
    body = "".join(f"  {row}\n" for row in rows)
    return f"{_identity(view.key)} {{\n{body}}}"


def _operational(view: Operational) -> str:
    rows = "".join(f"\n  {field.name}: {field.value}" for field in view.fields)
    return _identity(view.key) + rows


def _diagnostic(view: Diagnostic) -> str:
    point = f" at {view.line}:{view.column}" if view.line is not None else ""
    return f"Simulator error{point}: {view.message}"


class Renderer:
    def __init__(self):
        self._formats: dict[tuple[str, type], Callable] = {}
        for kind, formatter in ((Configuration, _configuration), (Operational, _operational),
                                (Diagnostic, _diagnostic), (Text, lambda v: v.value)):
            self.register("simulator", kind, formatter)

    def register(self, profile: str, kind: type, formatter: Callable) -> None:
        key = (profile, kind)
        if key in self._formats:
            raise ValueError(f"duplicate formatter {key}")
        self._formats[key] = formatter

    def render(self, view: object, profile: str = "simulator") -> Rendered:
        formatter = self._formats.get((profile, type(view)))
        if formatter is None:
            raise RenderError(f"missing formatter for {profile!r} / {type(view).__name__}")
        return Rendered(formatter(view), isinstance(view, Diagnostic))
