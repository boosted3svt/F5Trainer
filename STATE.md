# Resume checkpoint

## Current position

Phase 2 is complete for the explicit subsets recorded in COMMAND_COVERAGE.md. All 147 tests pass after the requested completion follow-ups. The owner accepted Phase 1G with live SSH verification deferred to deployment. Automatic simulator launch on SSH login for the designated username remains required.

Next eligible section is Phase 3, training engine, using Sol / Medium. Wait for the owner's section handoff. The full scenario authoring/grading/diagnostic engine is outside completed work.

## Deferred deployment verification

The cloud environment previously authenticated a test SSH key and verified command/subsystem/forwarding rejection. Its unprivileged daemon could not allocate a full login session, and sudo was unavailable. The owner explicitly deferred this check. It is a deployment follow-up rather than a development blocker. The native OpenSSH ForceCommand recipe remains in deployment/SSH.md.

## Workspace

Use /workspace/F5Trainer. The work branch contains a local checkpoint commit of the project and current documentation. Use git log -1 to identify it. Preserve any subsequent working-tree changes. The Phase 2 checkpoint was pushed to main with owner approval. The Python 3.10 compatibility fix is also being published to main.

Python 3.10.12 and 3.12.14 both passed all 131 tests. /tmp/f5-py310 is the additional exact-version test environment. /tmp/f5-phase1b-env is the working virtual environment. Recreate it from README.md if absent. Run python -m pytest -q from the repository root. pyproject.toml supports Python 3.10+.

## Entry points

- python -m simulator --database PATH starts the local trainee shell.
- python -m simulator.training --database NEW_PATH prepare creates a fresh seed-42 exercise.
- python -m simulator.training --database PATH checkpoint --checkpoint NEW_BASELINE creates a full checkpoint.
- python -m simulator.training --database PATH reset --checkpoint BASELINE restores the world atomically.
- save sys config and load sys config are trainee commands. Explicit load restores saved configuration and preserves runtime.
- Instructor runtime controls observe/probe/advance live in simulator.modules.ltm.runtime. Clock advancement applies the minimal scheduled health event. Full scenario authoring remains Phase 3.

## Accepted design and evidence

TMOS 17.x physical-appliance persona, native Linux, one trainee, persistent state across logins. SSH should launch the restricted simulator directly. Cosmetic spacing is flexible. HTTPS is the first custom monitor. Member request/session counters are under Traffic.

The owner-supplied specification is authoritative. No REST or real data plane. F5-maintained sources at e3fa4ed40ba0f5b902913ae36b51440e36965cc6 document administrative mappings and virtual-address lifecycle. Owner output examples are illustrative. Aggregation, timeout and workload policies remain documented approximations. Exact Reason strings, inherited defaults, qualified names and other coverage limits are in COMMAND_COVERAGE.md.

## Implementation map

simulator/cli contains grammar, binding, registry and local/replay shell. simulator/engine contains SQLite transactions, structural keys, saved revisions, checkpoint reset and dependency indices. simulator/modules/ltm contains bounded commands, views and synthetic runtime. simulator/rendering contains projection/formatter contracts. simulator/training contains minimal instructor preparation/reset. deployment contains the native OpenSSH fragment and recipe.

Database format is 2, and current LTM profile is ltm-fidelity-v4. Prior core/LTM profiles upgrade atomically. Legacy virtual records without address metadata preserve their earlier lifecycle. Reset restores running/saved records, runtime, RNG and pending events while advancing the target revision monotonically.

## Verification and cleanup

- 131 automated tests passed after Phase 2. The previous Phase 1G baseline was 116.
- Local PTY checks passed for prompt, creation/save, Tab, history, multiline recovery and exit.
- A wheel built successfully and ran the exercise outside the checkout.
- The OpenSSH fragment resolved correctly with sshd -T.
- Real loopback SSH authentication and command/subsystem/forwarding rejection were observed.
- Remote interactive SSH is blocked as described above.
- The isolated listener on port 22220 was stopped. Temporary private keys and the public-key file in /home/agent were removed. No live service needs to be preserved.
- /tmp/f5trainer-wheels holds the built wheel. /tmp/f5-wheel-verify holds an isolated package installation and disposable exercise. These paths are temporary and are not project deliverables.

## Phase 2 implementation map

simulator/modules/ltm/objects.py defines schema-driven TCP/UDP/HTTP/client-SSL profiles, cookie persistence, SNAT/SNAT pools, string data groups, iRules and synthetic certificate/key metadata. References include inheritance, virtual profiles/persistence/SNAT/iRules, and SSL certificate/key chains. Namespace references protect partitions and folders.

Structural blocks now retain their exact source text for stored iRules. No Tcl execution is present. The generic parser grammar/dispatcher routes remain object-independent. Context carries module and scope separately. Qualified names resolve through the shared key resolver.

all-properties resolves known custom-parent fields. Unknown built-in defaults remain absent. non-default-properties conservatively displays stored fields. reset-stats uses per-object baselines so resetting a pool does not reset node totals. Synthetic workload updates reset-relative maxima. Detailed fidelity limits are in COMMAND_COVERAGE.md.

## Exact next actions

1. Confirm the Phase 3 handoff and model/reasoning setting before entering that section.
2. Phase 3 should build scenario definitions, timed events, faults, snapshots, grading, review and synthetic diagnostics on the existing instructor/runtime contracts.
3. Preserve current data and re-run python -m pytest -q when extending those contracts.
4. SSH live deployment verification remains deferred and must retain automatic launch on login.

Python compatibility follow-up replaced Python 3.11 StrEnum with a shared string-valued Enum, preserving serialization and string formatting. Package minimum is Python 3.10.


## User validation follow-up

The owner is running the app on Python 3.10.12 and requested live object-name completion plus editable scenario files. Implemented Operation.object_kind metadata, provider-driven names, sorted prefix filtering, visible singleton menus and bare list inventory. Source names outside current scope are qualified. list ltm monitor now lists configured supported monitors.

JSON v1 import is available through python -m simulator.training --database NEW_DB prepare --scenario scenarios/basic-web.json. Imports stage and validate configuration/health/events before publishing a new database. This is the requested configuration intake follow-up. Full Phase 3 grading/diagnostics remains unauthorized.

145 automated tests pass on Python 3.10.12. Actual terminal checks passed for singleton VIP menus, the tr prefix's two pools, and training_p insertion. The hierarchy was checked against F5's SDK source at 3050df0079c2426af99b9a1b8f93d0b512468ff4. Current main includes the follow-up after publication.

Latest completion follow-up adds post-object options, enum values and nested property completion, plus list pool NAME members. Current full suite has 147 passing tests. Scenario-event controls and their final walkthrough remain planned for Phase 3/final handoff, per the owner. Next section remains Phase 3 / Sol / Medium, pending authorization.
