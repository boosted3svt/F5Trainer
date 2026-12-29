# F5Trainer architecture proposal

**Architecture baseline · Bounded Phase 4A implemented; fidelity limits tracked in COMMAND_COVERAGE.md**

The uploaded BIG-IP TMSH Training Simulator project specification governs scope. The examples in it are illustrative. The target is an on-rails TMOS 17.x physical-appliance persona. Run the simulator as a native Python application on Linux. Hypervisors and virtualization layers are outside scope. Tag evidence with its point release/build when known. Component names and storage contracts below are simulator design proposals.

## Execution path

1. A local shell owns input buffering, history, completion and the prompt. Session context carries appliance, actor, module path, partition and folder. A simulation banner sits outside the appliance-style transcript. For the MVP, use a dedicated trainee account on the simulation machine. The proposed OpenSSH configuration authenticates the trainee and forces the interactive simulator entry point with a PTY. Disable forwarding, subsystems and remote command execution for this account. Exit or disconnect closes the session. Reconnecting opens the same persisted appliance. Local invocation uses the identical shell.
2. A Lark grammar recognizes structure. It preserves ordered atoms, quoting, source spans, nested groups and incomplete input. An unfinished group requests another line in the interactive shell. The parser must preserve distinctions needed by later binding, including repeated fields and opaque text. It cannot assume every brace group is a property dictionary.
3. A binder resolves the operation and registered multi-token resource path in session context. It interprets arguments against the selected operation schema, including identity, selectors, typed properties, collection edits and display options. Ambiguous matches yield an explicit diagnostic. Short forms, relative resolution and precedence require release evidence. Completion and help use the same versioned registry and visibility filter.
4. A dispatcher invokes the registered operation contract. Object CRUD uses shared read and mutation services. Navigation, configuration save/load, statistics reset and later CM actions can supply dedicated handlers. Registering another object using existing grammar constructs requires zero parser or dispatcher edits.
5. Handlers return typed results such as configuration projections, operational projections, acknowledgments or diagnostics. A renderer receives the result and release profile. It cannot mutate appliance state. Interactive, replay and test entry points use the same pipeline.

## Extension contract

Use explicit registration at startup, from trusted Python packages under simulator/modules. Group descriptors by ltm, net, sys, auth and cm. A release profile selects the available descriptors and fixture set. Validate the registry before opening a session. Reject duplicate routes, unresolved type declarations, invalid operation/property combinations and missing rendering contracts.

| Descriptor section | Responsibility |
| --- | --- |
| Resource identity | Module path, object kind, key codec, scope and optional parent key. An endpoint-shaped member key can differ from a named object's key. |
| Operation schema | Allowed verbs, selectors, value types, nested blocks, ordering constraints, cardinality, edit operations and permitted display switches. |
| Property semantics | Track explicit, inherited, defaulted and unknown values separately. Each supported default and inheritance rule needs release evidence. |
| Relations and rules | Declare typed targets and edge roles, reference resolution, restrictions and applicable implicit creation. Trusted hooks express cross-field checks, computed state or lifecycle rules. |
| Views and evidence | Map operations to projections, formatting profiles and evidence IDs. Associate evidence with properties and effects, including negative cases. |

For example, adding a pool type would register its path, member collection shape and key codec, its supported links, validation and availability rules, and its list/show views. A new type with a similar collection would reuse that machinery. An exceptional action gets a narrow handler through the same registry. A genuinely new language construct warrants grammar review and compatibility tests.

## State, persistence and atomicity

Phase 1C uses the standard-library SQLite driver through a repository interface on CPU-only Linux. The single trainee uses one persistent database containing the simulated appliance. Keep an appliance ID so future HA peers can have independent configurations in the same exercise. Do not create per-login databases or a multi-user session service. Each object key includes appliance, scope, kind, parent where applicable and canonical local identity. Keep the original spelling where needed for display. The resolver owns path normalization and visibility. Never use a simulated object path as a host pathname.

Store schema-versioned configuration records, typed reference edges with forward/reverse indexes, saved configuration revisions and runtime checkpoints. Scope records and reads by appliance. Model configured values, administrative intent, observed monitor health, effective availability with reasons, and counters independently. Keep read projections reconstructible from authoritative data. Persist a world revision, clock, seed/generator position and ordered event cursor for deterministic resume. Keep transient CLI navigation and local command history outside appliance configuration.

A command binds against a consistent revision. A write transaction stages all changes, resolves prospective references, validates the full change set, updates affected edges, marks affected views for recalculation and commits the revision and associated events together. Any error rolls back implicit objects, collection edits, edges and event effects. Use one simulator writer and read each result at a consistent revision. Check schema version on open and migrate transactionally. An incompatible version must surface as a simulator diagnostic.

Keep running configuration, explicitly saved configuration, runtime checkpoints and instructor snapshots distinct. Saving copies a complete valid running revision. Loading stages a validated replacement and rebuilds its reference index atomically. A training reset restores the scenario baseline including clock and pending events. Process resume and simulated appliance restart are separate entry points. Which configuration and counters survive a simulated load or restart requires owner evidence.

### Implemented storage contract

The SQLite database uses a SQLite application ID and schema version. Creation runs in one transaction. Opening a foreign or unsupported version raises a simulator storage error. Running records use an appliance ID and a serialized structural key. Typed parent identities and scope components are data, so delimiters inside names cannot collide. Property records retain their origin alongside the JSON value.

One edit transaction covers all of a command's object and runtime changes and the world revision increment. Saved revisions contain only the selected appliance's configuration rows. A repeated save of the same revision is idempotent. Explicit load restores a selected revision or the most recent save for that appliance, validates each record and commits the replacement atomically. Engine load preserves the exercise runtime. Appliance-specific restart rules belong to later command handlers.

A full-world checkpoint uses the SQLite online backup API. The repository publishes the completed file at a new destination and preserves existing checkpoints. Reopening it resumes the exact generator state, clock, event cursor and ordered pending data. Event scheduling and appliance-specific relationship rules have later roadmap gates.

## Dependencies and synthetic operation

Edges carry meaning. A member can reference a node, and a virtual can reference a pool where configured. Separate containment, deletion constraints and operational influence. Traverse incoming influence edges after a state change and recalculate in deterministic order. Validate cycles per relation type. Unsupported cyclic influence rules fail explicitly during validation. Implicit node creation, deletion restrictions, member thresholds, virtuals without pools and rule precedence each need release-specific examples.

In format 2, each relation declares its source kind, role, target kind, reference extractor, existence requirement and direction of influence. A role may also supply a pure factory for an implicit target. Hooks consume canonical identities and configuration. Module code owns name resolution and release semantics. Reference-only cycles are permitted. The combined graph of active operational influences must be acyclic. Creation factories for the same target kind must agree, and chains of implicit creation must terminate by type.

At the end of a write, the engine indexes references for changed sources, expands eligible implicit objects, checks all affected mandatory targets and orders invalidated objects before committing. Forward and reverse SQLite indexes include appliance identity. A source-to-target relation also invalidates the former target on detach. Independent nodes in the recalculation order use their serialized identities as a stable tie-break. The dependency layer returns the order for consumers to evaluate registered status rules. A fresh consumer can rebuild from committed records.

Opening a format-1 database builds and validates the index in a single transaction. Saved configurations retain their object records, from which load regenerates edges. Migration and load require a complete object set. Explicit delete commands suppress implicit recreation of the deleted target. The database records the host-selected dependency profile and its relation declarations. A checkpoint requires matching declarations on reopen. Hook implementations are trusted module code and behavioral changes require a new profile version.

A per-world clock and seeded event scheduler drive workload, monitor outcomes, resource statistics, synthetic logs and derived availability. Use stable event ordering for equal timestamps. Reading a view at the same simulation time must yield consistent results. Scenario facts can represent failed probes or disabled members independently. Status projection and counters consume the same committed facts. No component sends a probe. Synthetic diagnostic handlers query virtual logs, routes or status through restricted read interfaces.

## Rendering and fidelity

Project configuration for list and operational health, reasons and counters for show. A display policy selects supported fields, default suppression, ordering and multiline or single-line layout before a registered trusted formatter produces text. Use structured diagnostic categories internally and bind appliance error wording, codes and contextual prompt segments only when evidenced. An unsupported form yields a clearly identified simulator diagnostic. Maintain fixture metadata outside terminal output. Avoid scripted command-to-text responses.

### Phase 1E rendering contract

Handlers may return a detached configuration projection, operational projection or diagnostic in Result.view. Existing text results remain accepted for shell controls. Both interactive and replay paths invoke the same renderer. Profiles register formatters by result type. An unavailable profile/type pair yields a simulator diagnostic. Diagnostic results go to stderr and cause replay failure.

Configuration projection accepts an ordered field selection and explicit origin policy. The generic simulator policy includes explicit fields by default, adds inherited fields in non-default mode, and includes all supplied origins in all mode. It preserves an explicit value even when that value equals a default. These policies are internal choices pending object-specific TMOS validation. A provider must supply resolved defaults and provenance. Nested JSON values are serialized at projection time, preserving quoting and detaching mutable state. Operational projections carry separately computed ordered fields.

Trusted Python formatters are sufficient for this foundation. The provisional formatter exposes synthetic identities and values. Release-specific templates can register through the same profile interface in 1F. Rendering receives detached values without repository access.

## Growth boundaries

- Network and system providers expose logical topology, route domains, virtual tables, services and resource counters. Administration contributes partition/folder visibility and role checks before reads, completion and writes.
- HA models peer devices, explicit synchronization of eligible configuration, divergence, and traffic-group ownership as separate state. Failover changes ownership via events. Sync scope and conflict handling need validation.
- Instructor controls load versioned declarative scenarios, inject events, snapshot/reset worlds and grade state plus recorded observations. An observation records what a trainee viewed. Hidden faults and grading data stay outside trainee projections. Optional AI may consume instructor-facing summaries in a later phase.
- Use trusted packaged templates and schemas, safe YAML/JSON parsing and bounded input. Diagnostic names select allowlisted simulator handlers. Host command execution, real network clients, host path traversal, simulated address binding, Tcl execution, REST and real data-plane operations are outside the design. Local storage access is limited to simulator-owned data. SSH terminates at the Linux management service. Simulated addresses remain data.

## Recorded scope and outstanding evidence

The owner selected TMOS 17.x, one trainee, and accurate command syntax and operational wording. Node, pool member, pool and virtual server status must follow the underlying administrative and health state. Cosmetic tab width and column alignment are flexible. Preserve meaningful token boundaries, quoted values and field associations.

Minimal save/load, restart and deterministic scenario reset are approved for MVP acceptance. Direct SSH login is the preferred trainee entry point and is planned for MVP acceptance on the deployment machine. No SSH daemon changes are part of architecture review.

The owner assigned monitor selection and reference-output collection to the LTM section (1F). Phase 1B uses synthetic descriptors and provisional simulator diagnostics. Record the point build for release-specific evidence when it becomes available.


## Implemented LTM integration

LTM descriptors register create/modify/delete/list/show forms through the existing command registry. Configuration, health inputs, administrative state and counters retain distinct representations. Read-only runtime projections combine those inputs and evaluate pool/virtual dependencies. Instructor functions observe/probe/advance mutate the world within a repository edit transaction. Queries never advance time.

The ltm-create-v3 profile adds typed virtual-address references. Creation shares addresses by IPv4 destination and deletion removes an auto-delete address after its last user. The repository upgrades prior core/LTM profiles atomically and rejects stale handles. Legacy v1/v2 records without virtual-address metadata remain readable and retain their prior lifecycle behavior. Newly created virtuals use the indexed lifecycle.

The bounded HTTPS evaluator handles receive-string matching and elapsed failure timeout. Interval scheduling remains a training-engine concern. The workload represents completed pool requests and records deterministic integer counters. Full probe scheduling, monitor inheritance and release-specific status nuances can extend module rules. No parser or dispatcher change is needed for those object rules.

Current execution checkpoint is maintained in [STATE.md](STATE.md). Phase 1G local acceptance passed. Native interactive SSH validation is outstanding.


## Phase 1G startup and reset

The instructor module prepares a fresh seeded exercise, creates independent checkpoint images and restores the full world. Restore reads a separate checkpoint in one source transaction, verifies format/profile and serialized data, replaces all active/saved records in one target transaction, rebuilds dependencies and restores runtime. The target world revision advances monotonically. Invalid input rolls back the target. Reset belongs to an offline instructor operation.

The minimal exercise contains one scheduled health event. Instructor clock advancement applies due events for the selected appliance and consumes obsolete targets safely. Phase 3 now provides event-ordered advancement and instructor scheduling for the supported health-event type.

Local and SSH shell entry use the same registry and database. The --ssh-login guard rejects remote commands and non-TTY sessions. Native deployment uses the supplied OpenSSH Match User fragment. The managed cloud system SSH service is independent of the simulator. The isolated cloud test authenticated but could not allocate a complete SSH login session. The Docker deployment runs OpenSSH inside the application container, with a separate HTTP port for the instructor GUI and a persistent volume for exercise state.


## Phase 2 schema provider

The objects provider declares per-family routes and codecs. One shared CRUD/list implementation handles typed fields, collection operations and inherited properties. It registers trusted projections and normal Operation descriptors. References are indexed through the shared engine and use a versioned LTM profile.

Module context and object scope are separate. A shared resolver maps explicit partition/folder paths to structural keys. Namespace lifetimes are protected by references. Adding a profile family using existing value shapes requires descriptor and relation entries, without grammar or dispatcher edits.

Generic structural Group nodes retain original source text. Stored iRules consume this raw block so formatting is preserved without a Tcl interpreter. Synthetic SSL metadata is instructor-owned and cannot load host files. Statistics baselines are separate per-object runtime facts, preserving source counters and health while rendering reset-relative values.

## Inventory completion and scenario intake

Operations may declare object_kind. Completion queries a provider for live matching names without coupling the parser to individual modules. The same metadata enables optional-name list inventory. Provider queries return all objects on the appliance, qualifying names outside the current scope.

JSON exercise creation runs simulator commands and typed health/event validation in a disposable database. Only a complete validated world is published at a new destination. Existing databases are not overwritten. JSON data never becomes a host shell command. Version 2 now stores declarative objectives, hidden initial faults and review metadata through the training engine.

Argument completion now resides in simulator/cli/completion.py. It traverses existing Arguments schemas, fields block schemas and declared codec choices. Incomplete brace blocks are parsed with synthetic closers solely for completion. No command is executed or state mutated by completion. The dispatcher remains independent of resource-specific syntax.


## Phase 3 training contracts

Version 1 inputs remain compatible. Version 2 adds an instructor-only training envelope in per-appliance runtime facts. A strict, non-executable rubric compares supported configuration/status fields and records actual output exposure. State objectives may list equivalent acceptable solutions. Grade and review read a consistent world revision.

Command tracking wraps normal registry execution in a repository command transaction. Handler transactions use savepoints. Rejected handlers roll back their state before a failure audit is committed. Successful mutations and their audit commit together. An unexpected audit/storage failure rolls back the whole command. Syntax failures are recorded separately because they never enter binding or handlers.

Instructor advancement splits intervals at due event and timeout boundaries. Workload is deterministically apportioned across intervals and uses saved RNG state. Synthetic logs are appended by the same health/workload/timeout paths. Snapshots include the rubric, traces and pending events, so reset reproduces both state and grading evidence.

Diagnostics accept only registered forms and query the repository directly. They have no host shell, file or network adapter. The rubric and hidden event queue have no trainee command route. Logical instructor separation relies on the restricted shell and deployment permissions. Direct SQLite access remains privileged instructor access.

### Administrative inheritance clarification

Configuration projections contain only object-owned administrative intent; parent state never rewrites or decorates member list properties. Runtime projections combine independent member probe observations, parent health and administrative eligibility. Forced-offline status can coexist with a passing monitor. Administrative mutation hooks append synthetic audit and state-change records within the same repository transaction, including dependent member notifications. The allowlisted log views read persisted simulation facts only. Exact appliance reason/syslog wording remains validation-limited. Trainee Reason fields now use the state-based policy in fixtures/ltm/REASON_VALIDATION.md; no instructor diagnoses or Simulator-prefixed explanations populate these fields.

## Phase 4A module composition and topology

`simulator/appliance.py` composes module-owned LTM/network dependency declarations into appliance-network-v2 and registers module commands. The former LTM open/register functions remain compatibility wrappers. Adding network objects required no parser/dispatcher edits. Legacy database profiles upgrade transactionally; compatible legacy checkpoints are read without mutation and indexed under the current profile during reset.

Networking descriptors declare codecs, required explicit fields, configuration views and typed references. Physical interfaces are appliance-global instructor inventory; VLAN/self/route objects are scoped. VLAN membership protects interface lifetime; self IPs protect VLAN lifetime; partition/folder references apply to scoped network objects. Configuration dependencies do not automatically imply a VIP runtime failure.

Version-2 scenarios may opt into a bounded IPv4/default-domain topology. Pure path queries evaluate longest-prefix connected/static routing, directly connected gateway resolution and VLAN/interface/link state. Equal-prefix ambiguity is unknown. No ECMP, recursive gateways, ARP, return path or client flow is simulated. Runtime topology samples are independent from injected application health and administration. Initialization, explicit probes and advancement sample topology; normal list/show never samples or advances time. A failed sampled path prevents monitor availability, and an available path cannot clear a separate application fault. Topology sampling is a training policy, not an emulation of TMOS monitor intervals/timeouts.

Named configuration archives live in simulator-owned database facts, separate from object records and saved revisions. Archive save captures the selected appliance's running object records and property provenance. Load replaces those records with implicit creation disabled, rebuilds dependencies, updates the saved configuration and appends a synthetic event in one command transaction. It preserves instructor/runtime facts, peers and archive inventory. It does not restore monitor observations removed by intervening object deletion; operational recovery may need fresh health inputs/samples. Full-world checkpoint/reset remains the mechanism for exact exercise replay. Archive names cannot become host paths, and their contents never include host files or real secrets.

The primary instructor web GUI is now requested for final handoff. Its design remains a later milestone with forms/buttons/tabs and no REST API. Optional AI remains separate. Resource statistics, user/RBAC expansion and wider system objects remain deferred until backed by training objectives.

Pool-member collection binding now accepts endpoint atoms with optional property blocks through a shared codec. Completion metadata declares the entry identity kind, suffix and action-specific property schemas. The core parser/dispatcher are unchanged. Optional pool mode uses a sourced default with provenance; unspecified monitor configuration stays absent. The profile change retains compatibility with prior network-v1 configuration archive records.

## Complete command-position completion contract

Completion traversal now distinguishes typed object references, enum choices, flat sequences, named entry blocks, field blocks, opaque source and free-form values. The validating codec carries this metadata through helpers in simulator/cli/values.py. Module descriptors supply the reference kinds and entry schemas; the generic completer performs live inventory queries through registry providers. Scalar pool references, profile parents, virtual profile/persistence/rule lists, nested SNAT pool and certificate/key references all use the same mechanism. No reference response is hardcoded to an individual command string.

Partial input is parsed without execution using temporary closing delimiters. Completion supports prefix filtering, quoted reference prefixes, preservation of an already-typed matching suffix after the cursor, scope-qualified names, and partition/folder navigation. Free-input positions expose non-inserting hints rather than fabricated values. Opaque stored iRule source is identified as source input, not executable Tcl syntax completion. Reads and completion never advance time or mutate configuration/runtime.

The offline reference catalog is distinct from the executable operation registry. At the owner's request its 139 F5 SDK resource paths appear as reference-only/not-implemented choices where the selected verb lacks support. Source hierarchy does not establish complete TMOS 17.x verbs/properties. Unsupported leaves display a non-inserting explanation and reject execution normally. Packaged JSON avoids runtime web access. Source scope and failed official-reference retrievals are explicit in LTM_COMMAND_INVENTORY.md.

COMPLETION_COVERAGE.json records all 104 registered command routes and 366 declared keyword/value/schema positions across modules. python -m simulator.cli.completion_audit regenerates it from an isolated empty appliance. Behavioral regressions walk all registered routes/options and finite/nested schemas, plus concrete typed references and live transitions. New descriptors extend this contract through metadata without parser/dispatcher changes.

## Two-peer HA

A version-2 scenario may bind two device names to distinct appliance IDs. Configuration records, edges and saved revisions already use those IDs. Each trainee viewpoint builds the same operation registry with a different appliance binding for commands, rendering, completion, diagnostics and review. The simulator viewpoint command is available only in a paired session.

The CM module compares eligible running records by identity and property value. A canonical digest of the last common configuration identifies independent changes. A sync transaction overlays source records on destination-local configuration, validates dependencies with implicit repair disabled, reconciles obsolete destination observations, updates the common baseline and records events. A rejected operation leaves configuration, ownership and baseline intact. The initiating peer retains its normal success/failure trace.

Group membership, trust, link condition and ownership live in the exercise envelope. Checks and changes to each operation run in one repository transaction. Instructor advancement samples both peers and honors events and monitor deadlines in time order on one shared clock. Only the owner accepts synthetic workload. Sync eligibility, saved revisions and conflict policy are described in [Phase 4B](PHASE4B.md).

## Phase 5A output profile and recovery

LTM node, pool, member, virtual and HTTPS monitor views use the `ltm-tmos17-illustrative` profile. Display templates in `simulator/modules/ltm/tmos17.py` receive projected fields and apply layout and field ordering. Output profiles are independent of the dependency profile and SQLite schema. The command help view derives its syntax from the executing registry, which also supplies Tab completion.

Checkpoint restore sets the new world revision above the current revision, the checkpoint revision and all imported save revisions. The next `save sys config` therefore sorts after the imported saves when recovering into a fresh world. Backup and recovery use the same CLI and SQLite transactions as instructor reset.


## Instructor and trainee deployment

OpenSSH forces an interactive session into the existing simulator. A separate Linux account runs one Gunicorn worker serving authenticated HTML forms. Scenario preparation, runtime controls, peer resolution, grading and checkpoint recovery call the same Python services as the instructor CLI. The console stores authored scenario files and checkpoints in an instructor-only directory. It stages and validates a scenario before publishing or replacing the exercise.

The trainee session holds a shared file lock across peer selection and command execution. Starting an exercise or restoring a full checkpoint requires the exclusive lock and reports a connected trainee immediately. SQLite transactions coordinate ordinary commands and instructor operations during a session. Startup seeds a new volume once and retains SSH identity, exercise contents and instructor credentials on replacement. The recommended mapping restricts HTTP to loopback and uses the host's SSH tunnel or a TLS reverse proxy for remote access. [Deployment](deployment/DOCKER.md)


## Synthetic workload attribution

The instructor resolves a VIP to its default pool on the selected appliance before sampling or clock advancement. Each completed request increments the chosen member and attributed VIP using the same seeded size and packet increments in one transaction. Pool and node views continue to aggregate member counters. Shared pools require explicit VIP attribution in pool-targeted calls. Per-object reset baselines remain independent, and checkpoint recovery includes attribution counters and seeded replay state. Existing historical pool counters carry forward without inventing past VIP attribution.


## Live instructor execution

The container owns one scheduler process guarded by a persistent singleton lock. The scheduler and HTML mutations share an instructor control lock. Each logical tick performs one repository command transaction across the peers. Monotonic wall time drives whole-second ticks with retained fractional timing between ticks and bounded handling of long stalls. Startup and exercise replacement rebase the wall-time anchor. Container downtime creates no catch-up workload.

Version-1 instructor-live facts persist pause state, an anchor generation, per-device generators, fault definitions and cycle origins. Older runtime snapshots gain empty defaults. Independent VIP generators use the shared deterministic workload path and active-owner policy. The clock advances once for the entire world. Invalid stream inputs stop the affected generator with a displayed error while the exercise continues. Removed targets are deactivated on the next tick.

Faults are a derived health overlay over existing observations and topology. Stopped faults remove their contribution, and healthy intervals expose underlying inputs. Node overlays propagate through the existing hierarchy. Administrative mitigation preserves the injected fault. Checkpoints include all live definitions and phase data. HTML polling refreshes read-only panels while retaining unsaved controls. No command parser or dispatcher changes were required.

## Simulated diagnostic shell and operational logs

Session context carries a local shell mode. The registered util bash entry changes that mode. An allowlisted adapter maps virtual log reads and diagnostics to the same registered handlers used by TMSH. One-shot tmsh commands retain the original structural input and current scope. Bash completion delegates nested TMSH input to the schema-driven completer. Session mode does not modify appliance configuration or the dispatcher.

Virtual /var/log/ltm and /var/log/audit read selected-appliance event buckets from the repository. A derived-status cache records status transitions during health/admin/fault mutations and time advancement. The cache uses one immutable status projection per scan and stores no traffic counters. Reads remain observational. Checkpoints include events and their transition baseline so replay and reconnect remain consistent.

The owner approved node faults as host unreachability and member faults as service failure. Diagnostics apply topology, effective health and service-port observations, keeping administrative maintenance separate from backend host/service responsiveness. Configured-node reachability is a documented training assumption. Synthetic structured output preserves evidence limits without asserting point-build syslog or native ping/curl wording.

## Scenario builder and modeled backend services

The Scenario builder tab stages and validates the same version-2 JSON used by the instructor importer. Underlying server facts are independent of trainee configuration and persist in full-world checkpoints. Configuration-only archives retain their existing scope.

The shared HTTP evaluator matches server IP, listening port/protocol, Host and URI, then returns the configured body or 404. Monitor samples apply send/receive criteria and interval/timeout behavior. Direct curl evaluates the server independently of a mistaken monitor receive string. VIP curl resolves an eligible member and the modeled client/server SSL profiles. Legacy scenarios remain compatible without environment facts.

The approved typed-reference extension resolves HTTP/HTTPS monitor alternatives by name. The appliance-network-v3 profile automatically upgrades v1/v2 worlds and retains old archive/checkpoint support. Generic variadic argument binding supports curl options without route-specific parser changes.

LTM syslog rendering is separate from structured event storage. Pinned parser/sample evidence covers member and pool notifications. Exact standalone VIP wording remains unverified and uses SIM-VIP identifiers.


## Practice pack grading support

An objective may explicitly opt into future targets with allow_missing=true. Initial validation remains strict by default. Future object/member existence is evaluated against live configuration, enabling new-deployment and capacity exercises. Pool objectives can assert exact member_names and member_count. Collection order is normalized for member identity lists and profiles. Human descriptions flow through grade results into Review.

VIP destination modification uses the existing destination codec and virtual-address dependency. It creates/reuses the destination address and removes an unreferenced auto-delete address in the same transaction. Shared and manually retained addresses remain available to their owners.

## Attempt completion and saved-scenario lifecycle

The training lifecycle latches a versioned exercise-completion runtime fact when all objectives in every nonempty device rubric pass. Trainee tracking checks after recording the command and its observation evidence. Live initialization, one-second ticks and instructor mutations also check; reads/rendering never mark completion. Ungraded/empty rubrics do not complete automatically. A paired exercise requires both device rubrics before freezing its shared world.

Completion records the first successful simulation time and per-device scenario/objective totals, pauses the live scheduler and increments its anchor generation atomically. Traffic, fault phases and pending events remain configured but stop progressing. Manual graded advancement checks each second and stops at the first passing state. A completed attempt cannot resume or manually advance. Trainee commands remain available for inspection; later edits can change current grades without rewriting the latched result. Start/reset replaces the attempt. Full-world checkpoints preserve completion; restoring a pre-completion checkpoint rearms it. Configuration-only archives retain instructor completion/progress.

Saved-scenario deletion is an authenticated, CSRF-protected HTML POST following a confirmation page. Only regular files in the instructor's custom library are eligible; bundled templates, symlinks and paths outside that library are rejected. Deleting a source JSON file has no effect on the imported running world or existing checkpoints. Console status and Review panels refresh read-only content while preserving unsaved forms.

## Read-only instructor Network map

The /network-map HTML tab projects a consistent selected-device snapshot from configuration records, typed reference edges and the existing operational evaluator. A detached read adapter caches records/runtime during recursive health evaluation; it cannot edit the repository or advance/sample time. VIP → default pool → member → node branches include attached iRules. Shared pools appear in each VIP branch. Unassigned pools/nodes/rules and generic groups for every other stored object kind ensure a blank search includes the entire inventory. Expandable rows expose configuration, status and typed references. New non-core object kinds appear through generic record enumeration without parser/dispatcher changes.

Only * is a wildcard. Matching is anchored and case-sensitive against local or fully qualified names; ? and [] remain literal. Type/status/name predicates select direct matches; ancestor paths and matched-parent descendants preserve relationship context. Unique identities drive counts despite shared-object duplication. HTML polling refreshes every two seconds, retaining expanded rows, focus and unsaved filters, and waits while map text is selected for copying. There is no REST endpoint.

Owner-supplied status screenshots govern colors/shapes (fixtures/network-map/owner-status-legend-001.json). Own administrative overrides take black icons; inherited blocking is gray; independent available/unknown/unavailable states use green circles/blue squares/red diamonds. Rules and other configuration-only objects use a neutral outline. Yellow temporary conditions are documented but not fabricated.

The owner's latest clarification makes enabled unknown members eligible: a pool with any enabled available or unknown member is available, and default-pool VIPs inherit this. Member/node health itself stays unknown. Unknown members can receive synthetic workload and be selected for modeled VIP diagnostics; independent backend facts still determine the response. Disabled, forced-offline and parent-blocked members remain ineligible. Existing known-healthy member counters are unchanged; exact unknown-member counter wording/counts require appliance validation. This is a derived-rule correction, without a storage/dependency schema change.

## Sustained runtime storage and contention recovery

Operational log retention is owner-selected at 200 events per appliance. Per-tick workload bookkeeping has its own 200-entry window, preventing traffic from evicting health/administrative notifications. Sequence IDs remain monotonic after rotation. Full configuration, accumulated counters, administrative audit, trainee history, grading evidence, RNG state, pending events and completion remain independent. Live initialization compacts legacy mixed logs, including after checkpoint restore. Container preflight performs this before accepting SSH/web sessions.

SQLite uses WAL so a consistent read snapshot does not delay a writer's commit. Opening a current database validates metadata in a read transaction; schema/profile migrations still recheck under a writer transaction. Writer admission retries only BEGIN IMMEDIATE at short intervals within a five-second deadline, avoiding SQLite's longer retry sleeps missing gaps between ticks. Commit/rollback atomicity is retained; command bodies are never automatically replayed. Busy/locked storage errors have a distinct StorageBusy category.

The shared engine Snapshot adapter caches detached runtime/configuration inputs for recursive status, grading, log rendering and map projections. Each mutation creates fresh projection inputs; no cache crosses write revisions. The scheduler rebases after a slow tick and retries transient storage contention without exiting. Interactive/replay shells report storage errors through simulator diagnostics and preserve the prompt after a failed admission, including parse-error audit failures. These changes add no command grammar or dependency/storage schema version. SQLite backup/checkpoint remains the supported way to export a consistent standalone database with WAL enabled.

## Trainee status Reason policy

LTM operational projections apply one pure, state-based reason policy after health and administrative inheritance are evaluated. Rendering never copies environment-monitors or network-probes diagnoses or persisted illustrative Reason overrides. Pool/VIP reasons describe aggregate health; member reasons distinguish monitor failure, availability and own administration. Instructor facts stay intact; parsing, dispatch, configuration schema, health eligibility and grading are unchanged. Unverified variants omit Reason while other status fields remain visible. Legacy Simulator-prefixed monitor error prose is omitted from rendered trainee log lines without rewriting stored evidence. Source provenance and validation gaps are in fixtures/ltm/REASON_VALIDATION.md.

## Trainee simulator pause controls

simulator/cli/simulation.py registers descriptor-based simpause/simrun controls for a repository-bound trainee session. Both invoke the existing live.configure pause/resume policy, including the completed-attempt guard, against the shared exercise state. They are explicitly simulator commands in TMSH and simulated bash. They do not change health sampling, clocks, counters, faults or grading semantics, and do not create another scheduler. Their normal command transactions serialize updates with scheduler/GUI writers and record history. They deliberately avoid acquiring the GUI file lock after the database writer lock, which would invert scheduler lock order. Pause/resume is global across selected peers.

A read-only status callback projects RUNNING/PAUSED into callable prompt messages with a one-second redraw interval. GUI changes are visible during an unfinished command. Status-read StateError failures preserve the last read label and retry on redraw, preventing an asynchronous prompt-toolkit exception dialog. Actual commands still report storage failures through their normal diagnostics. Worlds without live settings retain the existing default running flag without initializing state on read; an unbound parser-only shell displays PAUSED. The label reports the configured run flag, not scheduler process liveness. No core parser/dispatcher or state format changes are required.

## In-place virtual profile collections

Virtual create/modify share a typed profile collection descriptor and reference resolver. Builtin aliases and custom scoped names resolve to canonical identities, preventing duplicate aliases. Add/delete/replace-all-with edits update profile-kinds provenance and graph edges in the existing transaction; failed references or a combined invalid destination/profile edit roll back together. Other VIP settings and operational counters/time are retained. Generic sequence completion uses collection_field metadata to suggest attached values for deletion and omit already attached values for addition. No parser/dispatcher or dependency profile/storage format change is needed. This models configuration and the existing synthetic HTTP/TLS profile choice, not real TLS or full profile compatibility.
