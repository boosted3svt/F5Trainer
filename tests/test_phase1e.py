from io import StringIO

import pytest

from simulator.cli.registry import Arguments, Operation, Result
from simulator.cli.shell import build_registry, replay
from simulator.engine.repository import Repository
from simulator.engine.state import ObjectKey, Origin, Property
from simulator.rendering.renderer import Renderer, RenderError
from simulator.rendering.results import (Configuration, Diagnostic, Display, Field,
                                         Operational, configuration)

KEY = ObjectKey(("lab",), "sample", "one")


@pytest.mark.parametrize("policy,names", [
    (Display.CONFIGURED, ["explicit"]),
    (Display.ALL, ["inherited", "unknown", "default", "explicit"]),
    (Display.NON_DEFAULT, ["inherited", "explicit"]),
])
def test_order_and_origin_policy(policy, names):
    props = {name: Property(value, origin) for name, value, origin in [
        ("explicit", 0, Origin.EXPLICIT), ("default", 0, Origin.DEFAULT),
        ("inherited", "base", Origin.INHERITED), ("unknown", None, Origin.UNKNOWN)]}
    view = configuration(KEY, props, order=("inherited", "unknown", "default", "explicit"),
                         display=policy)
    assert [f.name for f in view.fields] == names


def test_detachment_and_line_formats():
    props = {"quoted": Property(["line\n", '{"value"}'])}
    view = configuration(KEY, props, order=("quoted",))
    props["quoted"].value.append("changed")
    renderer = Renderer()
    text = renderer.render(view).text
    assert text == '[["lab"], "sample", "one", []] {\n  quoted ["line\\n","{\\"value\\"}"]\n}'
    single = configuration(KEY, {"zero": Property(0)}, order=("zero",), one_line=True)
    assert renderer.render(single).text.endswith("{ zero 0 }")
    assert "\n" not in renderer.render(single).text


def test_profiles_errors_and_no_silent_fallback():
    renderer = Renderer()
    renderer.register("lab", Operational, lambda view: view.fields[0].value)
    assert renderer.render(Operational(KEY, (Field("state", "failed"),)), "lab").text == "failed"
    with pytest.raises(ValueError, match="duplicate"):
        renderer.register("lab", Operational, str)
    with pytest.raises(RenderError, match="missing formatter"):
        renderer.render(Configuration(KEY, ()), "lab")
    assert renderer.render(Diagnostic("bad", 2, 3)).text == "Simulator error at 2:3: bad"
    with pytest.raises(ValueError):
        Result("conflict", view=Diagnostic("bad"))


def test_config_edit_and_runtime_event_through_shell(tmp_path):
    repo = Repository(tmp_path / "world")
    with repo.edit("a") as edit:
        edit.create(KEY, {"label": Property("before")})
    registry = build_registry()

    def list_view(*_):
        with repo.read("a") as view:
            return Result(view=configuration(KEY, view.get(KEY), order=("label",)))

    def show_view(*_):
        with repo.read("a") as view:
            state = view.runtime()
            return Result(view=Operational(KEY, (
                Field("condition", state.facts.get("condition", "ready")),
                Field("count", str(state.event_cursor)),
            )))

    def change(*_):
        with repo.edit("a") as edit:
            edit.replace(KEY, {"label": Property("after")})
        return Result()

    def event(*_):
        with repo.edit("a") as edit:
            state = edit.runtime()
            state.facts["condition"] = "fault"
            state.event_cursor += 1
            edit.set_runtime(state, changed=[KEY])
        return Result()

    for verb, handler in [("inspect-config", list_view), ("inspect-runtime", show_view),
                          ("edit", change), ("event", event)]:
        registry.register(Operation(verb, ("lab", "sample"), Arguments(), handler))
    out, err = StringIO(), StringIO()
    assert replay([f"{verb} lab sample" for verb in
                   ["inspect-config", "inspect-runtime", "edit", "inspect-config",
                    "inspect-runtime", "event", "inspect-config", "inspect-runtime"]],
                  registry, out, err) == 0
    text = out.getvalue()
    assert text.count('label "before"') == 1
    assert text.count('label "after"') == 2
    assert text.count("condition: ready") == 2
    assert text.count("count: 0") == 2
    assert text.count("condition: fault") == text.count("count: 1") == 1
    with repo.read("a") as view:
        before = view.records(), view.runtime().pack(), view.revision
    for _ in range(2):
        assert registry.renderer.render(list_view().view).text.endswith('label "after"\n}')
    with repo.read("a") as view:
        assert (view.records(), view.runtime().pack(), view.revision) == before
    assert not err.getvalue()


def test_diagnostics_stderr_exit_status_and_recovery():
    registry = build_registry()
    registry.register(Operation("problem", (), Arguments(),
                                lambda *_: Result(view=Diagnostic("synthetic failure"))))
    registry.register(Operation("missing", (), Arguments(),
                                lambda *_: Result(view=Configuration(KEY, ()), profile="absent")))
    out, err = StringIO(), StringIO()
    assert replay(["problem", "missing", "pwd"], registry, out, err) == 1
    assert out.getvalue() == "/\n"
    assert err.getvalue().splitlines() == [
        "Simulator error: synthetic failure",
        "Simulator error: missing formatter for 'absent' / Configuration",
    ]
