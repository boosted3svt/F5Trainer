from io import StringIO

import pytest
from prompt_toolkit.document import Document

from simulator.cli.parser import Atom, CommandError, Group, Incomplete, MAX_DEPTH, parse
from simulator.cli.registry import Arguments, Context, Operation, Result, fields, word
from simulator.cli.shell import ShellCompleter, build_registry, replay


def test_lossless_structure_and_order():
    source = """edit lab key { k 'a } b' k { x "two
lines" } }"""
    _, _, _, group = parse(source)
    assert isinstance(group, Group)
    first, value, repeated, inner = group.items
    assert first.value == repeated.value == "k"
    assert value.raw == "'a } b'" and value.value == "a } b"
    quoted = inner.items[1]
    assert source[quoted.span.start:quoted.span.end] == quoted.raw
    assert quoted.value == "two\nlines"
    assert source[group.span.start:group.span.end] == source[source.index("{"):]
    assert parse('""')[0].value == ""
    assert parse(r'"a\"b"')[0].value == r'a\"b'


@pytest.mark.parametrize("source", ["a {", "a { { }", "a 'abc", 'a "open'])
def test_incomplete(source):
    with pytest.raises(Incomplete) as error:
        parse(source)
    assert error.value.span


@pytest.mark.parametrize("source", ["a }", "{\n}}", "x\x00", '"\x1b"', "a" * 17000,
                                    "{" * (MAX_DEPTH + 1) + "}" * (MAX_DEPTH + 1)])
def test_malformed_or_over_limit(source):
    with pytest.raises(CommandError) as error:
        parse(source)
    assert not isinstance(error.value, Incomplete)


def test_bad_delimiter_location():
    with pytest.raises(CommandError) as error:
        parse("a {\nx } }")
    assert (error.value.span.line, error.value.span.column) == (2, 5)


def make_registry():
    registry = build_registry()
    calls = []

    def select_count(node):
        value = word(node)
        if value not in ("1", "2"):
            raise CommandError("expected test count", node.span)
        return int(value)

    def apply(context, bound):
        calls.append(bound)
        return Result("bound")

    def edit_action(node):
        if not isinstance(node, Atom) or node.raw != "add":
            raise CommandError("unexpected test edit action", node.span)
        return node.value

    nested = Arguments((word,), {"count": (select_count,)})
    args = Arguments((word,), {"entries": (edit_action, fields(nested)), "verbose": ()})
    registry.register(Operation("edit", ("lab", "nested", "widget"), args, apply))
    return registry, calls


def test_descriptor_binds_full_and_relative_multiline_commands():
    registry, calls = make_registry()
    script = """edit lab nested widget /a/b entries add { 'sample key' count 2 } verbose
cd /lab/nested
edit widget /a/b entries add {
'sample key' count 2 } verbose
pwd
"""
    out, err = StringIO(), StringIO()
    assert replay(script.splitlines(), registry, out, err) == 0
    assert err.getvalue() == ""
    assert out.getvalue().splitlines() == ["bound", "bound", "/lab/nested"]
    first, second = calls
    assert first == second
    assert first.positional == ("/a/b",)
    action, entry = first.options["entries"]
    assert action == "add"
    assert entry.positional == ("sample key",)
    assert entry.options["count"] == (2,)
    assert first.options["verbose"] == ()


@pytest.mark.parametrize("tail", ["", "x bogus", "x entries", "x entries add flat",
                                  "x entries bogus {}", "x entries add { k count other }",
                                  "x entries add { k bogus }", "x verbose verbose"])
def test_invalid_binding_never_invokes_handler(tail):
    registry, calls = make_registry()
    with pytest.raises(CommandError):
        registry.execute(parse("edit lab nested widget " + tail), Context())
    assert calls == []


def test_ambiguous_and_duplicate_routes():
    registry, _ = make_registry()
    op = Operation("edit", ("widget",), Arguments(), lambda *_: Result())
    registry.register(op)
    with pytest.raises(ValueError, match="duplicate"):
        registry.register(op)
    with pytest.raises(CommandError, match="ambiguous"):
        registry.execute(parse("edit widget"), Context(("lab", "nested")))


def test_help_completion_and_navigation_share_context():
    registry, _ = make_registry()
    ctx = Context()
    complete = ShellCompleter(registry, ctx)

    def suggestions(source):
        return [c.text for c in complete.get_completions(Document(source), None)]

    assert suggestions("ed") == ["edit"]
    assert suggestions("edit lab ") == ["nested"]
    assert suggestions("cd /lab/") == ["/lab/nested"]
    for line in ["cd lab", "cd nested", "cd ..", "cd nested"]:
        registry.execute(parse(line), ctx)
    assert suggestions("edit w") == ["widget"]
    assert "edit widget" in registry.execute(parse("?"), ctx).text.splitlines()
    with pytest.raises(CommandError):
        registry.execute(parse("cd ../unknown"), ctx)
    assert ctx.module == ("lab", "nested")
    assert suggestions("edit {") == []


@pytest.mark.parametrize("command", ["exit", "quit"])
def test_exit_and_no_evaluation(command):
    out, err = StringIO(), StringIO()
    status = replay(["!id", "pwd", command, "unsupported"], build_registry(), out, err)
    assert status == 1
    assert out.getvalue() == "/\n"
    assert err.getvalue().count("unsupported command") == 1


def test_recovery_and_eof_diagnostic():
    out, err = StringIO(), StringIO()
    status = replay(["}", "cd /ltm", "pwd", "edit {"], build_registry(), out, err)
    assert status == 1 and out.getvalue() == "/ltm\n"
    assert "at 1:1" in err.getvalue() and "unclosed block" in err.getvalue()


def test_help_includes_available_options_and_context():
    registry = build_registry()
    registry.register(Operation("show", ("lab", "fixture"), Arguments(
        (word,), {"details": ()}, optional_positional=1), lambda *_: Result()))
    context = Context(("lab",))
    text = registry.execute(parse("help"), context).text
    assert "show fixture [<text>] — options details" in text
    assert "show lab fixture [<text>] — options details" in text
    assert "show fixture" in registry.execute(parse("?"), context).text.splitlines()
