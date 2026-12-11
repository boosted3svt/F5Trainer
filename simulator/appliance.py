"""Composition root for module commands and dependency declarations."""
from simulator.engine.dependencies import DependencySchema, Relation
from simulator.engine.repository import Repository
from simulator.modules.ltm.commands import RELATIONS as LTM_RELATIONS, partition_targets, folder_targets
from simulator.modules.net.objects import RELATIONS as NET_RELATIONS, SPECS as NET_SPECS

SCHEMA = DependencySchema("appliance-network-v3", (
    *LTM_RELATIONS, *NET_RELATIONS,
    *(Relation(spec.kind, "partition", "auth.partition", partition_targets)
      for spec in NET_SPECS if spec.kind != "net.interface"),
    *(Relation(spec.kind, "folder", "sys.folder", folder_targets)
      for spec in NET_SPECS if spec.kind != "net.interface"),
))


def open_repository(path, *, seed=0):
    return Repository(path, seed=seed, dependencies=SCHEMA, upgrade_from=(
        "ltm-create-v1", "ltm-create-v2", "ltm-create-v3", "ltm-fidelity-v1",
        "ltm-fidelity-v2", "ltm-fidelity-v3", "ltm-fidelity-v4", "appliance-network-v1", "appliance-network-v2"))


def register_commands(registry, repo, *, appliance="appliance", scope=("Common",)):
    from simulator.modules.ltm.commands import register_ltm
    from simulator.modules.net.objects import register as network
    from simulator.modules.net.views import register as network_views
    from simulator.modules.sys.archives import register as archives
    register_ltm(registry, repo, appliance=appliance, scope=scope)
    network(registry, repo, appliance)
    network_views(registry, repo, appliance)
    archives(registry, repo, appliance)
    with repo.read(appliance) as view:
        paired = "ha" in view.runtime().facts
    if paired:
        from simulator.modules.cm.commands import register as cm
        cm(registry, repo, appliance)
    from simulator.cli.reference_catalog import ReferenceCatalog
    registry.reference_catalog = ReferenceCatalog()
