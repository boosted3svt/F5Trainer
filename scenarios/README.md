# Scenario files and instructor controls

Version 1 remains supported for configuration commands, seed, initial health and timed health events. Version 2 adds an id, description, initial hidden faults and objectives. Use failed-web-member.json for a complete version 2 exercise.

All object commands use the simulator's normal validators. Imports build a temporary world and publish only a validated new database. Unknown fields, duplicate JSON keys, invalid rubric targets and unsupported commands fail explicitly. Existing exercise files are preserved.

## Prepare and checkpoint

From the project directory with the virtual environment active:

```sh
python -m simulator.training --database exercise.sqlite prepare --scenario scenarios/failed-web-member.json
python -m simulator.training --database exercise.sqlite checkpoint --checkpoint baseline.sqlite
python -m simulator --database exercise.sqlite
```

Inside the trainee shell:

```text
show ltm pool training_pool members
show sys log ltm
run util curl http://198.51.100.10/health
modify ltm pool training_pool members modify { web02:80 { session user-disabled } }
quit
```

In the instructor's Linux shell:

```sh
python -m simulator.training --database exercise.sqlite grade
python -m simulator.training --database exercise.sqlite review
```

The example accepts member disablement, forced offline, administrative node disablement or member removal as mitigation. It separately requires a successful operational view that includes the member. A pool summary alone does not expose member status. Observation evidence records generated output, with no claim about trainee understanding.

## Clock and workload

Simulation time changes only when the instructor advances it. Waiting at the trainee prompt does not advance time.

```sh
python -m simulator.training --database exercise.sqlite status
python -m simulator.training --database exercise.sqlite advance --seconds 5 --requests 20 --pool training_pool
```

Requests represent a completed synthetic workload distributed over the interval. The engine splits at event/timeout boundaries, so later work uses the resulting eligibility. Equal-time events follow their input order. Counters, logs and availability come from the same state changes.

## Faults, recovery and probe responses

```sh
python -m simulator.training --database exercise.sqlite fault --pool training_pool --member web01:80
python -m simulator.training --database exercise.sqlite recover --pool training_pool --member web01:80
python -m simulator.training --database exercise.sqlite fault --pool training_pool --member web01:80 --at 30
```

--at is an absolute simulation time, not a delay. status shows the current time and pending events. Scheduling in the past is rejected. Immediate recovery does not cancel separately scheduled future events.

For a pool associated with a custom HTTPS monitor:

```sh
python -m simulator.training --database exercise.sqlite probe --pool training_pool --member web01:80 --response "200 OK"
python -m simulator.training --database exercise.sqlite probe --pool training_pool --member web01:80
```

The omitted response models a failed synthetic probe. The configured receive string and elapsed failure timeout determine health. No connection or TLS handshake occurs. A recovery clears a pending failure deadline for that member.

## Reset and snapshots

Disconnect the trainee before resetting:

```sh
python -m simulator.training --database exercise.sqlite reset --checkpoint baseline.sqlite
```

The reset restores configuration, saved revisions, clock, seed/generator state, pending events, logs, objectives and command history. Repeating the same commands and instructor inputs reproduces the exercise. Checkpoint filenames must be new. Each separate database is an independent exercise.

## Version 2 objectives

The scenario's objectives array supports:

- observation with target and optional operation (show by default, or list).
- state_assertion with target and any_of, a list of acceptable condition objects.

A target has kind, name and optionally member for a pool member. Names may be fully qualified. A condition object is a conjunction of field comparisons. any_of accepts the first satisfied alternative. Supported comparisons include configured fields, exists, availability and administratively_disabled. Expected values can be structured JSON such as a profiles array. Unknown fields are rejected. No expression language or code evaluation is provided.

All objectives must pass for a graded exercise to pass. An empty objective list remains ungraded/unsatisfied. Review includes actual state evidence, acceptable alternatives, command success/failure, configuration differences, simulation times and synthetic events. Initial hidden faults and the rubric are available only through instructor controls. Anyone with direct database access has instructor-level access to that data.

## Diagnostic limits

The trainee can inspect show sys log ltm and use the allowlisted run util ping ADDRESS and run util curl URL forms. Output is explicitly marked synthetic. Diagnostics search only simulated nodes/virtuals and project their current status. Unknown targets return unknown. Arbitrary flags, shell commands, pipelines, host files and other diagnostic tools are unsupported.

Logs are simulator event records, not a claim of byte-for-byte TMOS syslog fidelity. These diagnostics do not evaluate real routing, DNS, TLS or packet flow.

## Opt-in topology (version 2)

`missing-backend-route.json` supplies explicit physical inventory and enables topology evaluation:

```json
"network": {
  "enabled": true,
  "interfaces": {"1.1": {"enabled": true, "link": "up"}}
}
```

Link values are up/down/unknown. Physical interfaces are inventory, so trainee commands modify existing interfaces rather than creating hardware. Create VLAN/self/route configuration in the commands array using supported forms. A scenario without network remains unchanged. Application health still comes from health/fault/event inputs; route success alone does not make an unknown application healthy.

Follow the route-repair walkthrough in the project README. The instructor's advance action samples paths before applying the requested workload. A route edit does not immediately resample pool health during list/show. Use advance --seconds 1 (or explicit sample through Python) after repair, then inspect the pool/VIP and grade. This bounded sampling policy does not reproduce appliance monitor timing.

`save sys ucs NAME` captures actual configuration; `load sys ucs NAME` restores it and its dependencies. `list sys ucs` enumerates archives and `delete sys ucs NAME` removes one. Archive names are not host filenames. Backups live in the database, include no host files, and are separate from full-world instructor checkpoints. Instructor progress and observations remain current after load; operational observations deleted along with objects are not recovered from a configuration archive.

The owner requested a primary instructor web GUI with intuitive tabs/buttons/forms at final handoff. It will cover scenario selection/authoring, faults, time/workload, snapshots and grading/review. The current flags remain an automation interface while that later milestone is pending.

## Manual HA pair

`ha-web.json` seeds two independent devices with a common VIP and pool. The optional version-2 `ha` block configures the pair, starting viewpoint, group and owner. Use `peer_setup` for device-specific edits or health after the common baseline. [JSON fields and walkthrough](../PHASE4B.md)

## Underlying environment and wizard

Version-2 scenarios may contain environment.servers. Each server declares name, IPv4 address, port, protocol (http/https), hostnames, and routes mapping absolute request URIs to GET response strings. Optional reachable and tls_trusted booleans default to true as simulator inputs. The Scenario builder generates and validates these records, their TMSH configuration and optional live traffic/fault controls. See wrong-member-port.json for a complete example.

Backend state is independent of configured member endpoints and monitor send/recv fields. Samples determine availability from the modeled service, and direct curl returns the underlying response. Existing version-1 and version-2 scenarios without environment data continue to load.

## Completion and library cleanup

When every objective passes, the instructor console automatically displays Exercise completed with the finish time and pauses exercise time, traffic and cycling faults. Ungraded scenarios keep running. Start a scenario again for a fresh attempt, or restore a checkpoint taken before completion. A completed checkpoint keeps its completion result. The trainee can continue inspecting configuration after completion.

In Scenarios, choose Manage saved scenarios, then Delete next to a saved/imported custom entry. The confirmation page provides Cancel and Confirm deletion. Deletion removes that JSON from the library and both selectors; it does not stop or erase an already running exercise or its checkpoints. Bundled templates remain available.

Long exercises retain the latest 200 operational events per appliance. Per-second traffic bookkeeping is separate so it cannot evict health/failure notifications. Cumulative counters, full trainee command history, administrative audit and grading evidence are retained. Checkpoints include the current retained log windows and complete exercise state.
