# Resume checkpoint

## Current position

Phase 1G is authorized. Local MVP acceptance passed with 116 automated tests, a local PTY exercise, packaged-wheel verification, saved load after restart and deterministic scenario reset. The outstanding gate is native interactive SSH auto-launch/reconnect from another desktop. Phase 2 is unauthorized.

Continue remaining 1G work autonomously when the SSH prerequisite exists. Do not request the owner to relay routine F5 search results. Stop at a section boundary or a concrete blocker.

## Concrete blocker

The selected cloud container runs as agent (uid 1000). An isolated OpenSSH daemon accepted the test public key with StrictModes enabled. Remote commands, subsystem requests and TCP forwarding were rejected. Interactive SSH then aborted during PTY ownership/login-record handling. sudo is unavailable, so the task cannot start a root-managed native sshd.

Local interactive simulator behavior and the effective native deployment configuration passed independently. Access from another desktop and a root-managed SSH interactive session have not been verified. See deployment/SSH.md for the exact native recipe. Do not alter the managed Cloud system SSH service.

## Workspace

Use /workspace/F5Trainer. The work branch contains a local checkpoint commit of the project and current documentation. Use git log -1 to identify it. Preserve any subsequent working-tree changes. No push has been made.

Python 3.12.14 was used. /tmp/f5-phase1b-env is the working virtual environment. Recreate it from README.md if absent. Run python -m pytest -q from the repository root. pyproject.toml supports Python 3.11+.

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

Database format is 2, and current LTM profile is ltm-create-v3. Prior core/LTM profiles upgrade atomically. Legacy virtual records without address metadata preserve their earlier lifecycle. Reset restores running/saved records, runtime, RNG and pending events while advancing the target revision monotonically.

## Verification and cleanup

- 116 automated tests passed.
- Local PTY checks passed for prompt, creation/save, Tab, history, multiline recovery and exit.
- A wheel built successfully and ran the exercise outside the checkout.
- The OpenSSH fragment resolved correctly with sshd -T.
- Real loopback SSH authentication and command/subsystem/forwarding rejection were observed.
- Remote interactive SSH is blocked as described above.
- The isolated listener on port 22220 was stopped. Temporary private keys and the public-key file in /home/agent were removed. No live service needs to be preserved.
- /tmp/f5trainer-wheels holds the built wheel. /tmp/f5-wheel-verify holds an isolated package installation and disposable exercise. These paths are temporary and are not project deliverables.

## Exact next actions

1. If a native host with root-managed OpenSSH becomes available, install the wheel/venv and dedicated f5trainee account using deployment/SSH.md.
2. Validate authentication, immediate simulator prompt, create/save, exit and reconnect/list from another desktop. Also verify command, file-transfer and forwarding rejection.
3. Record results in TESTING.md, update this checkpoint and ROADMAP.md, then close the 1G gate.
4. Wait at the Phase 2 model/section boundary after 1G completion.
