# Implementation roadmap

**Current position · Phase 6A complete. The instructor console and trainee SSH image are published on GHCR. The deployment follow-up adds password-only SSH through Docker Compose and configurable host ports. Optional Phase 6B requires a separate decision.** See [deployment](deployment/DOCKER.md) and [current verification](STATE.md).

The owner removed GTM/DNS simulation from project scope. It accounted for all of the former Phase 4C.

| Section | Model and reasoning | Deliverable and exit check |
| --- | --- | --- |
| 1A · Architecture | Astra / Extra High | Review the five documents, resolve scope decisions and record owner approval. |
| 1B · Grammar and binding | Astra / High | Local prompt, context, history, multiline input, parser, registry, help/completion and structured results. Bind nested sample inputs against test descriptors and reject unsupported forms. |
| 1C · Configuration engine | Astra / High | Implement identities, scopes, schema-versioned persistence, atomic edits, saved revisions and deterministic world checkpoints. Demonstrate rollback, reopen and isolation with engine tests. |
| 1D · Dependencies | Astra / High | Implement indexed typed edges, candidate-state validation, implicit-object hooks and deterministic invalidation. Test multi-object rollback, deletion constraints and propagation with synthetic test types. |
| 1E · Rendering foundation | Sol / Medium | Separate list/show/diagnostic projections and renderers. Demonstrate a configuration change and a runtime event through different views before expanding object coverage. |
| 1F · Initial LTM | Sol / High | Integrate the approved node, monitor, pool/member, virtual and virtual-address slice through the shell. Add evidenced types and properties to the registry, fixtures and matrix. |
| 1G · MVP acceptance | Sol / High | Run the vertical workflows in TESTING.md, including minimal seeded reset and remote SSH login directly into the same persistent simulator. Provide a native Linux deployment recipe for a dedicated trainee account. Supply runnable files, local startup instructions and supported limits. Record failures and uncovered criteria. |
| 2 · LTM fidelity | Sol / High | Extend profiles, persistence, SNAT, iRules metadata, data groups, certificate metadata, partition behavior, defaults, save/load fidelity and stats. Review each object family with positive and negative fixtures. |
| 3 · Training | Sol / Medium | Scenario schema, timed faults, workloads, snapshots, grading, review and virtual diagnostics. Reproduce runs by seed and accept equivalent solutions. |
| 4A · Network, system and administration | Sol / High | Bounded topology/reachability and configuration backup/restore; broader resource and administration coverage deferred. See PHASE4A.md. |
| 4B · HA/config-sync | Astra / High | Model peer divergence, sync eligibility, ownership and failover. Validate peer-local effects across a restart. |
| 5A · Output fidelity and deployment | Sol / Medium for templates | Expand verified release profiles, help, coverage and operator docs. Validate native CPU-only Linux packaging, persistent storage recovery and restricted SSH deployment documentation. |
| 5B · Regression | Sol / High | Run cross-module regression, isolation, safety and release-specific golden suites. Tests also accompany each earlier section. |
| 5C · Architectural review | Astra / Extra High | Audit extension contracts, evidence gaps, reproducibility, deployment limits and coverage claims. |
| 6A · Instructor web GUI | Astra / High recommended | Primary instructor interface with tabs, buttons and forms for scenario controls, authoring and review. Deliver a pullable Docker image with separate SSH and instructor HTTP port mappings and persistent storage. Verify SSH login directly into the simulator, web access and state after container replacement. No REST API. |
| 6B · Optional AI instructor | Separate approval and model selection | Consider local Ollama for hints and feedback; independent from the required GUI. |

The owner approved including small parts of later phases in the MVP. Include a minimal scenario baseline/reset harness and explicit save/restart coverage in Phase 1. Reserve full instructor workflows, detailed statistics and wider save/load fidelity for Phases 2–3.

**Handoff rule.** End each section with artifacts, checks actually run, pending fidelity questions, and the next eligible section/model. Update this position marker only after reporting that section's gate. Wait for the owner to authorize the next section so they can adjust session settings. Split later sections at model changes.

## Phase 1F work sequence

1. Gather the owner-selected basic monitor and version-tagged reference sessions. Record the initial configuration and health conditions for each session.
2. Register bounded object descriptors for node, monitor, pool/member, virtual and virtual-address behavior. Supply property codecs, identity resolution and evidence IDs. Add them through the existing operation registry.
3. Connect those descriptors to SQLite and a versioned LTM dependency profile. Wire the local shell to an explicitly selected persistent database. Implement evidenced implicit nodes and virtual-address lifecycle changes atomically.
4. Project configuration separately from administrative state, monitor health, effective availability and counters. Add release-specific formatters for the captured forms and deterministic instructor-side facts for state-transition tests.
5. Drive the supported commands through replay and interactive entry points. Verify references, duplicate/invalid edits, dependent status changes and reopen. Update coverage per form and list every remaining validation gap.

Use small verified slices as references arrive. The first slice can be explicit node creation and list/show, followed by its pool member. Command spelling and response wording need evidence before compatibility claims.

Deployment compatibility follow-up supports Python 3.10+, verified with all 131 tests on Python 3.10.12 and Python 3.12.14. The Phase 3 authorization boundary is unchanged.

User validation follow-up adds live object completion, bare list inventory and JSON v1 scenario intake. The suite now has 145 checks. Full Phase 3 remains at its handoff boundary.

Latest user validation follow-up provides schema-driven post-object/nested completion and list pool NAME members. Suite total is 147. Next is Phase 3 / Sol / Medium, including instructor event controls and the eventual walkthrough.

User validation correction within completed LTM/training scope: parent inheritance is runtime-only, monitor health is independent, and synthetic administrative audit/state-change logs are supported. That correction preceded the now-completed bounded Phase 4A.

Phase 4A exit: module composition, schema-driven network configuration, opt-in sampled reachability, configuration-only archives, legacy database/checkpoint compatibility, example scenario and deployment walkthrough are complete. Wider administration/resource objects remain deferred. The required instructor GUI is Phase 6A; optional AI is Phase 6B. Do not enter Phase 4B without the owner’s model/section handoff.

Owner validation follow-up after 4A adds nested pool-member creation, optional pool mode/monitor, schema-driven collection completion and prior archive compatibility. This is an LTM correction; Phase 4B remains unstarted pending handoff.

Whole-surface completion follow-up audits all registered routes/options/nested values across modules and adds typed live references plus a labeled offline reference catalog. Current generated coverage is 104 command routes / 366 schema positions; 139 F5-maintained resource paths are reference-only where unsupported. Complete TMOS 17.x grammar remains unverified because official reference retrieval is unavailable. This correction does not begin Phase 4B.

Phase 4B exit covers two independently stored peers, manual directional sync with dependency validation, conflict protection, trust/link exercises, one movable traffic group, restart/checkpoint isolation and peer-aware shell completion. See [Phase 4B](PHASE4B.md).

Phase 5A exit covers the illustrative LTM output profile, registry-generated help, Python 3.10 Linux wheel, checkpoint recovery and packaged ForceCommand validation. The cloud daemon’s PTY limitation and release evidence gaps are recorded in [TESTING.md](TESTING.md).

Phase 5B exit covers combined HA and topology replay, peer-local fault and workload isolation, config-only restore and diagnostic scope. All 269 tests pass on Python 3.10.12 and 3.12.14. [Checks and evidence](TESTING.md#phase-5b-cross-module-regression)

Phase 5C review reproduced stale peer selection across a live checkpoint reset and confirmed 269 passing tests on Python 3.10.12. [Findings and Phase 6A acceptance criteria](PHASE5C.md)


The authorized runtime follow-up adds VIP workload attribution and shared-pool aggregation, instructor VIP selection, and regressions for counters, resets, failures, replay and HA isolation. Optional AI remains outside this work.


The live dashboard redesign is proposed in deployment/LIVE_DASHBOARD.md, with an interactive preview in deployment/dashboard-preview.html. Approval of the live runtime behavior is the next boundary. Admin/admin credentials and missing-VIP browser validation are the immediate production follow-up.


The owner approved live dashboard implementation. Production now includes continuous scheduling, persistent per-VIP generators, node/member health overlays, cycling and contextual controls. Release gates passed with 290 tests on Python 3.10/3.12, browser workflow checks, background container acceptance and image publication. Optional AI remains a separate decision.

The authorized trainee troubleshooting follow-up adds simulated bash, virtual LTM/audit logs, inherited operational transition logging and fault-aware diagnostics. Release verification passed with 308 tests on both supported Python test runtimes, real SSH diagnostics and image publication. Optional AI remains a separate decision.

The authorized Scenario builder/environment/curl/logging follow-up is implemented. HTTP/HTTPS typed monitor alternatives and compatibility upgrades were approved by the owner. Image publication and the SSH/web/background/Compose release gates passed for revision ba529f3. Exact standalone VIP log wording remains a documented validation gap.


The authorized six-scenario practice pack is complete and published as image revision 6637fb7. It covers wrong member port, wrong monitor protocol, new deployment, member replacement, capacity expansion and VIP destination correction. All six imported and their reference solutions passed 50 objectives. Runtime support is limited to the necessary future-target/member-inventory grading and VIP destination edit. All 326 regressions passed on Python 3.10/3.12; the publication workflow passed SSH/web/background/Compose acceptance. Optional Phase 6B still requires a separate handoff.

The authorized scenario-authoring presentation cleanup is implemented as a web-only follow-up: template dropdown/load control, numbered authoring sections, full-width editor and responsive spacing. Existing scenario semantics and trainee behavior are unchanged. Nine instructor-web regressions and desktop/mobile browser checks passed. Revision 4398a4b is published after the GitHub Actions container acceptance groups passed. Optional Phase 6B still requires its own handoff.

The authorized instructor lifecycle follow-up adds automatic objective completion with persistent finish time and paused progression, plus confirmed deletion of custom saved scenarios. Implementation and Python 3.10/3.12 regressions/browser checks are complete. All four local and GitHub Actions container acceptance groups passed. Image revision 8ecff74 is published on GHCR; this follow-up is complete. This does not begin optional Phase 6B.

The authorized Network map follow-up adds a read-only live inventory/relationship tree, all/unassigned configuration, exact/* searches, status icons and expandable details. It also applies the owner's clarified unknown-member eligibility to shared pool/VIP/runtime evaluation. All 370 regressions passed on Python 3.10/3.12 and all four local container acceptance groups passed. GitHub Actions passed all four acceptance groups and published image revision 6c8c988. The Network map follow-up is complete. Optional Phase 6B remains outside scope.

The authorized sustained-traffic storage fix adds owner-selected 200-event operational retention, separate bounded traffic bookkeeping, legacy startup compaction, WAL/read-only open validation, cached projections, bounded writer admission and recoverable CLI/scheduler contention. All 379 Python 3.10/3.12 tests pass. All five local Docker acceptance groups passed, including aged-exercise repair and concurrent SSH/web traffic. GitHub Actions passed all five acceptance groups and published image revision c8ed59a. The storage follow-up is complete. This does not enter optional Phase 6B.

The authorized trainee Reason follow-up replaces instructor diagnoses with sourced appliance-level health/admin phrases across node/member/pool/VIP show projections. It includes evidence records and legacy log redaction. Node health-failure, parent-only member and no-default-pool VIP wording remain validation-limited and absent. All 389 Python 3.10/3.12 tests and five local container acceptance groups passed. GitHub Actions run 50576519801 passed all five container acceptance groups and published image revision a101cc3; an anonymous pull succeeded. This follow-up is complete and does not enter optional Phase 6B.

The owner-authorized trainee pause follow-up adds shared simpause/simrun controls and live RUNNING/PAUSED prompts in TMSH and simulated bash. The owner clarified that existing Pause behavior, including frozen health checks, must remain intact. Implementation, all 396 Python 3.10/3.12 regressions and all six local container acceptance groups passed. GitHub Actions run 51391564222 passed all six container acceptance groups and published image revision f1d1a6d; anonymous pull succeeded. The trainee pause follow-up is complete. Optional Phase 6B remains outside scope.

The owner authorized an ungraded service-desk training pack and in-place VIP profile editing before its backend HTTPS migration task. Flat profile add/delete/replace-all-with is implemented with canonical references, dependency updates, atomicity and completion. The new service-desk-shift scenario supplies ten customer tickets plus separate trainee inventory/instructor answers. All 407 final Python 3.10/3.12 tests and all ten reference task solutions passed; all six local container groups and an installed-image scenario/profile check also passed. Image revision e1783c1 passed all six release groups in GitHub Actions run 52593617023 and an anonymous pull. The service-desk/profile-editing follow-up is complete. Optional Phase 6B remains outside scope.
