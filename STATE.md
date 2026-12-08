# Resume checkpoint

## Current position

Phase 3 is complete for the bounded training engine described in COMMAND_COVERAGE.md. The phase began with 147 tests. Current suite has 187 tests after the node/member/pool/VIP dependency follow-up. Python 3.10.12 validation passed; the prior 167-test baseline also passed on Python 3.12.14. The installed wheel passed prepare/trainee/grade checks outside the checkout. Final evidence is recorded in TESTING.md. Next eligible section is Phase 4A, networking/system/administration, using Sol / High. Wait for the owner's section handoff.

The owner accepted Phase 1G with live SSH verification deferred to deployment. Automatic simulator launch on SSH login for the designated username remains required. This does not block further development.

## Workspace and recovery

Use /workspace/F5Trainer. Preserve any working-tree changes. Check git status and git log -1 before resuming. Completed checkpoints are pushed to main with the owner's established authorization. No force push or reset is needed.

Python 3.10.12 is the owner's runtime. /tmp/f5-py310 is the exact-version test environment. /tmp/f5-phase1b-env uses Python 3.12. Recreate environments from README.md if temporary paths are gone. Run python -m pytest -q.

## Current entry points

- python -m simulator --database PATH starts the trainee shell.
- python -m simulator.training --database NEW_PATH prepare --scenario FILE imports JSON version 1 or 2.
- Instructor actions include status, advance, fault, recover, probe, grade, review, checkpoint and reset.
- Trainee diagnostics include show sys log ltm and run util ping/curl with one target.
- Full examples and event-control walkthrough are in scenarios/README.md.
- scenarios/failed-web-member.json provides a graded exercise with equivalent mitigation alternatives.
- scenarios/basic-web.json remains a version 1 configuration/completion example.

## Accepted boundaries

TMOS 17.x persona, native Linux, one trainee. No REST or real data plane. Custom HTTPS monitors are simulated. Cosmetic spacing is flexible. Unknown defaults/reason wording remain unverified. The TMSH surface advertises supported forms only.

The exact-status and default evidence gaps from earlier phases persist. The instructor/diagnostic output is explicitly simulator output. Ping/curl are repository lookups and do not invoke tools. Networking, HA, GTM and more diagnostic families retain later roadmap phases.

## Implementation map

- simulator/cli handles grammar, metadata-driven completion, binding, registry and interactive/replay entry.
- simulator/engine handles SQLite format 2, structural identity, saved revisions, snapshots and dependency indices.
- simulator/modules/ltm handles configuration and synthetic runtime. The profile is ltm-fidelity-v4.
- simulator/training/scenario.py stages and validates scenario imports.
- simulator/training/control.py exposes instructor operations.
- simulator/training/grading.py validates and evaluates the non-executable rubric.
- simulator/training/tracking.py records command outcomes, observations and configuration differences.
- simulator/engine/events.py records synthetic log events.
- simulator/diagnostics/commands.py implements the allowlist without host I/O.

Registry tracking wraps a command in one SQLite transaction. Handler edits use savepoints. A rejected handler is rolled back before a failure trace is committed. Unexpected trace/storage failures roll back the command. Observation evidence records generated output, never inferred understanding. Grade uses final state and explicit any_of alternatives.

Advancement splits at event and timeout boundaries. Equal-time events retain input order. Reset restores objects, saves, clock, RNG, hidden faults, rubric, logs, history and pending events while advancing the target revision monotonically. Separate databases remain independent.

## Deployment status

The isolated SSH daemon used during Phase 1G was stopped and temporary private keys were removed. This cloud container could authenticate and enforce command/subsystem/forwarding rejection, but its unprivileged daemon could not complete a PTY login. Native deployment verification remains deferred. deployment/SSH.md retains the ForceCommand recipe for f5trainee.

## Next actions

1. Confirm the Phase 4A model/section handoff.
2. Expand networking/system/administration through the existing descriptor, state and event contracts.
3. Preserve JSON v1/v2 and Python 3.10 compatibility.
4. Update this checkpoint, roadmap, coverage and tests after meaningful work. Do not enter HA/GTM or later phases without their section handoffs.

Latest user validation follow-up fixes member identity and brace completion in nested edits. Correct form is members modify { web02:80 { session user-disabled state user-down } }. The reported flat form remains rejected with actionable guidance. Phase 4A handoff remains pending.

Latest follow-up makes pool list project session/state for all members without changing stored records. The owner subsequently clarified that list reports administrative values only. Defaults project user-enabled/user-up and manual overrides remain intact. Health belongs in show. Legacy databases need no migration for this display change. Phase 4A remains pending handoff.

Latest owner clarification is authoritative for member list semantics. Untouched and explicitly re-enabled members both display user-enabled/user-up. A failed monitor remains down in show even after administrative re-enable. Legacy monitor-derived stored fields are normalized in the list projection without a database rewrite.

Latest owner clarification requires eligibility propagation to VIP availability. Implemented empty/all-ineligible pool → unavailable VIP with State enabled. Node failures leave member list configuration unchanged and project disabled(parent) only in show. The marker is derived, never a stored manual override. Parent health failure does not earn manual-mitigation grading credit. Recovery preserves independent member administration.

Latest owner correction separates inherited runtime status from configuration. Node forced-offline does not change pool list output. Runtime forced-offline administration, member probe result and parent health remain separate. Synthetic administrative audit and dependent state-change logs are atomic, persistent and accessible via show sys log audit/ltm. Exact reason/syslog wording still requires validation. Phase 4A remains pending.
