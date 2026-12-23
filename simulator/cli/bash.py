"""A simulated diagnostic shell. All work is dispatched through the registry."""
import shlex
import json
from dataclasses import replace

from prompt_toolkit.completion import Completion
from prompt_toolkit.document import Document

from .parser import CommandError, parse
from .registry import Context, Result
from .completion import ShellCompleter

FILES = ("/var/log/audit", "/var/log/ltm")
HELP = """Simulator bash commands
cat /var/log/ltm
cat /var/log/audit
tail [-n COUNT] /var/log/ltm
ping [-c COUNT] NODE_OR_IP
curl [-Ivk] [-H HEADER] URL
tmsh [COMMAND]
simpause / simrun (simulator-only exercise pause / resume)
exit
Tab completes commands, virtual log paths and configured diagnostic targets.
Diagnostics are state snapshots. Responses and log entries are synthetic."""


def words(source):
    if any(character in source for character in ("$", "`", ";", "|", ">", "<", "&")):
        raise CommandError("shell expansion, pipelines and redirection are unsupported in simulator bash")
    try:
        return shlex.split(source)
    except ValueError as error:
        raise CommandError(str(error)) from error


def execute(source, registry, context):
    raw = source.lstrip()
    if raw.startswith(("tmsh ", "tmsh\t")):
        result = registry.execute(parse(raw[4:].lstrip()),Context(scope=context.scope))
        return replace(result,exit_requested=False)
    tokens = words(source)
    if not tokens:
        return Result()
    command, *args = tokens
    if command in ("simpause", "simrun"):
        return registry.execute(parse(raw), Context(scope=context.scope))
    if command in ("exit","tmsh") and not args:
        context.shell = "tmsh"
        return Result()
    if command == "help" and not args:
        return Result(HELP)
    if command in ("cat","tail"):
        count = None
        if command == "tail":
            count = 10
            if len(args) == 3 and args[0] == "-n":
                try:
                    count = int(args[1])
                except ValueError as error:
                    raise CommandError("tail count must be an integer") from error
                if not 0 <= count <= 10000:
                    raise CommandError("tail count must be from 0 to 10000")
                args = args[2:]
        if len(args) != 1 or args[0] not in FILES:
            raise CommandError("choose /var/log/ltm or /var/log/audit")
        name = args[0].rsplit("/",1)[1]
        result = registry.execute(parse("show sys log " + name),Context(scope=context.scope))
        if count is None:
            return result
        lines = result.text.splitlines()
        if name == "audit":
            return Result("\n".join(lines[:1] + (lines[1:][-count:] if count else [])))
        return Result("\n".join(lines[-count:] if count else []))
    if command == "curl":
        return registry.execute(parse("run util " + raw),Context(scope=context.scope))
    if command == "ping":
        count = 1
        if command == "ping" and len(args) == 3 and args[0] == "-c":
            try:
                count = int(args[1])
            except ValueError as error:
                raise CommandError("ping count must be an integer") from error
            if not 1 <= count <= 100:
                raise CommandError("ping count must be from 1 to 100")
            args = args[2:]
        if len(args) != 1 or any(character.isspace() for character in args[0]):
            raise CommandError("supply one simulated diagnostic target")
        target = args[0]
        if target.startswith("-"):
            raise CommandError("unsupported simulated diagnostic option")
        result = registry.execute(parse("run util " + command + " " + shlex.quote(target)),Context(scope=context.scope))
        if command == "ping":
            header, payload = result.text.split("\n",1)
            data = json.loads(payload)
            data["requested_echoes"] = count
            data["successful_echoes"] = count if data["result"] == "available" else 0 if data["result"] == "unavailable" else None
            return Result(header + "\n" + json.dumps(data,sort_keys=True))
        return result
    raise CommandError("unsupported simulator bash command; use help")


def completions(document, registry, context, event):
    prefix = document.text_before_cursor
    if prefix.lstrip().startswith("tmsh "):
        text = prefix.lstrip()[5:]
        yield from ShellCompleter(registry,Context(scope=context.scope)).get_completions(
            Document(text),event)
        return
    if prefix.lstrip().startswith("curl "):
        yield from ShellCompleter(registry,Context(scope=context.scope)).get_completions(
            Document("run util " + prefix.lstrip()),event)
        return
    try:
        tokens = words(prefix)
    except CommandError:
        return
    partial = ""
    if prefix and not prefix[-1].isspace() and tokens:
        partial = tokens.pop()
    choices = []
    if not tokens:
        choices = ["cat","curl","exit","help","ping","tail","tmsh"]
        choices += [name for name in ("simpause", "simrun") if (name,) in registry.operations]
    elif tokens[0] in ("cat","tail"):
        if tokens[-1] == "-n":
            yield Completion("",display="<line count>",display_meta="enter an integer")
            return
        choices = list(FILES)
        if tokens == ["tail"]:
            choices.append("-n")
    elif tokens[0] in ("ping","curl"):
        if tokens[-1] == "-c":
            yield Completion("",display="<echo count>",display_meta="snapshot only")
            return
        repo = getattr(registry,"diagnostic_repository",None)
        device = getattr(registry,"diagnostic_appliance","appliance")
        if repo is not None:
            with repo.read(device) as view:
                for key, props in view.records().items():
                    if key.scope != context.scope:
                        continue
                    if key.kind == "ltm.node":
                        choices.extend([key.name,props["address"].value])
                    if key.kind == "ltm.virtual":
                        destination = props["destination"].value
                        choices.append(destination.rsplit(":",1)[0] if tokens[0]=="ping" else "http://" + destination)
        if tokens == ["ping"]:
            choices.append("-c")
    for value in sorted(set(choices)):
        if value.startswith(partial):
            yield Completion(value,start_position=-len(partial))
