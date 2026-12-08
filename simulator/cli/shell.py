"""Single-trainee local shell and replay entry point."""
import os
import argparse
from pathlib import Path
import sys
from collections.abc import Iterable, Iterator
from typing import TextIO

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.key_binding import KeyBindings

from simulator.rendering.results import Diagnostic, Text
from simulator.rendering.renderer import Rendered, RenderError

from .parser import Atom, CommandError, Incomplete, parse
from .registry import Arguments, Bound, Context, Operation, Registry, Result, word


def location(parts: tuple[str, ...]) -> str:
    return "/" + "/".join(parts)


def build_registry() -> Registry:
    registry = Registry()
    # Module navigation only. These names do not advertise any object operations.
    for name in ("ltm", "net", "sys", "auth", "cm", "gtm"):
        registry.register_module((name,))

    def cd(context: Context, args: Bound) -> Result:
        target = args.positional[0]
        if not target:
            raise CommandError("empty module path")
        if target.startswith("/") and registry.scope_exists is not None:
            candidate = tuple(part for part in target.split("/") if part)
            if candidate and registry.scope_exists(candidate):
                context.scope = candidate
                return Result()
        parts = [] if target.startswith("/") else list(context.module)
        for component in target.split("/"):
            if component in ("", "."):
                continue
            if component == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(component)
                if tuple(parts) not in registry.modules:
                    raise CommandError("unknown simulator module")
        context.module = tuple(parts)
        return Result()

    def pwd(context: Context, args: Bound) -> Result:
        return Result(location(context.module or (() if context.scope == ("Common",) else context.scope)))

    def help_text(context: Context, args: Bound) -> Result:
        paths = sorted({" ".join(path) for path, _ in registry.routes(context)})
        return Result("\n".join(paths))

    def leave(context: Context, args: Bound) -> Result:
        return Result(exit_requested=True)

    registry.register(Operation("cd", (), Arguments((word,)), cd))
    for name, handler in (("pwd", pwd), ("help", help_text), ("?", help_text),
                          ("exit", leave), ("quit", leave)):
        registry.register(Operation(name, (), Arguments(), handler))
    return registry


class ShellCompleter(Completer):
    def __init__(self, registry: Registry, context: Context):
        self.registry = registry
        self.context = context

    def get_completions(self, document: Document, complete_event) -> Iterator[Completion]:
        prefix = document.text_before_cursor
        try:
            nodes = list(parse(prefix))
        except CommandError:
            return
        partial = ""
        if nodes and nodes[-1].span.end == len(prefix):
            last = nodes.pop()
            if not isinstance(last, Atom) or last.quoted:
                return
            partial = last.value
        if any(not isinstance(node, Atom) or node.quoted for node in nodes):
            return
        words = tuple(node.value for node in nodes)
        if words == ("cd",):
            if partial.startswith("/"):
                choices = {location(path) for path in self.registry.modules}
            else:
                base = self.context.module
                choices = {"/".join(path[len(base):]) for path in self.registry.modules
                           if path[:len(base)] == base and len(path) > len(base)}
                choices.update(("/", ".."))
        else:
            choices = {path[len(words)] for path, _ in self.registry.routes(self.context)
                       if len(path) > len(words) and path[:len(words)] == words}
            if self.registry.object_names is not None:
                for route, operation in self.registry.routes(self.context):
                    if route == words and operation.object_kind:
                        choices.update(self.registry.object_names(operation.object_kind, self.context))
        for choice in sorted(choices):
            if choice.startswith(partial):
                yield Completion(choice, start_position=-len(partial),
                                 display_meta="available components" if words == ("list", "ltm") else "")


def output(result: Result, registry: Registry) -> Rendered:
    try:
        view = result.view if result.view is not None else Text(result.text)
        return registry.renderer.render(view, result.profile)
    except RenderError as error:
        return registry.renderer.render(Diagnostic(str(error)))


def diagnostic(error: CommandError, registry: Registry) -> str:
    span = error.span
    view = Diagnostic(str(error), span.line if span else None, span.column if span else None)
    return registry.renderer.render(view).text


def replay(lines: Iterable[str], registry: Registry, out: TextIO, err: TextIO) -> int:
    context = Context()
    pending = ""
    failed = False
    incomplete = None
    for line in lines:
        pending += line.rstrip("\r\n")
        try:
            result = registry.execute(parse(pending), context)
        except Incomplete as error:
            incomplete = error
            pending += "\n"
            continue
        except CommandError as error:
            print(diagnostic(error, registry), file=err)
            failed = True
        else:
            rendered = output(result, registry)
            failed = failed or rendered.error
            if rendered.text:
                print(rendered.text, file=err if rendered.error else out)
            if result.exit_requested:
                break
        pending = ""
        incomplete = None
    if incomplete:
        print(diagnostic(incomplete, registry), file=err)
        failed = True
    return int(failed)


def interactive(registry: Registry) -> int:
    context = Context()
    keys = KeyBindings()

    @keys.add("enter")
    def enter(event):
        buffer = event.current_buffer
        try:
            parse(buffer.text)
        except Incomplete:
            buffer.insert_text("\n")
            return
        except CommandError:
            pass  # Submit to the common execution path for the diagnostic.
        buffer.validate_and_handle()

    completer = ShellCompleter(registry, context)

    @keys.add("tab")
    def tab(event):
        buffer = event.current_buffer
        if buffer.complete_state:
            buffer.complete_next()
            return
        candidates = list(completer.get_completions(buffer.document, None))
        prefix = buffer.document.text_before_cursor
        if len(candidates) == 1 and prefix and not prefix[-1].isspace():
            buffer.apply_completion(candidates[0])
        elif candidates:
            buffer.start_completion(select_first=False)

    session = PromptSession(multiline=True, key_bindings=keys,
                            completer=completer,
                            complete_while_typing=False, prompt_continuation="... ")
    print("F5Trainer simulation · TMOS 17.x training")
    while True:
        try:
            source = session.prompt(f"trainee@(bigip-sim)({location(context.module)})(tmos)# ")
            result = registry.execute(parse(source), context)
            rendered = output(result, registry)
            if rendered.text:
                print(rendered.text, file=sys.stderr if rendered.error else sys.stdout)
            if result.exit_requested:
                return 0
        except CommandError as error:
            print(diagnostic(error, registry), file=sys.stderr)
        except KeyboardInterrupt:
            continue
        except EOFError:
            return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="F5Trainer local simulation")
    parser.add_argument("--database", type=Path, help="host-selected persistent exercise database")
    parser.add_argument("--ssh-login", action="store_true", help="require interactive SSH shell login")
    args = parser.parse_args()
    if args.ssh_login and (os.environ.get("SSH_ORIGINAL_COMMAND") or
                           not sys.stdin.isatty() or not sys.stdout.isatty()):
        print("Simulator SSH access requires an interactive shell login.", file=sys.stderr)
        return 1
    registry = build_registry()
    if args.database:
        from simulator.modules.ltm.commands import open_repository, register as register_commands
        from simulator.engine.state import StateError
        from simulator.modules.ltm.views import register
        try:
            repository = open_repository(args.database)
            register(registry, repository)
            register_commands(registry, repository)
        except StateError as error:
            print(f"Simulator error: {error}", file=sys.stderr)
            return 1
    if sys.stdin.isatty() and sys.stdout.isatty():
        return interactive(registry)
    return replay(sys.stdin, registry, sys.stdout, sys.stderr)
