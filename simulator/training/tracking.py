"""Instructor review traces from successful and rejected trainee commands."""
from simulator.engine.state import pack_properties
from simulator.modules.ltm.objects import key_for


def install(registry, repo, appliance="appliance"):
    def start(nodes, context):
        with repo.read(appliance) as view:
            if appliance not in view.runtime().facts.get("training", {}):
                return None
            return {key.pack(): pack_properties(value) for key, value in view.records().items()}

    def finish(token, nodes, context, operation, bound, success, error, result):
        if token is None:
            return
        if success and result.view is not None:
            from simulator.rendering.renderer import RenderError
            try:
                rendered = registry.renderer.render(result.view, result.profile)
                if rendered.error:
                    success, error = False, rendered.text
            except RenderError as failure:
                success, error = False, str(failure)
        with repo.edit(appliance) as edit:
            state = edit.runtime()
            training = state.facts["training"][appliance]
            after = {key.pack(): pack_properties(value) for key, value in edit.records().items()}
            observed = []
            if success and operation and operation.verb in ("list", "show"):
                kind = operation.object_kind
                kinds = {candidate.object_kind for candidate in registry.operations.values()
                         if candidate.verb == operation.verb and candidate.object_kind and
                         candidate.route[:len(operation.route)] == operation.route}
                if kind and bound.positional:
                    candidates = [key_for(kind, bound.positional[0], context.scope)]
                else:
                    candidates = [key for key in edit.keys() if key.kind in kinds]
                for key in candidates:
                    observed.append(key.pack())
                    # Pool configuration includes members. Operational members require the flag.
                    if key.kind == "ltm.pool" and (operation.verb == "list" or "members" in bound.options):
                        for member in edit.get(key)["members"].value:
                            observed.append(key.pack() + "#" + member)
            training.setdefault("history", []).append({
                "sequence": len(training.get("history", [])) + 1,
                "clock": state.clock,
                "command": " ".join(node.raw for node in nodes),
                "operation": operation.verb if operation else None,
                "success": success, "error": error,
                "observed": observed,
                "changes": [{"key": key, "before": token.get(key), "after": after.get(key)}
                            for key in sorted(token.keys() | after.keys()) if token.get(key) != after.get(key)],
            })
            edit.set_runtime(state, changed=[])
        from .completion import check
        check(repo)
    def input_error(source, context, error):
        from simulator.cli.parser import Atom, Span
        nodes = (Atom(source, source, Span(0, len(source), 1, 1)),)
        with repo.command():
            token = start(nodes, context)
            finish(token, nodes, context, None, None, False, str(error), None)
    registry.input_error = input_error
    registry.command_context = repo.command
    registry.command_start = start
    registry.command_finish = finish
