# Resume checkpoint

## Current position

**Phase 6A is complete.** GitHub Actions published the Linux amd64 instructor GUI and trainee SSH image to `ghcr.io/boosted3svt/f5trainer:latest`. A clean pull succeeded without registry credentials. Use the [Docker deployment guide](deployment/DOCKER.md) for password login with Compose, public-key setup, configurable ports, instructor sign-in and persistent storage.

The required roadmap ends here. Phase 6B is optional AI work and requires separate owner approval and model selection. Existing point-build output validation and the bounded command inventory remain documented in COMMAND_COVERAGE.md.

## Workspace and recovery

Use /workspace/F5Trainer. Read AGENTS.md, PHASE4A.md and the architecture/roadmap/coverage/testing documents. Preserve working-tree changes; inspect git status and git log -1 first. Completed checkpoints are pushed to main with the owner's established authorization. No force push/reset is needed.

Python 3.10.12 is the owner's runtime. /tmp/f5-py310 is the exact-version test environment; /tmp/f5-phase1b-env uses Python 3.12.14. These paths may be temporary. Run python -m pytest -q. This session built the wheel with uv build because the 3.10 environment lacks pip and the 3.12 environment lacks a non-isolated setuptools backend. The isolated build and installed-wheel checks succeeded.

## Entry points and walkthroughs

- python -m simulator --database PATH starts the trainee shell.
- python -m simulator.training --database NEW_PATH prepare --scenario FILE imports JSON versions 1/2.
- Instructor controls: status, advance, fault, recover, probe, grade, review, checkpoint, reset.
- Trainee diagnostics: show sys log ltm/audit, show net interface, show net route, run util ping/curl.
- Trainee configuration archives: save/load/list/delete sys ucs NAME (list may omit NAME).
- scenarios/basic-web.json remains a compatible v1 example.
- scenarios/failed-web-member.json remains the v2 administrative mitigation exercise.
- scenarios/missing-backend-route.json is the new opt-in topology exercise.
- README.md and scenarios/README.md contain executable route-repair and backup/restore walkthroughs.

## Architecture map

- simulator/appliance.py composes module command providers and dependency profile appliance-network-v2. The old LTM open_repository/register functions are compatibility wrappers.
- simulator/cli owns structural grammar, binding, registry, completion and shell. 4A required no parser/dispatcher changes.
- simulator/engine owns SQLite format 2, records, typed dependencies, saved revisions, atomic configuration replacement and full-world checkpoints.
- simulator/modules/ltm owns configuration and derived runtime.
- simulator/modules/net owns schema-driven interface/VLAN/self/route commands, references, pure reachability and explicit topology sampling.
- simulator/modules/sys/archives.py owns database-local configuration archives, never host UCS files.
- simulator/training owns staging/JSON validation, instructor operations, command traces, declarative grading and review.
- simulator/diagnostics owns allowlisted synthetic lookups; never host processes or real probes.

Legacy profiles upgrade transactionally. Prior declared LTM/network-profile checkpoints can be restored read-only into the current profile; target references are rebuilt and validated. Configuration archives have an explicit format/profile and will require a migration rule if a future module profile changes.

## Accepted semantics and limits

TMOS 17.x native appliance persona, single trainee, no REST or real traffic. Physical interface inventory and link state are instructor JSON inputs. Topology evaluation is opt-in per version-2 scenario; existing scenarios retain prior behavior. Only IPv4/default-domain, directly connected paths and static routes with connected gateways are modeled. Equal-prefix ambiguity is unknown. Trunks, route domains, ARP, ECMP, recursive routes, return paths and client packet processing are not modeled.

Topology is sampled at scenario initialization, explicit probes and the start of instructor advancement, including advance --seconds 0. Reads never sample or advance time. Route changes affect pool/VIP monitor-derived availability on the next sample, not by direct configuration reference. Independent application failures remain failures after a route repair. The sampling policy is a training approximation, not appliance monitor scheduling fidelity.

list ltm pool always shows member-owned administrative values, with user-enabled/user-up defaults. Parent state never decorates list properties. show derives inherited parent failure/forced-offline status and preserves monitor results separately from administration. Empty/all-ineligible pools yield unavailable default-pool VIPs while VIP State remains enabled. Trainee Reason fields use sourced state-based phrases and exclude instructor diagnoses; unverified node/parent/no-pool variants remain absent. Separately labeled synthetic log notifications retain their existing provenance. Exact release wording requires validation.

Configuration archives restore the selected appliance's actual running objects, provenance and dependency graph and update its saved configuration. Instructor clock, faults, counters, pending events, rubric/history, archive catalog and peers remain current. Restore appends an event and normal trainee history. Changed monitor definitions and restored endpoints may need fresh health inputs; configuration archives do not rewind runtime. Full-world checkpoint/reset is the exact-replay mechanism. Invalid archive restore rolls back atomically. Names cannot become host paths.

Reference URLs/hashes and fidelity gaps are in fixtures/network/evidence-001.json. CloudDocs v17 requests returned a landing page and latest requests returned HTTP 503; these were not treated as appliance command/output evidence. Full defaults, errors, output wording and UCS side effects remain validation-limited.

## Deployment and next actions

Phase 5A verified the installed Linux wheel on Python 3.10.12, including recovery of an HA checkpoint into a fresh database and save/load after recovery. All 265 tests passed on Python 3.10.12 and 3.12.14. The registered command audit still covers 115 routes and 375 positions. The `ltm-tmos17-illustrative` profile uses the owner’s node, pool, member and HTTPS examples for display layout.

The SSH ForceCommand launches isolated Python from the administrator-managed installation. It passed local PTY launch using the installed wheel. OpenSSH accepted the fragment and authenticated the temporary test key. Noninteractive command, subsystem and forwarding tests passed. The cloud daemon lacked permission to complete interactive PTY login. The native checklist is an alternate deployment path. Phase 6A passed the final auto-launch and reconnect checks with the image’s bundled OpenSSH service. [SSH deployment](deployment/SSH.md) · [Recovery](deployment/RECOVERY.md)

1. Review the Phase 5B evidence in TESTING.md. All 269 tests passed on Python 3.10.12 and 3.12.14.
2. Use deployment/DOCKER.md for the verified Phase 6A deployment. GTM/DNS simulation is outside project scope.
3. Preserve Python 3.10, legacy scenarios, atomic peer isolation and the final instructor GUI requirement.

## Latest owner validation correction

Nested member creation now accepts the owner's exact IP:port { address IP } command. Add/replace support nested address/session/state blocks and mixed endpoint forms. Missing load-balancing mode defaults to sourced round-robin with default provenance; missing monitor remains unspecified. Action-specific completion suggests braces/member properties and preserves session/state-only modify suggestions. Invalid/conflicting additions roll back implicit nodes and the pool. Existing v1 configuration archives remain restore-compatible after the profile upgrade to v2. This preceded the Phase 4B handoff.

## Whole-surface completion correction

The owner re-stressed completion at every route/word/nest/module and approved labeled reference-only entries for unimplemented commands. Implemented typed reference/sequence/entry metadata and generic recursive traversal, including live virtual pool names, monitors, parents/profiles, persistence, SNAT, rules, cert/key and network references. Free inputs have non-inserting hints. Completion tests now walk all 104 registered routes, option keywords and finite/nested schemas; the generated audit contains 366 positions. All 243 tests pass on Python 3.10.12 and 3.12.14.

A real Python 3.10.12 PTY displayed all three pools at the reported reference position, completed a unique partial reference and executed the change. A built wheel outside the checkout verified live pool reference completion and its packaged offline catalog. New test descriptors get typed nested/reference completion without parser/dispatcher edits.

The reference inventory includes all 139 resource paths extracted from 22 pinned F5-maintained SDK modules. It is not verified as ALL TMOS 17.x commands/properties: CloudDocs redirect/503 and TechDocs 404 prevented the official full-reference comparison. LTM_COMMAND_INVENTORY.md records scope and gaps. Unsupported entries show explicit labels and never execute; unknown property grammars are not invented. Regenerate COMPLETION_COVERAGE.json via python -m simulator.cli.completion_audit after descriptor changes. This was the last checkpoint before Phase 4B.

## Phase 6A deployment checkpoint

The owner authorized the instructor GUI, two-port Docker deployment and GHCR publication through GitHub Actions. Implementation and local acceptance are complete. All 272 tests passed on Python 3.10.12 and 3.12.14. Real SSH login and instructor HTTP passed on Docker, including the paired-to-single restore guard, host-key verification and volume reuse. See deployment/DOCKER.md for the server walkthrough. The [publication workflow](https://github.com/boosted3svt/F5Trainer/actions/runs/48474278282) published image revision `9c32628`. The initial key-only release digest was `sha256:d5bb76b8fc2fc0d0ba4e4d3898cec5d891d0f596f39ca2d3aa3d3bef17267b17`. Phase 6B is optional and requires a separate handoff.

## Instructor scenario restart follow-up

The owner observed a retained 60-second clock after a start was blocked by a connected trainee, followed by disconnect and refresh. A blocked start performs no replacement. The GUI now preserves the selected scenario on the retry form and explicitly requires another Start scenario click. Successful start/reset returns to Exercise, with a fresh-start confirmation. Regression tests verify a 60-second prior exercise resets to zero, a failure at 15 seconds remains pending until then, starting the same scenario rearms health/events, and blocked starts preserve the old world and selected scenario.

Authorized traffic follow-up implemented and locally verified: synthetic VIP counters must reflect attributed workload, and shared pools aggregate workload across VIPs. Pool-targeted requests need explicit VIP attribution when the pool has multiple VIPs. The GUI now targets a VIP. CLI --pool compatibility infers a unique VIP and rejects ambiguous attribution. All 281 tests pass on Python 3.10.12/3.12.14, and the Docker SSH/web/Compose acceptance checks pass. Published image revision 0f6f106 passed the GitHub Actions smoke test and an anonymous pull. Registry digest is sha256:942269cc694b531374eb23369f7c927fb05c06f76936da2dab6d3a43ac14cb09. The traffic follow-up is complete.


## Instructor dashboard design follow-up

The owner requested guided contextual controls, continuous VIP traffic rates, persistent/cycling failures and Start/Stop/Delete issue controls, replacing routine manual clock advances. deployment/dashboard-preview.html is an interactive standalone design preview with sample objects. deployment/LIVE_DASHBOARD.md proposes a container-owned scheduler driving the deterministic state engine, persistent generator/fault definitions, safe pause/replacement and health overlays. The owner approved continuous progression while disconnected and persistent underlying faults after trainee mitigation. The owner approved implementation. The production dashboard and scheduler are implemented, verified and published.

The requested production login is admin/admin. Instructor startup no longer generates or reads a password file. The current GUI adds browser-native VIP validation when synthetic requests are positive. Published revision d6e6aee passed GitHub Actions SSH/web/Compose acceptance. The current image uses admin/admin and includes browser VIP validation. The standalone preview is retained as design history. Production now includes the live dashboard implementation.


## Live dashboard release checkpoint

Implemented continuous one-second scheduling, persistent VIP generators, node/member fault overlays, cycling, Stop/Start/Delete, Pause/Resume and contextual GUI controls. Preserve the accepted disconnection and mitigation policies. Local runtime tests and browser checks cover deterministic replay, HA ownership, fault precedence, target errors, form retention and mobile layout. All 290 tests passed on Python 3.10.12 and 3.12.14. Browser and container checks passed. Published image revision 2e1f743 passed Actions and an anonymous pull. Registry digest is sha256:15478b8537efc7abed3aca5ba9bcf17aa15513a4db8565912d65af74bdf8568b. The live dashboard follow-up is complete. Optional AI still requires a separate handoff.

## Simulated bash and trainee diagnostics follow-up

Owner requested familiar trainee log access and fault-aware ping/curl. Existing show sys log ltm/audit remain available. Added run util bash with virtual cat/tail, bounded snapshot ping, curl, help, exit and one-shot tmsh commands. Bash completions cover commands, paths, configured targets and nested TMSH syntax. The owner approved node faults as host unreachability and pool-member faults as service failure. LTM logs now include derived node/member/pool/VIP status transitions and recovery, stored per appliance with checkpoints. The full completion audit contains 116 routes and 375 schema positions. All 308 tests passed on Python 3.10.12/3.12.14. Real SSH, fault/recovery diagnostics, log reads, completion, background operation and password-only Compose checks passed. Published image revision 0f71057 passed GitHub Actions and an anonymous pull. Registry digest is sha256:5bd74d0fc544d9ace69c5c852134619c0819be8dc949c2f8d05b4118b8731016. This follow-up is complete; optional AI still requires a separate handoff.

## Scenario builder release checkpoint

Implemented the Scenario builder tab, independent server IP/listener/protocol/Host/URI/body facts, modeled HTTP curl responses, flexible supported curl flag ordering, HTTP monitors and typed-reference alternatives. Profile appliance-network-v3 upgrades old databases and accepts legacy configuration archives/checkpoints. The bundled wrong-member-port exercise demonstrates a repairable configuration mismatch.

The full suites passed 317 tests on Python 3.10.12/3.12.14 before the final added explicit-fault regression. All nine environment tests passed afterward, including populated legacy upgrade/archive restoration. Browser wizard save/start and mobile checks passed. Published revision ba529f3 passed the GitHub Actions image build and all SSH/web/background/Compose acceptance groups. The working tree is committed on main. LTM syslog templates are sourced in fixtures/logs/evidence-001.json; VIP lines retain SIM-VIP while exact wording awaits validation.


## Six-scenario practice pack checkpoint

Created scenarios/practice-01 through practice-06 JSON files plus scenarios/PRACTICE_GUIDE.md. Each uses defined backend servers and named objectives. All 50 objectives passed after the reference solutions. New-deployment starts with no configured objects. Replacement preserves the exact final three-member set; capacity expands two to four; VIP correction edits the destination in place.

Required support adds objective allow_missing=true (strict validation remains default), member_count/member_names checks, description labels in Review, and atomic VIP destination/virtual-address edits. Completion audit is 121 routes/402 positions. All 326 tests passed on Python 3.10.12 and 3.12.14. Local SSH/web/background/password-only Compose checks passed. Published image revision 6637fb7 passed the same acceptance groups in [GitHub Actions](https://github.com/boosted3svt/F5Trainer/actions/runs/48817912381). The downloadable ZIP contains six JSON files and the instructor guide. This follow-up is complete; optional Phase 6B remains outside the authorized scope.

## Scenario authoring presentation cleanup

Owner authorized web-only presentation changes. Replaced the crowded template-link list with a dropdown and explicit Load template button using the existing GET selection. Authoring now has three labeled sections for template choice, editing and validation/save, a full-width JSON editor, contextual help and responsive controls. Starting an exercise remains a separate card. Scenario files, grading, command support and runtime behavior are unchanged.

All nine existing instructor-web tests passed on Python 3.10.12. Headless Chromium verified every catalog template loads identical JSON, author/save preserves the running database, no JavaScript errors, and no horizontal overflow at 390/600/768/1024/1440px. Screenshots are in /workspace/deliverables/scenario-authoring*.png. Published image revision 4398a4b passed the SSH/web/background/password-only Compose acceptance groups in GitHub Actions run 48819361596. This web-only follow-up is complete. Optional Phase 6B remains outside scope.

## Automatic completion and saved-scenario deletion

Owner authorized automatic all-objective completion with a frozen clock, plus deletion of saved scenarios. Implemented persistent first-pass completion, automatic scheduler pause, visible all-tab status and live Review refresh. Empty rubrics remain ungraded; both peer rubrics are required for paired exercises. Commands and monitor/event updates can complete an attempt. Clock, traffic and fault cycling freeze; Resume/manual advance reject a completed attempt. Starting again or restoring an earlier checkpoint rearms it. Later trainee inspection/edits do not erase the recorded finish time.

Scenarios now has Manage saved scenarios, per-entry Delete links and a separate Confirm deletion/Cancel page. Only saved/imported custom JSON is removed; bundled templates stay available. Active exercises and checkpoints survive deletion, including with a trainee connected. No scenario files, schema/profile migrations or trainee command/completion definitions changed.

All 336 regressions passed on Python 3.10.12 and 3.12.14; final changed-path coverage passed 19 tests on 3.10. Browser checks passed automatic completion while staying on Review, objective/history refresh, frozen time, delete/cancel/confirm, selector cleanup, fresh start, mobile layout and absence of JS errors. All four local container acceptance groups passed, including actual SSH completion, frozen background operation, completed restart, library deletion and password-only Compose. Published image revision 8ecff74 passed all four acceptance groups in GitHub Actions run 48823383882 and is available as ghcr.io/boosted3svt/f5trainer:latest. This follow-up is complete. Optional Phase 6B remains outside scope.

## Instructor Network map follow-up

Owner authorized a live read-only Network map, all configuration on blank search (including unassigned nodes/pools), VIP/pool/member hierarchy, all rules/other objects, exact and prefix/suffix/both * matching, and source-screenshot status colors/shapes. Implemented /network-map with selected-device isolation, shared-pool paths, node children, attached/unassigned rules, generic inventory groups, configuration/status/reference expansion, type/status filters, legend and two-second HTML polling that retains open details/focus/unfinished filters. A detached read snapshot avoids repeated database/JSON reads during recursive operational projections. A 100-member + 100-node check rendered in 0.096s.

The owner clarified that an enabled unknown pool member makes the pool healthy/available. Shared pool/VIP availability, synthetic workload and modeled VIP member eligibility now follow that rule while the member stays unknown/blue. Administration/parent blocking still prevents eligibility. Empty pools remain unavailable. Known-health member-count metrics are unchanged pending native counter validation. Evidence/limits are in fixtures/network-map/owner-status-legend-001.json. No command grammar or completion-schema changes.

All 370 final regressions passed on Python 3.10.12 and 3.12.14 after applying the clarification and updating superseded unknown-pool expectations. Browser checks passed the four requested searches, complete/unassigned inventory, context, live failure/recovery/admin/create/delete updates, expanded-detail/unsaved-filter retention, empty results and 390–1600px layouts. All four local Docker acceptance groups passed, including packaged map access, SSH-created unassigned inventory and inherited node-fault status. GitHub Actions run 48834984689 passed all four container acceptance groups and published image revision 6c8c988 as ghcr.io/boosted3svt/f5trainer:latest. The Network map follow-up is complete. Optional Phase 6B remains outside scope.

## Sustained-traffic database lock follow-up

Owner reported web/SSH database-is-locked after leaving live traffic running. Reproduced against 20,000 historical workload events: tick 7.820s, concurrent repository/web open failed after 5.018s. Root causes include unbounded mixed log growth, repeated full-runtime decoding in recursive projections, write reservations on normal repository opening, rollback-journal reader/writer interference, and SQLite admission backoff missing short writer gaps. CLI storage errors also escaped its command boundary.

Owner clarified only about 200 simulated F5 operational log entries are needed. Implemented independent 200-event operational/workload windows, monotonic IDs and automatic legacy compaction before Docker services start; full audit, trainee history, grading, counters/configuration and completion are retained. Shared detached read snapshots optimize projections. WAL and read-only ready checks allow reads during a tick. Bounded short-interval BEGIN admission retries do not replay executed commands. Busy errors preserve the CLI prompt; scheduler retries contention and rebases slow ticks.

All 379 tests passed on Python 3.10.12 and 3.12.14. Nine new checks cover WAL snapshot/commit isolation, read-only repository opening under a writer, interactive/replay/audit failures, log rotation and evidence preservation, checkpoint compatibility, scheduler retry/overrun handling, and concurrent map/CLI access during 100,000 synthetic requests after an aged restore. The reproduced tick fell to 0.082s and concurrent repository opening succeeded in 0.007s after startup compaction. All five local Docker acceptance groups passed, including automatic repair of a 20,000-event legacy exercise, 1,000 requests/second with concurrent real SSH/web access, cross-user WAL permissions and restart persistence. GitHub Actions run 49704851286 passed all five acceptance groups and published image revision c8ed59a as ghcr.io/boosted3svt/f5trainer:latest (digest sha256:732f1062e1846ce84c1894032473619b48cddf887a1206387ad5386d1b216393). This storage follow-up is complete. Optional Phase 6B remains outside scope.

## Trainee Reason follow-up — published

Owner requested researched appliance-level Reason output without omniscient training answers. Implemented centralized state-based reasons for node/member/pool/VIP projections; raw environment/topology facts stay internal. Old recorded Reason overrides cannot leak into show; legacy Simulator-prefixed log last errors are omitted on rendering. Evidence and exact-point-build gaps are in fixtures/ltm/REASON_VALIDATION.md. All 389 tests passed on Python 3.10.12 (92.19s) and Python 3.12.14 (91.67s), and all five local Docker acceptance groups passed. The final SSH-only gate rerun also passed with the strengthened output matcher. Published image revision a101cc3 passed all five container acceptance groups in [GitHub Actions](https://github.com/boosted3svt/F5Trainer/actions/runs/50576519801). Anonymous latest-image pull succeeded with digest sha256:eb8292bc2dc287752d0bb17c2718779fcbd7f6f509585630b94a201719e5a0a8. This follow-up is complete; optional Phase 6B remains outside scope. Existing stored worlds adopt the new projection without scenario recreation.

## Trainee pause controls — published

The owner authorized RUNNING/PAUSED in the CLI plus non-F5 simpause/simrun commands. They explicitly confirmed Pause must continue freezing health checks; simrun lets the trainee resume through the existing scheduler without an instructor. Implemented descriptor-based controls in simulator/cli/simulation.py, binding in TraineeSession, both-shell help/completion and one-second callable prompt refresh. Global GUI state, peer behavior, command history and completed-attempt guard are shared. No parser/dispatcher, storage format or pause/sampling policy changed. Seven new tests pass; focused old regressions passed 57 cases. All 396 tests passed on Python 3.10.12 (60.37s) and Python 3.12.14 (49.82s). All six local Docker acceptance groups passed, including actual SSH idle redraw/input retention and both-shell controls. Completion audit matches 123 routes/402 positions. Image revision f1d1a6d passed all six container groups in [GitHub Actions](https://github.com/boosted3svt/F5Trainer/actions/runs/51391564222) and is published as latest. An anonymous pull verified digest sha256:3b334b3778869caa8251cbe81fd91ef07a695b59a6fdb0b49abc3b037bfeb0af. This maintenance follow-up is complete. Do not begin optional Phase 6B.

## Service-desk training pack and VIP profiles — publication pending

Owner requested a mixed troubleshooting/create/decommission session with informal nontechnical customer tickets, and confirmed scoring is not required. They authorized adding in-place profile editing first. Implemented flat virtual profiles add/delete/replace-all-with, canonical builtin/custom identities, atomic graph metadata updates and generic sequence collection completion. No parser/dispatcher or storage/profile migration. Official syntax evidence is fixtures/ltm/virtual-profile-evidence-001.json. All 406 regressions passed on Python 3.10.12/3.12.14.

scenarios/service-desk-shift.json and instructor-only scenarios/SERVICE_DESK_GUIDE.md contain the reusable pack. Deliverables are /workspace/deliverables/service-desk-shift: import JSON, trainee/Customer-Tickets.pdf, trainee/Environment-Register.xlsx, instructor/Instructor-Guide.md and README.txt. Ten reference solutions and authenticated GUI import/start passed; final shared/reference services remained intact. Pack includes a cycling Dispatch member, new Learning deployment, retired Payroll member, Campaign retirement with shared Audit/Inventory dependencies, Returns swap, Accounts HTTPS migration, wrong healthy Orders, Helpdesk Host error, Warehouse destination correction and Inventory expansion. All remain ungraded. All six local container groups and the final installed-image scenario/profile check passed. Complete and trainee-only ZIPs are /workspace/deliverables/service-desk-shift-complete.zip and service-desk-shift-trainee.zip. Canonical customer documents are also in training_materials/service_desk. Source eff0686 is pushed. Initial publication run 52592358820 failed the pre-existing idle SSH prompt gate because the pipe harness did not answer cursor-position requests (CPR); app/profile tests and pack workflows passed. The harness now answers CPR. A rerun also exposed an asynchronous prompt read/open StateError; the status callback now retains its last label for all storage read failures and retries on redraw, while command errors remain visible. Added a regression; all 407 tests passed on Python 3.10.12 (82.03s) and 3.12.14 (68.43s), and all six corrected local container groups passed. Commit/push the harness fix and verify a successful GHCR publication before marking complete. Do not begin Phase 6B.
