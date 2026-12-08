"""Reviewable completion coverage derived from registered command contracts."""


def inventory(registry):
    rows = []
    def codec_row(path, codec):
        shape = getattr(codec, "completion_shape", None)
        nested = getattr(codec, "arguments", None)
        references = getattr(codec, "reference_kinds", ())
        choices = getattr(codec, "choices", ())
        category = shape or ("reference" if references else "enum" if choices else "block" if nested else "free input")
        rows.append({"position": path, "category": category,
                     "references": list(references), "choices": list(choices),
                     "hint": getattr(codec, "value_hint", "value")})
        if nested:
            schema_rows(path + " { ... }", nested)
        entry = getattr(codec, "entry_codec", None)
        if entry:
            codec_row(path + " [entry]", entry)
        for action, schema in getattr(codec, "action_arguments", {}).items():
            schema_rows(path + " [" + action + "]", schema)
    def schema_rows(path, schema):
        for index, codec in enumerate(schema.positional):
            codec_row(path + " [argument " + str(index + 1) + "]", codec)
        for field, codecs in schema.options.items():
            rows.append({"position": path + " " + field, "category": "keyword"})
            for index, codec in enumerate(codecs):
                codec_row(path + " " + field + " [value " + str(index + 1) + "]", codec)
    for route, operation in sorted(registry.operations.items()):
        schema_rows(" ".join(route), operation.arguments)
    return rows


def report():
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from simulator.appliance import open_repository, register_commands
    from simulator.cli.shell import build_registry
    from simulator.modules.ltm.views import register as views
    from simulator.diagnostics.commands import register as diagnostics
    with TemporaryDirectory(prefix="f5-completion-audit-") as folder:
        registry = build_registry()
        repo = open_repository(Path(folder) / "world")
        register_commands(registry, repo)
        views(registry, repo)
        diagnostics(registry, repo)
        return {
            "scope": "Registered executable schemas; reference-only catalog is not executable grammar.",
            "commands": [{"command": " ".join(path), "object_kind": op.object_kind}
                         for path, op in sorted(registry.operations.items())],
            "positions": inventory(registry),
            "reference_resources": len(registry.reference_catalog.routes),
        }


if __name__ == "__main__":
    import json
    print(json.dumps(report(), indent=2))
