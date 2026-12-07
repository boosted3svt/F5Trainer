# F5Trainer

Native Python management-plane training simulator for a single trainee using bounded TMOS 17.x command forms. Current execution status and exact resume actions are in [STATE.md](STATE.md). Supported forms and validation limits are in [COMMAND_COVERAGE.md](COMMAND_COVERAGE.md).

## Install and launch

Use Python 3.11 or newer. Run from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
python -m simulator --database exercise.sqlite
```

A new database starts empty. The prompt identifies the simulated appliance. Use help or ? to see registered forms, cd /ltm to navigate, Tab for route completion, and the up arrow for session history. An open quote or brace continues on another line. Ctrl-C cancels input. exit or quit ends the session.

## Prepare and reset the acceptance exercise

These commands are instructor controls outside the trainee shell. prepare requires a new database filename and preserves existing files.

```sh
python -m simulator.training --database training.sqlite prepare
python -m simulator.training --database training.sqlite checkpoint --checkpoint baseline.sqlite
python -m simulator --database training.sqlite
python -m simulator.training --database training.sqlite reset --checkpoint baseline.sqlite
```

The exercise contains training_pool, two healthy members, training_vip and a custom HTTPS monitor. Its seed is 42. A health fault is scheduled for simulation time 10. Time advances only through instructor runtime calls. Reset restores the entire checkpoint including running/saved configurations, clock, random state, observations, counters and pending events. The world revision remains monotonic. Reset should be performed while the trainee is disconnected.

Inside the simulator, try:

```text
show ltm pool training_pool members
modify ltm pool training_pool members modify { 192.0.2.10:80 { session user-disabled } }
show ltm pool training_pool members
modify ltm pool training_pool members modify { 192.0.2.10:80 { state user-down session user-disabled } }
modify ltm pool training_pool members modify { 192.0.2.10:80 { state user-up session user-enabled } }
save sys config
load sys config
quit
```

Process resume retains running configuration. save records an explicit configuration revision. load restores the latest saved configuration while preserving runtime. Simulated appliance reboot fidelity remains unverified.

## Instructor runtime

Import open_repository from simulator.modules.ltm.commands and ObjectKey from simulator.engine.state. Import observe, probe and advance from simulator.modules.ltm.runtime.

```python
from simulator.engine.state import ObjectKey
from simulator.modules.ltm.commands import open_repository
from simulator.modules.ltm.runtime import observe, probe, advance

repo = open_repository("training.sqlite")
pool = ObjectKey(("Common",), "ltm.pool", "training_pool")
with repo.edit("appliance") as edit:
    advance(edit, seconds=10, requests=20, pool=pool)
```

observe supplies explicit health for a pool member. probe supplies a synthetic response to a custom HTTPS monitor, using receive-string matching and elapsed failure timeout. advance controls time, scheduled health events and deterministic completed-request workloads. No configured IP address is contacted. New objects have unknown health until an instructor supplies a result.

## Validate

```sh
python -m pytest -q
python -m pip wheel --no-deps -w /tmp/f5trainer-wheels .
printf '%s\n' 'show ltm pool training_pool members' 'quit' | python -m simulator --database training.sqlite
```

Replay returns nonzero if any command fails. Detailed acceptance outcomes and limitations are in [TESTING.md](TESTING.md). Native SSH deployment is described in [deployment/SSH.md](deployment/SSH.md).

## Extend

Register an Operation with a verb, resource route, Arguments schema and handler returning Result. Add typed Relation descriptors for object references and influence. Configuration, operational and diagnostic projections use registered formatter profiles. Both interactive and replay entry points share the same pipeline. Engine writes, dependency updates and runtime changes commit atomically.

The initial slice supports IPv4, unqualified names and selected properties. It includes node/pool/member/HTTPS-monitor/standard-virtual configuration and shared virtual addresses. It uses simulator diagnostics for unverified errors. Full release fidelity, wider LTM features, networking, HA, GTM and full scenario authoring retain later roadmap sections.
