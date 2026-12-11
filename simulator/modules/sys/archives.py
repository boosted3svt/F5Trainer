"""Named configuration-only archives inside the exercise database, never host UCS files."""
import re
from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.parser import CommandError
from simulator.engine.state import ObjectKey, StateError, pack_properties, unpack_properties
from simulator.engine.events import record
from simulator.modules.ltm.runtime import reconcile_configuration


def archive_name(node):
    value = word(node)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise CommandError("archive requires a simple name; host paths are unsupported")
    return value if value.endswith(".ucs") else value + ".ucs"


def register(registry, repo, appliance="appliance"):
    previous_names = registry.object_names
    def names(kind, context):
        if kind == "sys.ucs":
            with repo.read(appliance) as view:
                return list(view.runtime().facts.get("configuration-archives", {}).get(appliance, {}))
        return previous_names(kind, context) if previous_names else []
    registry.object_names = names

    def action(verb):
        def run(context, args):
            try:
                name = args.positional[0] if args.positional else None
                if verb == "list":
                    with repo.read(appliance) as view:
                        catalog = view.runtime().facts.get("configuration-archives", {}).get(appliance, {})
                        if name is not None and name not in catalog:
                            raise StateError("configuration archive does not exist")
                        names = [name] if name else sorted(catalog)
                        return Result("Simulator configuration archives (not BIG-IP-compatible UCS files)\n" +
                                      "\n".join(f"{item} : {len(catalog[item]['records'])} configured objects" for item in names))
                with repo.command():
                    if verb == "load":
                        with repo.read(appliance) as view:
                            archive = view.runtime().facts.get("configuration-archives", {}).get(appliance, {}).get(name)
                            previous = view.records()
                        if archive is None:
                            raise StateError("configuration archive does not exist")
                        if archive.get("format") != 1 or archive.get("profile") not in (repo.schema.profile, "appliance-network-v1", "appliance-network-v2"):
                            raise StateError("configuration archive format/profile requires migration")
                        rows = archive["records"]
                        records = {ObjectKey.unpack(key): unpack_properties(props) for key, props in rows}
                        if len(records) != len(rows):
                            raise StateError("duplicate archived identity")
                        repo.replace_configuration(appliance, records)
                        repo.save(appliance)
                    with repo.edit(appliance) as edit:
                        state = edit.runtime()
                        catalog = state.facts.setdefault("configuration-archives", {}).setdefault(appliance, {})
                        if verb == "load":
                            reconcile_configuration(state, appliance, previous, records)
                        elif verb == "save":
                            if name in catalog:
                                raise StateError("archive already exists; delete it explicitly before replacing")
                            catalog[name] = {"format": 1, "profile": repo.schema.profile,
                                             "records": [[key.pack(), pack_properties(props)]
                                                         for key, props in edit.records().items()]}
                        elif verb == "delete":
                            if name not in catalog:
                                raise StateError("configuration archive does not exist")
                            del catalog[name]
                        record(state, appliance, "configuration-archive-" + verb, archive=name)
                        edit.set_runtime(state, changed=[])
                return Result("Simulator configuration archive " + verb + ": " + name)
            except (StateError, KeyError, TypeError, ValueError) as error:
                raise CommandError(str(error)) from error
        return run
    for verb in ("save", "load", "list", "delete"):
        registry.register(Operation(verb, ("sys", "ucs"), Arguments((archive_name,), optional_positional=1 if verb == "list" else 0), action(verb), object_kind="sys.ucs"))
