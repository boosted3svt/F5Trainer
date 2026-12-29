# Validation and acceptance

The full suite has 243 passing automated tests after the whole-surface completion follow-up. Phase 1G was accepted with live SSH verification deferred. The full test command is python -m pytest -q. Current resume state and the deferred SSH deployment check are in [STATE.md](STATE.md).

## Automated coverage

| Suite | Verified behavior |
| --- | --- |
| Phase 1B | Structural grammar, quoted/nested/multiline input, descriptor binding, module context, help/completion, unsupported forms and replay recovery |
| Phase 1C | Scoped identities, property origins, transaction rollback, interrupted writes, saved revisions, process resume, checkpoints and appliance isolation |
| Phase 1D | Typed graph indices, candidate-state validation, implicit hooks, reference constraints, influence ordering, migration and rollback |
| Phase 1E | Detached projections, field order/origins, formats, profile registration and diagnostic routing |
| Initial 1F views | Owner illustrative node/pool layouts, optional member details, persisted observations and errors |
| 1F creation/admin/runtime | Commands, HTTPS monitor attachment, nested edits, reference failures, derived pool/virtual health, workloads, timeout/recovery, shared virtual-address lifecycle and no network/host-command execution |
| Phase 1G | Saved load through a new CLI process, seeded scheduled-fault reset/replay, invalid reset atomicity, instructor CLI, existing-file protection, independent worlds and SSH entry guard |

## MVP acceptance outcome

| Criterion | Outcome |
| --- | --- |
| Local interactive appliance-style shell | Passed with prompt, object creation/save, Tab, history, multiline recovery and exit |
| Node/pool/monitor/virtual creation and configuration views | Passed through the normal CLI |
| Operational state and synthetic statistics | Passed for the bounded model |
| Member administration and synthetic fault propagation | Passed through member/pool/virtual state |
| Reject duplicates, invalid properties and referenced deletions | Passed with atomic rollback and explicit simulator diagnostics |
| Save, restart and restore selected configuration | Passed with load sys config in a fresh process |
| Repeatable seeded scenario reset | Passed, including a scheduled health fault and workload replay |
| Independent appliance/database state | Passed |
| No simulated data-plane network or shell activity | Passed under network/process guards |
| Build and installed package outside the checkout | Passed, including grammar resources and instructor entry point |
| SSH authentication and prohibited access checks | Passed using an isolated loopback daemon |
| Interactive SSH auto-launch/reconnect from another desktop | Deferred by owner. Native deployment verification remains pending. |

## SSH evidence

The test daemon ran on loopback port 22220 with a task-specific key and StrictModes enabled. Rootless authentication initially rejected key paths because the cloud filesystem maps root-directory ownership. A temporary public-key file under the task user's home allowed authentication.

Remote-command invocation returned the simulator's interactive-login rejection. SFTP returned subsystem request failed. TCP forwarding returned administratively prohibited. PTY login then failed at chown/login-record handling in the unprivileged daemon. sudo is absent. The host-managed system SSH service and configuration were preserved. The test daemon and temporary public-key file were cleaned up after validation.

The native deployment fragment resolved correctly with sshd -T. Its syntax/configuration validation is distinct from an actual root-managed interactive login. Follow [deployment/SSH.md](deployment/SSH.md) for that final check.

## Reference and fidelity rules

Record release/build, initial state, module context, exact command and resulting output for captured references. Retain wording, token boundaries and field associations while allowing cosmetic spacing differences. Owner node/pool examples are illustrative and carry no exact point-build claim. F5-maintained source commits are linked in COMMAND_COVERAGE.md.

Simulated aggregation, probe timing and workload rules remain approximations pending appliance validation. Trainee Reason fields use sourced state-based phrases; unverified variants remain absent (fixtures/ltm/REASON_VALIDATION.md). Source-independent invariants such as atomicity, determinism and isolation are tested separately from release fidelity.

## Resume and rerun

The tests create temporary databases and leave project exercise files untouched. Instructor prepare requires a new path. Checkpoint refuses to replace an existing file. Reset is an explicit full-world operation, restores running/saved state and runtime atomically, and advances the world revision monotonically. Use it while the trainee is disconnected. Further training authoring, diagnostics, grading and broader release fixtures retain their later roadmap gates.


## Phase 2 regression

tests/test_phase2.py adds 16 checks. They cover parent inheritance and cycles, custom profile/persistence/SNAT virtual references, partition/folder isolation, collection edits, stored iRule source, SSL metadata dependencies, save/load/reopen, scoped statistics reset, normal CLI migration, atomic invalid edits, no host/network execution, standalone SNAT and cross-partition address cleanup.

One obsolete rejection case for fully qualified names was replaced by positive qualified-name and invalid-path coverage. The total grew from 116 to 131. Namespace tests also verify that node counters and virtual-address cleanup remain isolated when partitions reuse identical names and addresses.

Known built-in defaults and exact F5 errors remain evidence gaps. Successful tests establish simulator contracts and persistence invariants, rather than full release fidelity.

## Python 3.10 compatibility

All 131 tests passed on CPython 3.10.12 and 3.12.14. This includes subprocess CLI entry points, persistence, enum values and instructor reset. Dependencies resolved and installed in an isolated 3.10.12 virtual environment.

## User completion and JSON validation

tests/test_completion_scenarios.py adds 14 tests covering alphabetized components, all pool names, single/multiple/no prefix matches, singleton VIP names, nodes, relative modules, qualified scopes, live deletion, bare list inventory, JSON determinism, bad inputs and existing-database preservation. Invalid JSON keys/versions/events are explicit errors. Staging prevents partially committed exercise files.

Actual PTY validation on Python 3.10.12 verified a visible single-VIP menu, two pool-prefix choices and unique-prefix insertion followed by successful command execution. Full suite total is 145.

Post-object completion follow-up passes 147 tests on Python 3.10.12. Tests cover pool members selection/prefixes, relative module routes, consumed options, monitor property/enum values, collection actions, nested member properties and an executable members-only configuration view. One prior rejection test was replaced because list pool members is now supported.


## Phase 3 training validation

tests/test_phase3.py adds 20 checks. The suite verifies equivalent mitigation paths, member-specific output evidence, failed-command/syntax traces, final-state comparisons, hidden-rubric isolation, timed fault/recovery, equal-time event order, workload integration, snapshot replay of state/RNG/history/logs/grade, synthetic diagnostics under host/network guards, strict invalid-rubric rejection, independent databases and normal instructor/trainee CLI entry.

An injected audit failure verifies that configuration and review records share one atomic transaction. Structured conditions compare actual supported fields, so a missing field cannot pass a null comparison. Generated output exposure is distinguished explicitly from trainee understanding.

All 167 tests passed on Python 3.10.12. All 167 tests also passed on Python 3.12.14. A freshly built wheel installed outside the checkout successfully prepared the graded exercise, ran trainee commands, persisted the trace and produced a passing grade. Native SSH interactive validation remains deferred and is outside these test claims.

The reported v2 member-edit follow-up passes 170 tests on Python 3.10.12. Added checks cover modify-pool names, live member prefixes, brace openers, nested properties, subsequent members, rejection/rollback of the reported flat form and execution of the correct forced-offline form. Actual PTY validation used the v2 graded scenario and completed web02:80 and user-disabled before executing and observing offline status.

The member-list visibility follow-up passes 172 tests on Python 3.10.12. Two regressions verify always-present session/state on fresh and reopened records, unknown/healthy/failed states, inventory and members-only forms, no configuration/runtime mutation during untracked reads, all reported administrative transitions and save/load preservation.

The clarified administration follow-up verifies uniform user-enabled/user-up defaults for untouched and restored members, preservation of manual overrides, read-only legacy normalization and re-enabling while monitor health stays down. The owner’s latest clarification supersedes the earlier monitor-derived list projection. All 174 tests pass on Python 3.10.12.

The dependency-hierarchy follow-up adds 11 checks covering the exact all-disabled command, empty/repopulated pools, health/admin/forced node failures, unknown disabled members, parent markers, shared nodes, recovery with member override preservation and grading isolation. Existing propagation coverage was corrected to expect unavailable VIP status when all members are ineligible.

Configuration/runtime separation adds two regression workflows: unchanged pool listing across parent force/recovery, independent monitor transitions under force, persisted audit/state-change views, no-op/health audit isolation and rejected-edit rollback. All 187 tests pass on Python 3.10.12 and Python 3.12.14.

## Phase 4A validation

All 209 tests pass on CPython 3.10.12 and 3.12.14. tests/test_phase4a.py adds 22 checks: missing-route diagnosis/repair/grading, independent application faults, interface administration and down/unknown links, read-only configuration/status separation, longest-prefix routing and unresolved gateways, ambiguous paths, reference deletion/rollback, namespace isolation, nested completion, archive recovery of changed/deleted objects, no-overwrite/path restrictions, invalid-archive rollback, peer isolation, full-world reset, legacy JSON behavior, rejected scenario publication, legacy-profile migration/read-only checkpoint restore, HTTPS topology gating, collection edits, route immutability, invalid IPv4 codecs and host/network execution guards.

The prior profile-upgrade regression now asserts the current composed appliance profile. The engine's module-neutral configuration replacement disables implicit object repair so incomplete archive references fail atomically. Prior declared LTM checkpoints are validated/reindexed without modifying their source files.

Built a wheel through the isolated uv build backend, installed it at /tmp/f5trainer-phase4a-installed, and ran normal instructor/trainee entry points outside the checkout on Python 3.10.12. The acceptance workflow prepared missing-backend-route.json, observed unavailable status, created the missing route, advanced one second, observed availability, saved an archive, forced the member offline, restored the archive, observed recovery and produced a passing grade. The installed simulator module path was verified to come from that target directory. Initial pip attempts lacked pip/setuptools in the temporary test environments; the isolated build succeeded.

These establish the bounded simulation contracts, not full 17.x appliance fidelity. New operational views/reasons/logs are synthetic. Physical inventory/link state is explicit JSON, topology sampling is instructor-controlled, real UCS compatibility is excluded, and native SSH verification remains deferred.

## Owner nested member creation follow-up

All 220 tests pass on Python 3.10.12 and 3.12.14. tests/test_member_creation.py adds 11 checks covering the exact reported command, omitted optional pool fields, default provenance, dependency/persistence/save/load, mixed entries, named node creation/resolution, nested add/replace/delete, invalid-address/conflict/duplicate rollback, creation and action-specific completion, and restore of prior-profile UCS-style archives. An absent monitor receives no invented health; unsupported HTTPS probe input reports a simulator error.

Actual Python 3.10.12 PTY verification completed the collection opener after members add and the address property from a partial a, submitted the nested command, and verified its committed member record. No parser or dispatcher changes were needed. Phase 4B remains pending.

## Whole-surface completion validation

All 243 tests pass on Python 3.10.12 and 3.12.14. tests/test_completion_contract.py adds 23 checks covering the exact virtual default-pool reference, live deletion, relative modules, ten typed scalar/nested/list references, namespace-qualified names, quoted prefixes, cursor suffix preservation, recursive collections, non-inserting free-value hints, every registered command-route word and option keyword, every declared finite/nested schema, reference-only catalog labels/rejection, a future synthetic descriptor using the same contracts, network references/navigation, no host/network calls or state mutation, and missing-reference inventory without an invalid closing-brace suggestion.

The generated COMPLETION_COVERAGE.json contains 104 registered command routes and 366 keyword/value/schema positions across modules; 62 command routes are LTM. Tests walk the registered surface rather than enumerating only previously reported missing positions. Regenerate the audit with python -m simulator.cli.completion_audit after descriptor changes.

Actual Python 3.10.12 PTY validation showed all three pools at modify ltm virtual training_vip pool Tab, completed training_se to training_second_pool and committed the selected reference. A newly built wheel installed outside the checkout verified live pool-reference completion and all 139 packaged reference paths on Python 3.10.12. Existing UCS/profile regression remains green; no state/dependency profile change was needed.

Catalog coverage is source-bounded: all resource paths extracted from 22 pinned F5-maintained SDK modules, not a verified exhaustive TMOS 17.x grammar. CloudDocs redirect/503 and TechDocs 404 retrieval failures are recorded in LTM_COMMAND_INVENTORY.md. Unimplemented verbs/resources are labeled and rejected; unsupported property syntax is deliberately not fabricated.

## Phase 4B validation

All 260 tests passed on CPython 3.10.12 and 3.12.14. The 17 cases in `tests/test_phase4b.py` exercise both viewpoints, push/pull, independent edits and explicit overwrite, preservation of destination-local objects and saves, graph-validation rollback, disconnected and untrusted pairs, checkpoint/reopen, single-owner workload, per-peer health deadlines on one clock, stale member observation removal, scenario validation, peer-specific startup, completion and ordinary CLI entry points.

The generated paired-shell audit covers 115 routes and 375 schema positions. Route-word tests walk the HA surface. Name tests cover group, device and traffic-group values, prefix matching, qualified group names and the optional full-push flag.

An offline wheel build and install were exercised outside the checkout on Python 3.10.12. A real PTY showed the group-name Tab menu, completed a partial group name, submitted the push, transferred ownership and switched peers. A new shell process opened B and read the synchronized node description, In Sync status and B’s active ownership. An initial install used a read-only default uv cache. Selecting the writable build cache completed installation.

Exact TMOS 17.x output still requires an appliance capture. The comparison, rollback and ownership tests validate simulator behavior. [Scope and reproduction](PHASE4B.md)

## GTM/DNS scope removal

After removing the GTM navigation placeholder, all 260 tests passed on Python 3.10.12. The generated completion audit still matches the checked-in executable command inventory.

## Phase 5A output fidelity and deployment

All 265 tests passed on Python 3.10.12 and 3.12.14. Five new checks cover node/pool/member template structure, the HTTPS illustrative reference, resolved scope and quoted monitor strings, registry-derived help, and save/load after recovering a higher-revision checkpoint into a fresh database. The command completion audit matched the checked-in inventory of 115 routes and 375 positions.

Built the pure Python wheel on Linux and installed it with its dependencies in a clean Python 3.10.12 virtual environment. Ran the installed console command and isolated module invocation outside the checkout. Prepared the paired scenario, synchronized a change, transferred ownership, created a checkpoint and ran SQLite `quick_check`. Restored into a fresh database, reopened B to verify its synchronized configuration and active role, then saved and loaded a newer configuration successfully.

OpenSSH 10.0p2 accepted the shipped fragment and resolved the expected per-user ForceCommand. An isolated loopback instance authenticated an ephemeral key and rejected remote command execution, SFTP and forwarding. The installed ForceCommand invocation launched directly in a local PTY, completed a command with Tab and exited cleanly. Over SSH the unprivileged daemon authenticated but aborted before invoking the simulator, reporting a PTY ownership error and inability to write login records. Interactive SSH launch and reconnect remain to be verified on a root-managed host. [SSH checks](deployment/SSH.md)

F5’s online 17.0.0 pool and HTTPS monitor reference endpoints returned HTTP 503. The LTM templates use the owner’s illustrative 17.x fixtures. Exact point-build text, defaults and additional monitor fields require a validated reference. [Coverage and evidence](COMMAND_COVERAGE.md)

## Phase 5B cross-module regression

All 269 tests passed on Python 3.10.12 and 3.12.14 via `python -m pytest -q`. The completion audit matched the checked-in inventory of 115 executable routes and 375 schema positions. The existing illustrative TMOS 17.x output, parser, dependency, atomicity, and host/network isolation tests ran in both suites.

Four tests in `tests/test_phase5b.py` use the normal trainee registry and instructor controls together. The paired exercise combines a missing backend route, manual config sync and failover, peer-local fault injection, synthetic workload, grading and deterministic checkpoint replay after reopen. Repeated runs produce identical trainee output, histories, events and grades. Both configuration restore commands are checked against a replaced HTTPS monitor. They retire observations tied to the replaced configuration on the selected peer while preserving the clock and pending health events. Diagnostics are checked with the same VIP address in two partitions and unknown health on the selected VIP.

The new restore and diagnostic tests reproduced the bugs before the fixes. Exact point-build appliance output still needs a validated capture. End-to-end SSH launch, instructor web access and persistence across Docker container replacement remain Phase 6A checks.

Phase 5C review reproduced stale peer selection across a live checkpoint reset and confirmed 269 passing tests on Python 3.10.12. [Findings and Phase 6A acceptance criteria](PHASE5C.md)

## Phase 6A deployment acceptance

All 272 tests passed on Python 3.10.12 and 3.12.14. Form regressions cover scenario validation and atomic publication, scheduled member failures, full-exercise restore, scoped file names and peer selection. The container smoke test builds on real OpenSSH and localhost HTTP. It checks authentication, CSRF rejection, connected-peer restore refusal, trainee writes visible in Review, an instructor advance while connected, reconnect and replacement with retained host identity, credentials and exercise state. It passed locally using the Docker image. Run it before each GHCR publication. [Smoke test](deployment/container/smoke.py) · [Deployment](deployment/DOCKER.md)

The same smoke test passed on GitHub's Linux runner before publication. A second local check overlapped 50 instructor Review requests with 15 trainee virtual-server listings. All succeeded, with median Review latency of 15 ms and maximum 32 ms in that run. An anonymous Docker pull retrieved the published digest, and the full smoke test passed against that digest. [Publication run](https://github.com/boosted3svt/F5Trainer/actions/runs/48474278282)

The publication smoke test also launches the repository Compose file with temporary port mappings and a password secret. It checks the HTTP sign-in boundary, password-only SSH auto-launch, a trainee command, and rejection of a wrong password and key-only login. The original public-key deployment remains covered separately.

Scenario-start follow-up adds two regressions through instructor HTTP forms. They cover the connected-trainee lock, preserved scenario selection, explicit retry, a 60s → 0s restart, initial member recovery, a pending 15s failure, and restarting the same scenario. All five instructor-form tests pass on Python 3.10.12.

## VIP workload attribution follow-up

All 281 tests pass on Python 3.10.12 and 3.12.14. New regressions cover two VIPs sharing a pool, matching byte/packet/request/connection increments, single-VIP inference, ambiguous/mismatched/missing-target rollback, legacy pools without VIPs, independent VIP/pool resets, scheduled health failure, deterministic checkpoint replay, instructor form traffic, CLI --virtual and HA ownership/isolation. The Docker smoke test generates six requests through the instructor form and reads six incoming packets from the VIP over real SSH. Public-key and password-only Compose login, host-key persistence, exercise replacement and retained storage checks pass.

The image publication run passed both SSH/web and password-only Compose smoke checks. An anonymous pull verified the published image. [Publication](https://github.com/boosted3svt/F5Trainer/actions/runs/48567151137)


Instructor design follow-up checks cover browser-side VIP requirements, authenticated script delivery, default admin/admin credentials and rejection of the old instructor username. Headless Chromium exercised the standalone preview's guided selectors, traffic start, cyclic health transitions, stop/delete actions, mobile overflow and JavaScript errors. The preview uses sample objects and does not drive the production repository.

All seven instructor-form tests passed on Python 3.10.12. The admin/admin image passed local and GitHub Actions container smoke checks, including SSH/web and password-only Compose deployment.

## Live instructor dashboard release

All 290 tests passed on Python 3.10.12 and 3.12.14. The live-runtime regressions cover independent VIP rates into a shared pool, pause/resume, cycling through trainee mitigation, inherited node faults, underlying health preservation, checkpoint replay, legacy restore defaults, stale targets, invalid-input atomicity, HA owner-local workloads and graceful stop of a generator with unsupported counter inputs.

Headless Chromium exercised real authenticated HTML forms, guided selectors, rate configuration, cycling, automatic HTML panel refresh, preserved unfinished inputs, and a 390px viewport. The container acceptance test verified continuous progression without an open browser or SSH session, freezing under Pause, persisted generator/fault state and counters after replacement, plus the existing SSH/web/password-only Compose checks. A duplicate scheduler is rejected by its singleton lock. Runtime UI refresh is two seconds and scheduler resolution is one second.

The publication workflow passed all three container acceptance groups, including rejection of a duplicate scheduler, and an anonymous pull retrieved the released digest. [Release workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48649084638)

## Simulated bash and fault-aware diagnostics

All 308 tests passed on Python 3.10.12 and 3.12.14. Added regressions cover shell-mode entry/exit, one-shot TMSH quoting, bounded echo summaries, virtual cat/tail, diagnostics during node/member failures and recovery, dependent status transitions, persisted logs, read-only diagnostics and completion across shell commands, log paths, known targets and nested TMSH syntax. The administrative invariant test now excludes the derived operational-log cache alongside logs/audit metadata while continuing to assert unchanged health/counters.

Negative tests forbid host process/network calls and reject arbitrary file paths, pipelines, redirects, expansion, unsupported tools and file URLs. The completion contract suite passed and the regenerated audit covers 116 registered routes and 375 schema positions. The LTM reference catalog remains 139 paths.

Real SSH acceptance passed simulated-bash Tab completion, log reads, one-shot tmsh and return to TMSH. An instructor node fault made both ping and curl report unavailable. Stopping it made both available again. The same container checks also verified continuous background operation, pause/persistence, host identity and password-only Compose login. Exact TMOS 17.x utility output and syslog wording remain validation-limited in fixtures/diagnostics/evidence-001.json.

The simulated-bash release passed the GitHub Actions container checks and an anonymous pull verified the published image. [Publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48656018627)

## Scenario builder and backend environment release

Full Python 3.10.12 and 3.12.14 regression runs passed 317 tests. The final environment-focused run passed nine tests, including HTTP/HTTPS, protocol/port mismatch, Host/URI 404, receive mismatch, all 120 supported flag-order permutations, short clusters, TLS trust, administrative/live faults, atomic invalid scenario staging, HTTP dependency protection and populated legacy database/checkpoint/UCS upgrades.

Headless Chromium passed wizard navigation, automatic defaults, a deliberate wrong member port, staged Save and start, catalog publication, mobile overflow and JavaScript checks. Log regressions verify syslog-style member/pool transitions, recovery, marked VIP fallback and tail behavior. Exact VIP text and point-build code variants remain validation-limited.

The release image passed GitHub Actions SSH/web, background scheduler and password-only Compose acceptance. [Publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48677980984)


## Six-scenario practice pack

All 326 tests passed on Python 3.10.12 and 3.12.14. Each of six JSON files imported and its guide solution passed every objective, totaling 50 objectives. New-deployment tests also used reversed profile order. Additional regressions verify strict missing-target validation without opt-in, shared virtual-address preservation, old-address cleanup and rollback of an invalid pool/destination edit. Local Docker SSH/web/background/Compose acceptance passed. The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48817912381) passed the same container acceptance groups and published revision 6637fb7.

## Scenario authoring presentation cleanup

All nine existing instructor-web tests passed on Python 3.10.12. Headless Chromium loaded all 11 bundled templates through the new dropdown and compared editor values with each source file. It saved a copied scenario through the existing validation action, compared the saved JSON and verified the running exercise database remained byte-identical across loading and saving. Layouts at 390, 600, 768, 1024 and 1440px had no horizontal overflow or JavaScript errors. Desktop and mobile screenshots were captured. Scenario files and the training engine were unchanged.

The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48819361596) built and published revision 4398a4b after all SSH/web, background scheduler and password-only Compose acceptance groups passed.

## Automatic completion and library deletion

All 336 regressions passed on Python 3.10.12 and 3.12.14. Final changed-path checks passed 19 tests on 3.10 after atomic initialization/injection updates. New coverage includes command/observation completion, monitor/event completion at the exact second before a later failure, frozen counters/fault phase/events, rejection of Resume/manual advance, empty-rubric behavior, both-peer completion, checkpoint/reopen preservation, fresh attempts, and immutable completion time after subsequent trainee edits.

Web checks cover completion banners, start/rearm, confirmation-only GET, deletion during an active SSH session, running-world/checkpoint isolation, stale selector fallback, and rejection of bundled names, nonexistent files, traversal and symlinks. Headless Chromium verified automatic Review completion/refresh without navigation, frozen time, delete/cancel/confirm, removal from both selectors, preservation of the active exercise, new start and 390/768/1440px layouts without overflow or JS errors. Screenshots are in /workspace/deliverables/exercise-completed.png and delete-scenario-confirmation.png. Container acceptance now includes actual SSH completion, background freeze, confirmed-library deletion/CSRF rejection, completed container restart and fresh attempt.

The locally built image passed all four container acceptance groups, including actual SSH-driven completion and restart persistence. The initial Cloud build lacked the session CA; supplying the existing build_ca secret with the combined CA bundle completed the build with TLS verification enabled. No Dockerfile change was needed.

The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48823383882) passed all four container acceptance groups and published revision 8ecff74.

## Instructor Network map

New tests cover all four owner-requested exact/wildcard patterns, literal ?/[] handling, qualified/case-sensitive names, shared parent context, blank full inventory (including every stored record/member), unassigned pools/nodes/rules, iRule placement, parent expansion, type/status filters, color/shape/admin/inheritance combinations, failure/recovery, read-only invariants, peer isolation and generic future-family inventory. Web checks add authenticated/empty states, escaping and bounded/invalid queries. A final regression covers an enabled unknown member keeping the pool/VIP green while remaining blue and receiving synthetic workload, then becoming ineligible when disabled.

Headless Chromium passed the four searches, all/unassigned inventory, VIP context, live failure/recovery/parent/create/delete changes without navigation, retained open details/focus/unfinished filters, empty results and 390/600/768/1024/1600px layouts with no overflow or JS errors. Desktop/mobile screenshots are in /workspace/deliverables/network-map-desktop.png and network-map-mobile.png. A detached cached snapshot rendered 100 members + 100 nodes in 0.096s (259745 HTML bytes) in this environment. This is a local sample, not a performance guarantee.

The container acceptance script now visits the packaged /network-map page, verifies a real SSH-created unassigned node, verifies a node search retains its VIP/member context, and checks inherited/unavailable map status during a node fault. Existing SSH/web/background/completion/deletion/Compose gates remain required. Source screenshot fidelity and yellow/counter limits are recorded in fixtures/network-map/owner-status-legend-001.json.

All 370 final tests passed on Python 3.10.12 (57.30s) and Python 3.12.14 (47.80s), including the clarified enabled-unknown-member policy.

The final local image passed all four Docker acceptance groups after the clarification, including map assertions over real SSH-created configuration and active node faults. One local attempt hit an ephemeral rootless-Docker port collision during container replacement; a fresh disposable run passed without changing services or application behavior.

The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48834984689) passed all four container acceptance groups and published image revision 6c8c988, including the final enabled-unknown-member clarification.

## Sustained traffic and database contention

Reproduced the owner's error by seeding 20,000 prior workload events and running live traffic: a tick held its writer transaction for 7.820s and concurrent repository opening failed with database-is-locked after 5.018s. After compaction/read-snapshot/WAL changes, the same reproduction measured a 0.082s tick and a successful concurrent open in 0.007s. These are local samples, not latency guarantees.

All 379 tests passed on Python 3.10.12 (69.38s) and 3.12.14 (58.61s). tests/test_storage_contention.py adds nine cases covering WAL reader consistency with concurrent writer commit; opening current metadata during a writer; actual locked interactive, parse-audit and replay paths returning to usable command flow; independent 200-event windows/monotonic IDs; legacy compaction preserving configuration, counters, history, evidence, clock, RNG and old/new checkpoints; scheduler busy retry/slow-tick rebasing; and 100,000 requests concurrent with map reads/trainee edits after a 20,000-event aged restore. The stress case exposed SQLite's long admission sleeps starving a writer; short-interval retries were added only before command execution, then both complete suites passed.

The Docker gate now includes startup recovery from a 20,000-event legacy record at simulation time 36,000s, 1,000 requests/second while real SSH modifies configuration and HTTP polls the map/Review, 200-entry bounds, WAL sharing across instructor/trainee UIDs, pause and restart persistence. SSH test cleanup now terminates its disposable client on assertion/timeout instead of hanging before reporting a failure.

The final image passed all five local container acceptance groups. The new aged-runtime group repaired a legacy 20,000-event record before service startup, retained simulation time 36,000s, served real SSH modifications plus Network map/Review HTTP polls during 1,000 requests/second, enforced 200-entry bounds, and preserved paused counters/configuration after container replacement.

The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/49704851286) passed all five container acceptance groups and published image revision c8ed59a. Latest registry digest: sha256:732f1062e1846ce84c1894032473619b48cddf887a1206387ad5386d1b216393.

## Trainee show Reason fidelity

tests/test_show_reasons.py covers modeled wrong port/protocol/Host/URI/receive string, missing route, healthy/disabled/forced/parent conditions, unknown and pending monitoring, no-pool VIPs, persisted legacy Reason/log diagnoses and read-only invariants. It asserts internal environment/topology evidence survives while trainee output excludes the diagnosis. Existing hierarchy, HTTP diagnostics, log and scenario regressions remain required. The container gate additionally checks the packaged monitor-failure reason and absence of Simulator: over actual SSH. All 389 tests passed on Python 3.10.12 (92.19s) and Python 3.12.14 (91.67s). All five local Docker acceptance groups passed, including the real SSH reason check and aged-runtime concurrency. A final real SSH gate rerun passed after strengthening its reason matcher. The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/50576519801) passed all five container acceptance groups and published image revision a101cc3. An anonymous latest-image pull succeeded with digest sha256:eb8292bc2dc287752d0bb17c2718779fcbd7f6f509585630b94a201719e5a0a8.

## Trainee pause/resume and run-state prompt

Seven tests in tests/test_simulation_controls.py cover GUI/CLI bidirectional state, read-only prompts, frozen health while paused and resampling after trainee resume, both shells and module contexts, Tab/help and invalid arguments, completion refusal/history, global peer state and reopen persistence, legacy defaults/transient storage contention, and a callable idle prompt that reflects GUI changes before submission. The container gate adds actual SSH prompt redraw during unfinished input, retained command text, both-shell controls/completion and instructor HTML state. Existing completion, storage, scheduler and completion-marker regressions remain required. All 396 tests passed on Python 3.10.12 (60.37s) and Python 3.12.14 (49.82s); all six local Docker acceptance groups passed. Actual SSH verified idle prompt updates while preserving an unfinished list command, TMSH and bash partial-word completion for the new controls, GUI state reflection, unchanged completion freeze, aged-runtime concurrency and password-only Compose. The generated completion audit matches 123 routes/402 positions. The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/51391564222) passed all six container acceptance groups and published image revision f1d1a6d. Anonymous latest-image pull verified digest sha256:3b334b3778869caa8251cbe81fd91ef07a695b59a6fdb0b49abc3b037bfeb0af.

## In-place virtual profiles and service-desk shift

Ten tests in tests/test_virtual_profiles.py cover a complete backend HTTPS repair without recreating the VIP, curl behavior before/after serverssl, canonical profile aliases, custom reference deletion protection, dependency rebuilding after add/delete/replace and archive restore, ambiguous/missing/duplicate/unattached references, rollback of combined edits, collection completion and peer isolation. All 406 tests passed on Python 3.10.12 (79.88s) and 3.12.14 (70.42s). The container gate adds real SSH profile assignment, listing and removal using a qualified builtin alias.

The new scenario imported through authenticated instructor Validate/save and Start forms, with time zero, 12 VIPs, 12 pools, 25 configured nodes, 32 modeled listeners and no objectives. Every reference solution passed in a disposable world. Validation checked failure/recovery LTM evidence, correct creation, exact member counts, shared-node/monitor protection during retirement, in-place backend TLS with preserved VIP identity, wrong-but-healthy Orders versus documented production, Host correction, address lifecycle, retained unrelated objects and saved/reopened final state. The two trainee documents were read back and rendered; the customer PDF contains ten separate tickets. All six local container acceptance groups passed, including real SSH profile assignment/removal. A final rebuilt image imported its bundled scenario/guide and executed an in-place edit. Final publication evidence follows below.

The first publication run 52592358820 exposed a pipe-terminal CPR issue in the existing idle-input gate. The harness now answers cursor-position queries so a prompt-toolkit warning cannot consume the pending command. The corrected full container gate subsequently passed.

A subsequent local terminal rerun also exposed a read/open StateError in the asynchronous status callback. The prompt now retains its last status and retries all storage-read failures on redraw, preserving ordinary command diagnostics. The regression covers both StorageBusy and StateError. All 407 tests passed on Python 3.10.12 (82.03s) and 3.12.14 (68.43s), followed by all six corrected local container acceptance groups. The [final publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/52593617023) passed all six container groups and published image revision e1783c1. Anonymous latest-image pull verified digest sha256:a8c251612d5d430abfe64898495307a0df067929c22266cefc104d6b659a4f53.
