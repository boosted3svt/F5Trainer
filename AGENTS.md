# F5Trainer development instructions

Read STATE.md first for the active authorized section and resume actions.

Read ARCHITECTURE.md, ROADMAP.md, COMMAND_COVERAGE.md and TESTING.md before changing the project. The owner-supplied bigip-simulator-project.md is the authoritative specification. Ask for it if a future session lacks access and a requirement depends on it.

- Start at the current position in ROADMAP.md. Work only in the authorized section using its agreed model/reasoning allocation. Report the next section and wait at the boundary. Changes to architecture or ambiguous appliance behavior that affect extensibility go to the owner.
- Target a native, single-trainee TMOS 17.x appliance simulation with direct SSH login into the simulator. Persist appliance state across logins. Exclude virtualization and multi-user session management. Validate command syntax and state-dependent wording. Cosmetic spacing is flexible.
- Keep parsing structural, binding schema-driven, and dispatch registry-based. Add a descriptor, narrowly scoped rules, views and tests for each new type. Preserve one authoritative state engine. Keep rendering read-only and separate configuration, administrative intent, operational state and statistics.
- HTTPS is the selected initial monitor. Initial reference output is illustrative TMOS 17.x. Use release-matched official references or sanitized owner transcripts for F5 syntax, defaults, output, errors and transitions. Mark missing evidence “requires validation.” Track support per form and property, distinguish simulator diagnostics, and reject unsupported input explicitly.
- Maintain atomicity, typed dependencies, independent appliance state, deterministic time and seeded replay. Exercise changes through the shell as well as at the component boundary.
- Implement synthetic management behavior only. Keep the trainee shell restricted. No REST, data-plane traffic, real probes, host command execution, host network changes, Tcl execution or arbitrary filesystem access. Instructor controls are separate. The core runs on CPU without AI.
- Update the roadmap and coverage matrix with actual scope, fixture references, checks run, unresolved decisions and next eligible milestone. Keep changes scoped and supply reproducible run instructions when a runnable deliverable exists.

- Research routine F5 syntax and semantics directly using official documentation and F5-maintained sources. Pin retrieved source revisions in the evidence record. Use existing knowledge to guide searches and label unverified details. Ask the owner for expertise when a significant ambiguity remains after research, or for appliance-only observations that available references cannot establish.


- The owner accepted Phase 1G with live SSH verification deferred to deployment and authorized Phase 2, which is now complete for the coverage matrix subsets. Phase 3 is complete for the documented bounded training engine. Phase 4A is complete for PHASE4A.md; Phase 4B is complete for PHASE4B.md. Phase 5A is complete for the bounded output/deployment slice. Phase 5B cross-module regression is complete. Phase 5C is reviewed in PHASE5C.md. Phase 6A is complete and published via GitHub Actions. Check STATE.md for the published revision. Do not begin optional Phase 6B without a new handoff. Retain ForceCommand auto-launch for the designated username. Phase 6A delivers a pullable Docker image with bundled OpenSSH, a separate instructor web port and a persistent data volume. Keep STATE.md, ROADMAP.md and TESTING.md synchronized after any meaningful progress or blocker.
- The project has a local checkpoint commit. Preserve subsequent working-tree changes. Do not clean/reset them. Do not assume temporary virtual environments, keys or processes persist. Recreate dependencies from pyproject.toml if needed.

- Pool-member list output must show administrative session/state consistently: user-enabled/user-up defaults, user-disabled for graceful disable, user-down for forced offline. The owner clarified that live monitor health belongs in show. Preserve monitor health independently when changing administration.

- Availability must propagate node → member → pool → default-pool VIP. Empty/all-ineligible pools make the VIP unavailable while its administration remains enabled. Node failures project disabled(parent) only in show Session Status; list retains member-owned configuration and preserve their own overrides for recovery.

- Phase 4A topology is opt-in per scenario. Configuration archives exclude instructor runtime/progress and are not appliance-compatible UCS files. Instructor GUI is required at final handoff, separate from optional AI; preserve no REST. GTM/DNS simulation is outside project scope by owner decision.

- Pool-member creation/add/replace must accept endpoint atoms and nested property blocks. Do not require explicit pool mode/monitor; round-robin has sourced default provenance, and an unspecified monitor stays absent. Preserve v1 configuration archive restore compatibility under appliance-network-v2.

- Completion is a release requirement for every command route, argument, property, reference value and nested block across every module. Declare typed reference kinds/built-ins, enum choices, sequence/entry schemas and free-input hints with simulator/cli/values.py. Do not patch isolated command strings in the completer. New object descriptors must inherit the generic completion traversal.
- Before declaring command work complete, run the whole-surface completion contract regressions, test live names/prefixes/namespace/collection behavior and regenerate COMPLETION_COVERAGE.json with python -m simulator.cli.completion_audit. Keep LTM_COMMAND_INVENTORY.md and the source/evidence limits current. The owner explicitly requested unimplemented catalog entries in Tab with a reference-only/not-implemented label; these must never become executable or acquire invented property grammars.

- In paired exercises bind commands, completions, diagnostics and grading to the selected device. Keep shared configuration policy explicit, validate destination dependencies atomically and preserve independent runtime and saved revisions. Ownership transfer and config-sync are separate operations.


- The owner approved and authorized the live dashboard. Preserve one container scheduler, one-second ticks, continuous progression during trainee disconnection, and persistent underlying faults after administrative mitigation. Use instructor control locking for GUI mutations and scheduler ticks, singleton locking for the scheduler, and repository transactions across peers. Keep manual advancement gated on Pause once live state exists. Fault overlays must preserve underlying scenario health, topology and trainee administration on Stop/Delete. Restore includes live pause/phase/settings and rebases wall-time anchors.
