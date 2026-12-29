# F5Trainer

Native Python management-plane training simulator for a single trainee using bounded TMOS 17.x command forms. Current execution status and exact resume actions are in [STATE.md](STATE.md). Supported forms and validation limits are in [COMMAND_COVERAGE.md](COMMAND_COVERAGE.md).

## Deploy on your server

Use the Docker image for direct trainee SSH login and the browser-based instructor console. Both services share a persistent exercise. Use [compose.yaml](compose.yaml) for password-based trainee SSH with configurable ports. The deployment guide covers setting the password, public-key login, instructor sign-in and container replacement. [Docker deployment](deployment/DOCKER.md)

## Install and launch with Python

Use Python 3.10 or newer. Run from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
python -m simulator --database exercise.sqlite
```

A new database starts empty. The prompt identifies the simulated appliance. Use `help` for arguments and options or `?` for command names. Use `cd /ltm` to navigate, Tab for completion, and the up arrow for session history. An open quote or brace continues on another line. Ctrl-C cancels input. exit or quit ends the session.

## Trainee troubleshooting

Use `show sys log ltm` and `show sys log audit` from TMSH. Enter `run util bash` for virtual `cat /var/log/ltm`, `tail -n 20 /var/log/ltm`, `ping`, `curl` and one-shot `tmsh` commands. Use `help` for the supported simulated shell forms and `exit` to return to TMSH. Diagnostic results reflect current injected faults and topology. [Troubleshooting walkthrough](deployment/DOCKER.md#trainee-logs-and-simulated-bash)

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

Process resume retains running configuration. save records an explicit configuration revision. load restores the latest saved configuration and keeps the exercise clock and pending events. A changed monitor definition needs a fresh observation. Simulated appliance reboot fidelity remains unverified.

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

Replay returns nonzero if any command fails. Detailed acceptance outcomes and limitations are in [TESTING.md](TESTING.md). See [native Linux installation and SSH](deployment/SSH.md) and [exercise database recovery](deployment/RECOVERY.md).

## Extend

Register an Operation with a verb, resource route, Arguments schema and handler returning Result. Add typed Relation descriptors for object references and influence. Configuration, operational and diagnostic projections use registered formatter profiles. Both interactive and replay entry points share the same pipeline. Engine writes, dependency updates and runtime changes commit atomically.

The initial slice supports IPv4, unqualified names and selected properties. It includes node/pool/member/HTTPS-monitor/standard-virtual configuration and shared virtual addresses. It uses simulator diagnostics for unverified errors. Later milestones extend this initial slice. Current coverage includes a bounded HA pair. Versioned scenario authoring and grading are now available in the training engine.


## Phase 2 configuration examples

```text
create ltm profile tcp web_tcp defaults-from tcp idle-timeout 60
create ltm profile tcp child_tcp defaults-from web_tcp description training
list ltm profile tcp child_tcp all-properties
create ltm persistence cookie web_cookie defaults-from cookie method insert
create ltm snatpool outbound members add { 192.0.2.20 192.0.2.21 }
create ltm data-group internal names type string records add { one { data first } }
create ltm rule audit { when HTTP_REQUEST { log local0. "training" } }
create auth partition Tenant
create sys folder /Tenant/app
cd /Tenant/app
create ltm node web address 192.0.2.30
list ltm node /Tenant/app/web
```

Custom profiles, persistence and SNAT pools may be attached during virtual creation. iRules are stored and associated as text and never execute. Synthetic SSL metadata is installed only by instructor code using store_metadata from simulator.modules.ltm.objects, then referenced by a client-SSL cert-key-chain. It accepts sanitized subject/issuer/expiry/algorithm/bit-length metadata and has no file-import path.

reset-stats ltm pool NAME resets that pool's counters without resetting node totals. Full reset nuances and exact output defaults remain validation-limited. Phase 2's descriptor-backed list forms accept one-line/all-properties/non-default-properties. See the coverage matrix for property-specific limits.

## Configure exercises with JSON

Edit [scenarios/basic-web.json](scenarios/basic-web.json) to configure nodes, pools, virtuals and other supported objects. Its commands use the same simulator validation as interactive input. The example includes three pools for trying name completion.

```sh
python -m simulator.training --database custom.sqlite prepare --scenario scenarios/basic-web.json
python -m simulator --database custom.sqlite
```

Use a fresh database filename. A failed import publishes no database. Existing databases are preserved. The JSON fields are version (1 or 2), seed, commands, health and events. Commands may create, modify or navigate simulator configuration. Health inputs identify pool/member and healthy (true, false or null). Events add an at value in simulation seconds. The instructor's advance function applies them. Checkpoint/reset work with imported exercises.

In the terminal, type list ltm followed by a space and Tab to see alphabetized supported components. list ltm virtual, pool or node followed by a space and Tab lists existing names, including a single match. A partial name filters choices. With the example, list ltm pool tr followed by Tab offers training_pool and training_second_pool. A unique prefix fills in its matching name. Objects outside the current partition/folder appear with qualified paths.

Bare list forms now enumerate existing objects. list ltm monitor lists the implemented monitor types' configured objects. Default system objects that have not been modeled are outside this inventory.

Post-object Tab completion also uses supported argument schemas. Try list ltm pool training_pool followed by a space and Tab, or type m then Tab to complete members. The same mechanism suggests property keywords, collection actions and declared enum values, including nested property blocks. list ltm pool training_pool members displays only its member configuration.


## Training engine

Use the [scenario and instructor guide](scenarios/README.md) for a complete exercise, time advancement, fault scheduling, grading, review and repeatable reset. Version 2 scenarios add hidden initial faults and declarative objectives. The trainee interface exposes state and synthetic diagnostics, while instructor controls manage the exercise and rubric.

```sh
python -m simulator.training --database exercise.sqlite prepare --scenario scenarios/failed-web-member.json
python -m simulator.training --database exercise.sqlite checkpoint --checkpoint exercise-baseline.sqlite
python -m simulator --database exercise.sqlite
python -m simulator.training --database exercise.sqlite grade
python -m simulator.training --database exercise.sqlite review
```

Use fresh database/checkpoint names. Grade and review are instructor commands outside the simulated TMSH shell. The package remains compatible with Python 3.10+.


Member edits use two brace levels: the outer collection and each member's property block.

```text
modify ltm pool training_pool members modify { web02:80 { session user-disabled state user-down } }
```

Tab now completes the pool name, member identity, required block opener, property keywords and supported values along this path. To disable without forced offline, use only session user-disabled inside the member block.

Pool configuration listings always include administrative session and state for every member. The enabled defaults are session user-enabled and state user-up. Manual disable/forced-offline settings display user-disabled/user-down. Live monitor health (up, down, checking) belongs in show ltm pool NAME members. Re-enabling a member does not change a failed monitor result. Existing databases require no recreation.

Pool/VIP availability now follows effective member eligibility through the node → member → pool → virtual hierarchy. Empty pools and pools with every member disabled, forced offline or down make a standard default-pool VIP unavailable while its own state stays enabled. An eligible member with unresolved health can keep the aggregate unknown.

When a node is down by health or administration, its members retain their own administrative configuration in list and display disabled(parent) only in show Session Status. The marker is derived and cannot be set as a command value. Recovery removes the marker and restores each member's own configured setting. Graceful disable retains existing counters/health while blocking new synthetic work.

Administrative changes are recorded transactionally in synthetic `show sys log audit` and `show sys log ltm` views. Forced-offline runtime state uses `forced-offline`; monitor results remain independent. Administrative reasons are explicitly prefixed `Simulator:` because exact appliance wording requires validation. These views never access host log files.

## Network troubleshooting and configuration recovery

Phase 4A adds a bounded topology exercise and configuration-only archives. Start with a new database:

```sh
python -m simulator.training --database routing.sqlite prepare --scenario scenarios/missing-backend-route.json
python -m simulator --database routing.sqlite
```

Inside the trainee shell:

```text
show ltm pool training_pool members
show net interface
list net vlan
list net self
show net route
run util ping 203.0.113.10
create net route app_route network 203.0.113.0/24 gw 192.0.2.254
quit
```

Sample the repaired path from the instructor shell, then reconnect to verify recovery:

```sh
python -m simulator.training --database routing.sqlite advance --seconds 1
python -m simulator --database routing.sqlite
```

```text
show ltm virtual training_vip
save sys ucs working
modify ltm pool training_pool members modify { app01:80 { session user-disabled state user-down } }
show ltm virtual training_vip
load sys ucs working
list ltm pool training_pool
show ltm virtual training_vip
list sys ucs
```

The archive restores actual configured objects and dependencies. It preserves instructor time/faults/history rather than resetting the whole exercise. These are simulator archives stored in the selected database, not real appliance UCS files. Details, scenario JSON and validation limits are in [scenarios/README.md](scenarios/README.md) and [PHASE4A.md](PHASE4A.md). The required instructor web GUI is planned for final handoff; current controls remain CLI/Python.

Pool members can also be created with nested property blocks, including the abbreviated pool form:

```text
create ltm pool newpool members add { 1.1.1.1:80 { address 1.1.1.1 } }
```

Tab completion continues through collection openers and member properties. Omitted mode defaults to round-robin; the simulator does not invent a monitor association or health result when monitor is omitted.

## Completion coverage

Tab uses live inventory for reference values as well as object names. For example, `modify ltm virtual training_vip pool ` followed by Tab lists every configured pool; a partial name filters the choices. The same mechanism covers monitor/profile/persistence/SNAT/rule and nested certificate/key references, with qualified names for other scopes. Collections and nested properties use schema metadata. Free-input positions show hints that do not insert fabricated addresses, numbers or text.

At the owner's request, unimplemented LTM reference resources also appear with an explicit **reference only — not implemented** label. They remain unsupported commands. The offline [LTM inventory](LTM_COMMAND_INVENTORY.md) contains 139 paths from F5-maintained sources; it does not claim complete TMOS 17.x verb/property coverage. The [completion audit](COMPLETION_COVERAGE.json) records every registered command/schema position. New descriptors must supply completion metadata and pass the whole-surface regressions.

## Try the two-device HA exercise

Prepare a fresh database with `python -m simulator.training --database ha.sqlite prepare --scenario scenarios/ha-web.json`, then run `python -m simulator --database ha.sqlite`. You can edit a node on one peer, inspect the other peer, synchronize them and transfer traffic-group ownership in one shell. [Commands and expected results](PHASE4B.md)

The Scenario builder tab creates server-backed exercises through guided forms. Try the bundled wrong-member-port scenario for Host/URI-aware HTTP responses and an intentionally incorrect configured member port. [Builder and backend walkthrough](deployment/DOCKER.md#scenario-builder-and-backend-services)

## Trainee pause and resume

The trainee prompt displays RUNNING or PAUSED in both TMSH and simulated bash. It refreshes while idle when the instructor changes the setting. These commands are F5Trainer controls, not native F5 commands:

```text
simpause
simrun
```

They use the same exercise-wide pause/resume setting as the instructor GUI. Pause still freezes health-check sampling, exercise time, traffic, timed events and fault cycling; simrun lets the trainee resume without an instructor. Existing configuration can still be edited while paused, and read-only output does not sample health. Resume uses the existing container scheduler. Completed graded attempts stay paused and reject simrun; start/reset or restore an earlier checkpoint to rearm them.

## Service-desk shift training pack

The service-desk-shift template contains ten ungraded customer tasks spanning logs, new deployment, member cleanup/replacement, shared-dependency retirement, backend HTTPS, incorrect healthy backends, monitor Host headers, VIP addressing and expansion. Use the [customer ticket PDF/register](training_materials/service_desk/README.md) as trainee material; [SERVICE_DESK_GUIDE.md](scenarios/SERVICE_DESK_GUIDE.md) is the instructor answer key. In-place profile editing is available with modify ltm virtual NAME profiles add/delete/replace-all-with { PROFILE ... }; adding serverssl supports the modeled HTTP-front-end/HTTPS-backend transition without recreating the VIP.
