"""Recursive completion of routes, references, values and collection schemas."""
from prompt_toolkit.completion import Completer, Completion
from .parser import Atom, Group, Incomplete, CommandError, parse


class ShellCompleter(Completer):
    def __init__(self, registry, context):
        self.registry, self.context = registry, context

    def get_completions(self, document, complete_event):
        prefix = document.text_before_cursor
        source = prefix
        quote = None
        for _ in range(66):
            try:
                nodes = list(parse(source))
                break
            except Incomplete as error:
                if "quoted" in str(error):
                    quote = source[error.span.start]
                    source += quote
                else:
                    source += "}"
            except CommandError:
                return
        else:
            return
        position = len(prefix)

        def split(items):
            items = list(items)
            partial = ""
            if items and isinstance(items[-1], Atom):
                node = items[-1]
                if node.span.end == position or (node.span.start < position < node.span.end):
                    if node.quoted and quote is None:
                        return items, ""
                    items.pop()
                    partial = node.value if not node.quoted else prefix[node.span.start+1:]
            return items, partial

        def values(codec):
            choices = set(getattr(codec, "choices", ()))
            kinds = getattr(codec, "reference_kinds", ())
            if kinds and self.registry.object_names:
                for kind in kinds:
                    choices.update(self.registry.object_names(kind, self.context))
            suffix = getattr(codec, "entry_suffix", "")
            if suffix:
                choices = {name + suffix for name in choices}
            return choices

        def suggest(codec, partial, *, identity=False):
            choices = values(codec)
            scope = getattr(codec, "fixed_scope", None)
            if scope and partial.startswith("/"):
                choices = {f"/{scope}/{name}" for name in choices}
            if identity and operation.object_kind and self.registry.object_names:
                if operation.verb not in ("create", "save"):
                    choices.update(self.registry.object_names(operation.object_kind, self.context))
            if hasattr(codec, "arguments") or getattr(codec, "completion_shape", None) in ("sequence", "opaque"):
                choices.add("{")
            hint = None
            if not choices and not getattr(codec, "choices", ()) and not getattr(codec, "reference_kinds", ()):
                hint = getattr(codec, "value_hint", "object name" if identity else "value")
            if not choices and getattr(codec, "reference_kinds", ()):
                hint = "no matching configured objects"
            if identity and operation.object_kind and operation.verb not in ("create", "save"):
                hint = None
            return choices, partial, hint

        def inside(codec, group, action=None):
            shape = getattr(codec, "completion_shape", None)
            nested = getattr(codec, "action_arguments", {}).get(action, getattr(codec, "arguments", None))
            if shape == "opaque":
                return set(), "", getattr(codec, "value_hint", "opaque source text")
            if shape == "sequence":
                complete, partial = split(group.items)
                choices, partial, hint = suggest(codec.entry_codec, partial)
                collection = getattr(codec, "collection_field", None)
                if collection and target and self.registry.collection_names and operation.verb != "create":
                    attached = set(self.registry.collection_names(operation.object_kind, target, collection, self.context))
                    if action == "delete":
                        choices, hint = attached, None
                    elif action == "add":
                        choices -= attached
                choices -= {item.value for item in complete if isinstance(item, Atom)}
                return choices, partial, hint
            collection = getattr(codec, "collection_field", None)
            is_entries = shape == "entries" or (collection is not None)
            if is_entries:
                complete, partial = split(group.items)
                if group.items and isinstance(group.items[-1], Group) and group.items[-1].span.end > position:
                    result = arguments(nested, group.items[-1].items)
                    return ({"}"}, "", None) if not result[0] and not result[1] and not result[2] else result
                if complete and isinstance(complete[-1], Atom):
                    return {"{"}, partial, None
                entry = getattr(codec, "entry_codec", None)
                if entry is None:
                    # Compatibility with earlier endpoint collection descriptors.
                    kind = getattr(codec, "entry_kind", None)
                    choices = set()
                    if kind and action in ("add", "replace-all-with") and self.registry.object_names:
                        choices = {name + getattr(codec, "entry_suffix", "")
                                   for name in self.registry.object_names(kind, self.context)}
                    elif collection and target and self.registry.collection_names:
                        choices = set(self.registry.collection_names(operation.object_kind, target, collection, self.context))
                    hint = None
                else:
                    choices, _, hint = suggest(entry, partial)
                    if action == "delete" and collection and target and self.registry.collection_names:
                        choices = set(self.registry.collection_names(operation.object_kind, target, collection, self.context))
                        hint = None
                choices -= {item.value for item in complete if isinstance(item, Atom)}
                return choices, partial, hint
            if nested:
                result = arguments(nested, group.items)
                if not result[0] and not result[1] and not result[2]:
                    return {"}"}, "", None
                return result
            return set(), "", getattr(codec, "value_hint", "value")

        def arguments(schema, items):
            if schema is None:
                return set(), "", None
            items, partial = split(items)
            index = 0
            for number, codec in enumerate(schema.positional):
                if index == len(items):
                    return suggest(codec, partial, identity=number == 0)
                value = items[index]
                if isinstance(value, Group) and value.span.end > position:
                    return inside(codec, value)
                index += 1
            used = set()
            if schema.variadic is not None:
                codec = schema.variadic
                option_codecs = getattr(codec, "option_codecs", {})
                if items and isinstance(items[-1],Atom) and items[-1].value in option_codecs:
                    codec = option_codecs[items[-1].value]
                return suggest(codec, partial)
            while index < len(items):
                node = items[index]
                if not isinstance(node, Atom) or node.quoted or node.value not in schema.options:
                    return set(), partial, None
                used.add(node.value)
                index += 1
                action = None
                for codec in schema.options[node.value]:
                    if index == len(items):
                        return suggest(codec, partial)
                    value = items[index]
                    if isinstance(value, Group) and value.span.end > position:
                        return inside(codec, value, action)
                    action = value.value if isinstance(value, Atom) else None
                    index += 1
            return set(schema.options) - used, partial, None

        complete_nodes, partial = split(nodes)
        words = tuple(node.value for node in complete_nodes if isinstance(node, Atom) and not node.quoted)
        choices, hint = set(), None
        unsupported = {}
        reference_hint = None
        if words == ("cd",):
            if partial.startswith("/"):
                choices = {"/" + "/".join(path) for path in self.registry.modules}
                if self.registry.scope_names:
                    choices.update(self.registry.scope_names())
            else:
                base = self.context.module
                choices = {"/".join(path[len(base):]) for path in self.registry.modules
                           if path[:len(base)] == base and len(path) > len(base)} | {"/", ".."}
        else:
            routes = list(self.registry.routes(self.context))
            choices = {path[len(words)] for path, _ in routes
                       if len(path) > len(words) and path[:len(words)] == words
                       and all(isinstance(node, Atom) and not node.quoted for node in complete_nodes)}
            matches = []
            for path, op in routes:
                if len(nodes) < len(path) or (len(nodes) == len(path) and nodes[-1].span.end == position):
                    continue
                head = nodes[:len(path)]
                if all(isinstance(node, Atom) and not node.quoted for node in head) and tuple(node.value for node in head) == path:
                    matches.append((len(path), op))
            if matches:
                length = max(size for size, _ in matches)
                for size, operation in matches:
                    if size != length:
                        continue
                    target = nodes[length].value if len(nodes) > length and isinstance(nodes[length], Atom) else None
                    candidates, argument_partial, value_hint = arguments(operation.arguments, nodes[length:])
                    choices.update(candidates)
                    partial, hint = argument_partial, value_hint
            catalog = getattr(self.registry, "reference_catalog", None)
            if catalog:
                unsupported = catalog.suggestions(prefix, self.context, self.registry)
                choices.update(unsupported)
                if not choices:
                    reference_hint = catalog.hint(prefix, self.context, self.registry)
        for choice in sorted(choices):
            if choice.startswith(partial):
                value = choice + quote if quote else choice
                # Preserve an already-typed matching word suffix after the cursor.
                tail = document.text_after_cursor.split()[0] if document.text_after_cursor and not document.text_after_cursor[0].isspace() else ""
                if tail and value.endswith(tail):
                    value = value[:-len(tail)]
                yield Completion(value, start_position=-len(partial),
                                 display=choice, display_meta=unsupported.get(choice, "available components" if words == ("list", "ltm") else ""))
        if reference_hint and not choices:
            yield Completion("", display="<" + reference_hint + ">", display_meta="reference only — not implemented")
        elif hint and not choices:
            yield Completion("", display="<" + hint + ">", display_meta="enter a value; no fixed choices")
