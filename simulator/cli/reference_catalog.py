"""Read-only discovery of explicitly unsupported appliance resources."""
import json
from importlib.resources import files

LABEL = "reference only — not implemented; verb/version requires validation"


class ReferenceCatalog:
    def __init__(self):
        self.document = json.loads(files("simulator.reference").joinpath("ltm.json").read_text())
        self.routes = tuple(tuple(entry["route"]) for entry in self.document["resources"])

    def suggestions(self, prefix, context, registry):
        # Catalog paths are resource hierarchy evidence, not invented property grammars.
        words = prefix.split()
        if not prefix or not words or any(char in prefix for char in '{}"\''):
            return {}
        if not prefix[-1].isspace():
            words = words[:-1]
        verbs = ("create", "modify", "delete", "list", "show", "reset-stats")
        if not words or words[0] not in verbs:
            return {}
        verb, body = words[0], tuple(words[1:])
        base = context.module
        if base and (not body or body[0] != "ltm"):
            body = base + body
        if not body or body[0] != "ltm":
            return {}
        candidates = {}
        supported = [operation.route for operation in registry.operations.values() if operation.verb == verb]
        for route in self.routes:
            if len(route) > len(body) and route[:len(body)] == body:
                choice = route[len(body)]
                candidate = (*body, choice)
                if not any(path[:len(candidate)] == candidate for path in supported):
                    candidates[choice] = LABEL
        return candidates

    def hint(self, prefix, context, registry):
        words = prefix.split()
        if not words:
            return None
        verb, body = words[0], tuple(words[1:])
        if context.module and (not body or body[0] != "ltm"):
            body = context.module + body
        if verb not in ("create", "modify", "delete", "list", "show", "reset-stats"):
            return None
        if any(operation.verb == verb and body[:len(operation.route)] == operation.route
               and operation.route in self.routes for operation in registry.operations.values()):
            return None
        if any(body[:len(route)] == route for route in self.routes):
            return "reference only — syntax not implemented; requires validation"
        return None
