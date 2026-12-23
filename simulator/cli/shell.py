"""Single-trainee local shell and replay entry point."""
import os
import argparse
from pathlib import Path
import sys
from collections.abc import Iterable, Iterator
from typing import TextIO

from prompt_toolkit import PromptSession
from prompt_toolkit.key_binding import KeyBindings

from simulator.rendering.results import Diagnostic, Text
from simulator.rendering.renderer import Rendered, RenderError
from simulator.engine.state import StateError, StorageBusy

from .completion import ShellCompleter
from . import bash
from .simulation import prompt as simulation_prompt
from .help import usage
from .parser import Atom, CommandError, Incomplete, parse
from .registry import Arguments, Bound, Context, Operation, Registry, Result, word


def location(parts: tuple[str, ...]) -> str:
    return "/" + "/".join(parts)


def build_registry() -> Registry:
    registry = Registry()
    # Module navigation only. These names do not advertise any object operations.
    for name in ("ltm", "net", "sys", "auth", "cm"):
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
        lines = sorted({usage(path, operation) for path, operation in registry.routes(context)})
        return Result("Simulator command usage (Tab shows available values)\n" + "\n".join(lines))

    def commands(context: Context, args: Bound) -> Result:
        paths = sorted({" ".join(path) for path, _ in registry.routes(context)})
        return Result("\n".join(paths))

    def leave(context: Context, args: Bound) -> Result:
        return Result(exit_requested=True)

    registry.register(Operation("cd", (), Arguments((word,)), cd))
    for name, handler in (("pwd", pwd), ("help", help_text), ("?", commands),
                          ("exit", leave), ("quit", leave)):
        registry.register(Operation(name, (), Arguments(), handler))
    return registry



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


class SessionCompleter(ShellCompleter):
    def get_completions(self, document, complete_event):
        try:
            if self.context.shell == "bash":
                yield from bash.completions(document,self.registry,self.context,complete_event)
            else:
                yield from super().get_completions(document,complete_event)
        except StorageBusy:
            return


def record_input_error(registry, source, context, error, stream):
    if registry.input_error:
        try:
            registry.input_error(source, context, error)
        except StateError as failure:
            print(diagnostic(CommandError(str(failure)), registry), file=stream)


def replay(lines: Iterable[str], registry: Registry, out: TextIO, err: TextIO, *, peers=None) -> int:
    context = Context()
    pending = ""
    failed = False
    incomplete = None
    for line in lines:
        if peers:
            registry = peers.registry
        pending += line.rstrip("\r\n")
        nodes = None
        try:
            if context.shell == "bash":
                nodes = ()
                result = bash.execute(pending,registry,context)
            else:
                nodes = parse(pending)
                result = registry.execute(nodes,context)
        except Incomplete as error:
            incomplete = error
            pending += "\n"
            continue
        except CommandError as error:
            if nodes is None:
                record_input_error(registry, pending, context, error, err)
            print(diagnostic(error, registry), file=err)
            failed = True
        except StateError as error:
            print(diagnostic(CommandError(str(error)), registry), file=err)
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
        record_input_error(registry, pending, context, incomplete, err)
        print(diagnostic(incomplete, registry), file=err)
        failed = True
    return int(failed)


def interactive(registry: Registry, *, peers=None) -> int:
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

    completer = SessionCompleter(registry, context)

    @keys.add("tab")
    def tab(event):
        buffer = event.current_buffer
        if buffer.complete_state:
            buffer.complete_next()
            return
        candidates = list(completer.get_completions(buffer.document, None))
        prefix = buffer.document.text_before_cursor
        if len(candidates) == 1 and candidates[0].text and prefix and not prefix[-1].isspace():
            buffer.apply_completion(candidates[0])
        elif candidates:
            buffer.start_completion(select_first=False)

    session = PromptSession(multiline=True, key_bindings=keys,
                            completer=completer,
                            refresh_interval=1.0,
                            complete_while_typing=False, prompt_continuation="... ")
    print("F5Trainer simulation · TMOS 17.x training")
    while True:
        nodes = None
        source = ""
        try:
            hostname = "bigip-sim"
            if peers:
                registry = completer.registry = peers.registry
                hostname = peers.hostname
            # Callable messages refresh while the trainee is idle, so a GUI
            # pause/resume is visible without submitting or losing typed input.
            source = session.prompt(lambda: simulation_prompt(registry, context, hostname))
            if context.shell == "bash":
                nodes = ()
                result = bash.execute(source,registry,context)
            else:
                nodes = parse(source)
                result = registry.execute(nodes,context)
            rendered = output(result, registry)
            if rendered.text:
                print(rendered.text, file=sys.stderr if rendered.error else sys.stdout)
            if result.exit_requested:
                return 0
        except CommandError as error:
            if nodes is None:
                record_input_error(registry, source, context, error, sys.stderr)
            print(diagnostic(error, registry), file=sys.stderr)
        except StateError as error:
            print(diagnostic(CommandError(str(error)), registry), file=sys.stderr)
        except KeyboardInterrupt:
            continue
        except EOFError:
            if context.shell == "bash":
                context.shell = "tmsh"
                continue
            return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="F5Trainer local simulation")
    parser.add_argument("--database", type=Path, help="host-selected persistent exercise database")
    parser.add_argument("--ssh-login", action="store_true", help="require interactive SSH shell login")
    parser.add_argument("--peer", help="starting device in a paired exercise")
    args = parser.parse_args()
    if args.peer and not args.database:
        parser.error("--peer requires --database")
    if args.ssh_login and (os.environ.get("SSH_ORIGINAL_COMMAND") or
                           not sys.stdin.isatty() or not sys.stdout.isatty()):
        print("Simulator SSH access requires an interactive shell login.", file=sys.stderr)
        return 1
    registry = build_registry()
    peers = None
    if args.database:
        from simulator.appliance import open_repository
        from simulator.engine.state import StateError
        from .peers import TraineeSession
        try:
            peers = TraineeSession(open_repository(args.database), args.peer)
            registry = peers.registry
        except StateError as error:
            print(f"Simulator error: {error}", file=sys.stderr)
            return 1
    if sys.stdin.isatty() and sys.stdout.isatty():
        return interactive(registry, peers=peers)
    return replay(sys.stdin, registry, sys.stdout, sys.stderr, peers=peers)
