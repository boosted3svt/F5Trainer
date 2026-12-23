"""Select which independently bound appliance registry serves the trainee shell."""
from simulator.appliance import register_commands
from simulator.cli.parser import CommandError
from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.values import reference
from simulator.diagnostics.commands import register as diagnostics
from simulator.engine.state import StateError
from simulator.modules.cm import pair
from simulator.modules.ltm.views import register as views
from simulator.training.tracking import install
from .simulation import register as simulation


class TraineeSession:
    def __init__(self, repo, name=None):
        self.repo = repo
        self.select(name)

    def select(self, name):
        from simulator.cli.shell import build_registry
        appliance = pair.resolve(self.repo, name)
        registry = build_registry()
        views(registry, self.repo, appliance=appliance)
        register_commands(registry, self.repo, appliance=appliance)
        install(registry, self.repo, appliance)
        diagnostics(registry, self.repo, appliance)
        simulation(registry, self.repo, appliance)
        with self.repo.read(appliance) as view:
            config = view.runtime().facts.get("ha")
        self.hostname = "bigip-sim"
        if config:
            self.hostname = next(name for name, key in pair.peer_ids(config).items() if key == appliance)
            registry.register(Operation("simulator", ("peer",), Arguments((reference(word, "cm.device", fixed_scope="Common"),)),
                                        self.switch))
        self.registry = registry

    def switch(self, context, args):
        try:
            self.select(args.positional[0].removeprefix("/Common/"))
        except StateError as error:
            raise CommandError(str(error)) from error
        context.module, context.scope = (), ("Common",)
        return Result("Simulator viewpoint: " + self.hostname)
