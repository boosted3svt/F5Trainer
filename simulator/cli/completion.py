"""Completion driven by routes, argument schemas and codec metadata."""
from prompt_toolkit.completion import Completer, Completion

from .parser import Atom, Group, Incomplete, CommandError, parse


class ShellCompleter(Completer):
    def __init__(self, registry, context):
        self.registry = registry
        self.context = context

    def get_completions(self, document, complete_event):
        prefix = document.text_before_cursor
        source = prefix
        for _ in range(65):
            try:
                nodes = list(parse(source))
                break
            except Incomplete as error:
                if "quoted" in str(error):
                    return
                source += "}"
            except CommandError:
                return
        else:
            return
        position = len(prefix)

        def split(items):
            items = list(items)
            partial = ""
            if items and isinstance(items[-1], Atom) and items[-1].span.end == position:
                last = items.pop()
                if last.quoted:
                    return items, None
                partial = last.value
            return items, partial

        def argument_choices(schema, items, names=()):
            items, partial = split(items)
            if partial is None:
                return set(), ""
            index = 0
            for number, codec in enumerate(schema.positional):
                if index == len(items):
                    return set(names if number == 0 else getattr(codec, "choices", ())), partial
                index += 1
            used = set()
            while index < len(items):
                node = items[index]
                if not isinstance(node, Atom) or node.quoted or node.value not in schema.options:
                    return set(), partial
                used.add(node.value)
                codecs = schema.options[node.value]
                index += 1
                for codec in codecs:
                    if index == len(items):
                        choices = set(getattr(codec, "choices", ()))
                        if hasattr(codec, "arguments"):
                            choices.add("{")
                        return choices, partial
                    value = items[index]
                    if isinstance(value, Group) and value.span.end > position:
                        nested = getattr(codec, "arguments", None)
                        collection = getattr(codec, "collection_field", None)
                        if collection and self.registry.collection_names and operation.object_kind:
                            target = nodes[length] if len(nodes) > length else None
                            if not isinstance(target, Atom):
                                return set(), ""
                            action = items[index - 1].value if index and isinstance(items[index - 1], Atom) else None
                            nested = getattr(codec, "action_arguments", {}).get(action, nested)
                            entry_kind = getattr(codec, "entry_kind", None)
                            if entry_kind and action in ("add", "replace-all-with") and self.registry.object_names:
                                suffix = getattr(codec, "entry_suffix", "")
                                members = {name + suffix for name in self.registry.object_names(entry_kind, self.context)}
                            else:
                                members = set(self.registry.collection_names(operation.object_kind, target.value, collection, self.context))
                            group_items, group_partial = split(value.items)
                            if value.items and isinstance(value.items[-1], Group) and value.items[-1].span.end > position:
                                return argument_choices(nested, value.items[-1].items)
                            if group_items and isinstance(group_items[-1], Atom):
                                return {"{"}, group_partial or ""
                            used_members = {item.value for item in group_items if isinstance(item, Atom)}
                            return members - used_members, group_partial or ""
                        if nested:
                            # Member collection blocks add identity { property } wrappers.
                            if value.items and isinstance(value.items[-1], Group):
                                if value.items[-1].span.end > position:
                                    return argument_choices(nested, value.items[-1].items)
                                return set(), partial
                            return argument_choices(nested, value.items)
                        return set(), partial
                    index += 1
            return set(schema.options) - used, partial

        complete_nodes, partial = split(nodes)
        if partial is None:
            return
        words = tuple(node.value for node in complete_nodes if isinstance(node, Atom) and not node.quoted)
        if words == ("cd",):
            if partial.startswith("/"):
                choices = {"/" + "/".join(path) for path in self.registry.modules}
            else:
                base = self.context.module
                choices = {"/".join(path[len(base):]) for path in self.registry.modules
                           if path[:len(base)] == base and len(path) > len(base)}
                choices.update(("/", ".."))
        else:
            routes = list(self.registry.routes(self.context))
            choices = {path[len(words)] for path, _ in routes
                       if len(path) > len(words) and path[:len(words)] == words
                       and all(isinstance(node, Atom) and not node.quoted for node in complete_nodes)}
            matches = []
            for path, operation in routes:
                if len(nodes) < len(path):
                    continue
                if len(nodes) == len(path) and nodes[-1].span.end == position:
                    continue
                head = nodes[:len(path)]
                if all(isinstance(node, Atom) and not node.quoted for node in head):
                    if tuple(node.value for node in head) == path:
                        matches.append((len(path), operation))
            if matches:
                length = max(size for size, _ in matches)
                for size, operation in matches:
                    if size != length:
                        continue
                    names = ()
                    if operation.object_kind and self.registry.object_names:
                        names = self.registry.object_names(operation.object_kind, self.context)
                    candidates, argument_partial = argument_choices(operation.arguments, nodes[length:], names)
                    choices.update(candidates)
                    partial = argument_partial
        for choice in sorted(choices):
            if choice.startswith(partial):
                yield Completion(choice, start_position=-len(partial),
                                 display_meta="available components" if words == ("list", "ltm") else "")
