"""Simulator usage generated from the executable command registry."""


def _value(codec):
    choices = getattr(codec, "choices", ())
    shape = getattr(codec, "completion_shape", None)
    if shape or getattr(codec, "arguments", None) is not None:
        return "{ ... }"
    if getattr(codec, "reference_kinds", ()):
        return "<name>" + ("|" + "|".join(choices) if choices else "")
    if choices:
        return "|".join(choices)
    return "<" + getattr(codec, "value_hint", "value") + ">"


def usage(path, operation):
    args = operation.arguments
    required = len(args.positional) - args.optional_positional
    tokens = list(path)
    for index, codec in enumerate(args.positional):
        value = "<name>" if index == 0 and operation.object_kind else _value(codec)
        tokens.append(value if index < required else f"[{value}]")
    if args.variadic is not None:
        tokens.append("[" + _value(args.variadic) + " ...]")
    if args.options:
        options = (" ".join((name, *(_value(codec) for codec in codecs)))
                   for name, codecs in args.options.items())
        tokens.append("— options " + ", ".join(options))
    return " ".join(tokens)
