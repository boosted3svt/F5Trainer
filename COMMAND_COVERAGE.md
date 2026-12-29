# TMSH command coverage

Phase 2 extends the validated initial forms below. The Phase 2 table supersedes limits for those new subsets. They are partial TMOS compatibility. Unknown forms and properties fail explicitly. The host launches the local CLI with --database PATH. Interactive input omits the host tmsh prefix.

| Family | Implemented subset | Limits |
| --- | --- | --- |
| create ltm node NAME | address IPV4 | Unqualified names and IPv4 only |
| list/show ltm node NAME | Explicit configuration, derived administration/health, observed or synthetic counters | Topic help, defaults and exact negative output need further validation |
| modify ltm node NAME | description, session user-disabled/user-enabled, state user-down/user-up | Address mutation and other properties unsupported |
| create ltm pool NAME | Optional mode round-robin/least-connections-member and monitor http/custom HTTPS; members add with IP:port/node:port atoms or nested address/session/state blocks | Other algorithms and compound monitor expressions unsupported |
| modify ltm pool NAME | monitor, members add/delete/replace-all-with endpoint blocks, members modify nested session/state blocks | Other member properties unsupported; address accepted for add/replace, not modify |
| list/show ltm pool NAME [members] | Configuration, derived health/eligibility/counts, traffic, optional member sections for show | Collection display flags unsupported |
| create ltm monitor https NAME | Explicit defaults-from https, interval, timeout, send, recv | Other monitor types and inherited default expansion unsupported |
| modify ltm monitor https NAME | Any implemented creation field | Other monitor properties unsupported |
| list/show ltm monitor https NAME | Explicit configured fields and their labels | Full default-expanded show requires validation |
| create ltm virtual NAME | IPv4 destination, tcp/http with optional clientssl, pool, SNAT automap | These are supported standard virtual examples. Poolless and other virtual types remain unsupported. |
| modify ltm virtual NAME | pool, destination, flat profiles add/delete/replace-all-with | Per-profile context/property blocks and profiles default/none unsupported |
| list/show ltm virtual NAME | Configuration and availability derived from default pool | Detailed appliance counters/reasons and profile execution unsupported |
| virtual address | Implicit creation by destination IP, shared ownership, auto-delete after last associated virtual deletion, list by IP | Direct create/modify and non-default auto-delete unsupported |
| delete ltm TYPE NAME | node, pool, virtual, virtual-address, monitor https | References are enforced with simulator diagnostics |
| save/load sys config | Save latest configuration revision and explicitly restore it after process restart | Load preserves the exercise timeline and retires runtime observations invalidated by the restored configuration. Appliance reboot policy and message wording need release validation |
| cd, pwd, help, ?, exit, quit | Module navigation, route inventory, session exit | Partition/folder semantics and appliance topic help pending |

## Runtime and fidelity boundaries

Instructor Python functions observe, probe and advance in simulator.modules.ltm.runtime provide synthetic health results, response matching, timeout expiry and completed-request workloads. These controls are outside the trainee TMSH grammar. Clock and random state are persisted and checkpointed. In the bounded model, healthy disabled members retain health but lose new-work eligibility. Forced-offline members have offline effective availability. Pool availability and available/active counts follow effective member eligibility. Empty or entirely ineligible pools are unavailable. Standard virtuals retain enabled administration while inheriting pool availability. Virtual availability follows its configured pool.

These aggregation and timeout policies are simulator approximations requiring TMOS 17.x behavioral validation. Probe timing is controlled explicitly by the instructor. The full scheduler and richer workloads belong to the training phase. No configured addresses are contacted. Unknown health remains unknown. Trainee Reason fields use sourced state-based phrases; unverified variants remain absent. See fixtures/ltm/REASON_VALIDATION.md. No inherited defaults are invented.

The illustrative reference stores formatted counters. New exercises use raw integer counters. Workload simulation rejects abbreviated counter snapshots rather than guessing their original values. Counter rendering currently uses raw integers. reset-stats, display switches, qualified paths, IPv6, other LTM families, broader networking/administration and HA were outside the initial slice.

## Evidence

- LTM-EXAMPLE-001 contains owner illustrative TMOS 17.x node/pool views. Member requests and sessions belong under Traffic, as confirmed by the owner. The point build is unknown.
- LTM-COMMAND-002 and LTM-MONITOR-003 are owner-supplied creation and HTTPS monitor forms. Send strings retain their backslash escapes.
- LTM-ADMIN-004 checks administrative state mappings against F5's maintained pool-member module. The source maps disabled to user-up/user-disabled, forced_offline to user-down/user-disabled, and enabled to user-up/user-enabled. [Pinned source](https://github.com/F5Networks/f5-ansible/blob/e3fa4ed40ba0f5b902913ae36b51440e36965cc6/ansible_collections/f5networks/f5_modules/plugins/modules/bigip_pool_member.py)
- LTM-ADDRESS-005 checks implicit virtual-address creation, address naming, last-user auto-delete and referenced deletion constraints against the F5 virtual-address module. [Pinned source](https://github.com/F5Networks/f5-ansible/blob/e3fa4ed40ba0f5b902913ae36b51440e36965cc6/ansible_collections/f5networks/f5_modules/plugins/modules/bigip_virtual_address.py)

Support claims remain bounded by the form and properties in this matrix. Add evidence and regression checks when expanding a row.

Current execution checkpoint is maintained in [STATE.md](STATE.md). Phase 1G local acceptance has passed. Native interactive SSH validation remains blocked.


## Phase 2 expansion

All rows remain partial TMOS compatibility. Supported properties are deliberately explicit.

| Family | Forms and properties | Limits |
| --- | --- | --- |
| profile tcp/udp | create/modify/list/delete; defaults-from, idle-timeout, description | Built-in default values remain unknown unless sourced |
| profile http | defaults-from, description | Header processing and further properties pending |
| profile client-ssl | defaults-from, description, cert-key-chain add/delete/replace-all-with with cert/key references | Synthetic metadata only; no TLS operation |
| persistence cookie | defaults-from, method insert/rewrite/passive/hash, cookie-name | Configuration only |
| snatpool | members add/delete/replace-all-with IPv4 collection, description | No address binding |
| snat | translation IPv4, origins network/empty-block pairs, description | Translation-object auto-lifecycle and forwarding not modeled |
| data-group internal | type string and records add/delete/replace-all-with data blocks | Other data-group types and external files unsupported |
| rule | create/modify/list/delete with preserved body block | Structural validation only; full Tcl grammar and execution unsupported |
| SSL files | list sys file ssl-cert/ssl-key NAME for instructor-supplied metadata | Output explicitly identifies simulator metadata. Real certificate/key imports unsupported |
| virtual references | Custom profiles, persist add, rules collection, source-address-translation type snat pool NAME | Create-time associations; wider modify options remain unsupported |
| namespace | create/list/delete auth partition and sys folder; cd absolute scope; qualified object names | Relative folder paths, RBAC and full navigation fidelity pending |
| display | New descriptor-backed families accept one-line/all-properties/non-default-properties | all-properties resolves known custom inheritance. non-default conservatively shows stored fields. Unknown built-in defaults are never invented. |
| reset-stats | node/pool/virtual counters reset independently through baselines | Requires raw integer counters. Shared current gauges remain current. Exact appliance reset nuances require validation. |

Custom-parent cycles and deletion of referenced objects are rejected atomically. Explicit fields and inherited provenance are separate. Partition/folder references enforce namespace lifetime. Profile/SNAT/persistence/iRule/SSL dependencies survive save/load and checkpoint reopen. Core and earlier LTM profiles upgrade to ltm-fidelity-v4.

Phase 2 implementation forms use F5-maintained module semantics and known TMSH structural conventions. Exact TMOS 17.x grammar for every combination and negative-message wording remains unverified. Errors retain simulator labels. These sources establish field/reference behavior without establishing a complete appliance-output fixture.

Evidence includes F5Networks/f5-ansible at e3fa4ed40ba0f5b902913ae36b51440e36965cc6, modules bigip_profile_tcp, bigip_profile_udp, bigip_profile_http, bigip_profile_client_ssl, bigip_profile_persistence_cookie, bigip_snat_pool, bigip_snat_translation, bigip_data_group, bigip_irule and bigip_partition. [Pinned F5 source directory](https://github.com/F5Networks/f5-ansible/tree/e3fa4ed40ba0f5b902913ae36b51440e36965cc6/ansible_collections/f5networks/f5_modules/plugins/modules)

## Completion and inventory follow-up

Supported list resources enumerate all objects when the name is omitted. list ltm monitor enumerates the supported configured monitor types. Completion uses Operation.object_kind and a live repository provider. LTM components and matching object names are alphabetized. Empty-name completion displays a menu even with one object. A unique partial name inserts its match, and multiple prefix matches produce choices. Other scopes use qualified names.

The implemented LTM component set includes data-group, monitor, node, persistence, pool, profile, rule, snat, snatpool, virtual and virtual-address. F5's SDK module hierarchy confirms those resource families. Additional F5 families remain outside current coverage and are not advertised as supported. [F5 SDK hierarchy source](https://github.com/F5Networks/f5-common-python/blob/3050df0079c2426af99b9a1b8f93d0b512468ff4/f5/bigip/tm/ltm/__init__.py)

The online TMSH index request returned HTTP 503, so the SDK is hierarchy evidence only. Exact appliance completion layout is unverified. The simulator uses the available components menu label.

Post-object completion now follows supported argument schemas, including nested property blocks and declared enum values. The pool members selector is implemented for both list and show. Executable completion follows supported forms; a separately labeled reference catalog is now also available.

## Phase 3 trainee diagnostics and instructor controls

| Surface | Implemented forms | Limits |
| --- | --- | --- |
| Trainee synthetic logs | show sys log ltm / show sys log audit | Simulator event JSON, not exact F5 syslog text |
| Trainee diagnostics | run util ping ADDRESS, run util curl URL | Synthetic lookup on the current peer and partition/folder. Unknown VIP health reports unknown. No host processes, probes, DNS, TLS or packet simulation |
| Instructor setup | prepare --scenario FILE | JSON versions 1 and 2, new database only |
| Instructor time/workload | advance --seconds N [--requests N --pool NAME] | Explicit time; completed synthetic pool requests |
| Instructor health | fault/recover --pool NAME --member ENDPOINT [--at TIME] | Immediate or absolute-time health events |
| Instructor monitor input | probe --pool NAME --member ENDPOINT [--response TEXT] | Synthetic receive-string/timeout model |
| Instructor status/review | status, grade, review | Separate Linux CLI; hidden rubric and event queue stay outside trainee commands |
| Instructor snapshots | checkpoint/reset --checkpoint PATH | Full-world reproducible state and trace |

Diagnostics are intentionally labeled simulator output. Their exact TMOS syntax/options and output text remain validation-limited. Other tools such as tcpdump, dig, openssl, bigstart and tmctl remain unsupported. No unsupported diagnostic silently executes a host equivalent.

Version 2 grading accepts explicit alternative final states and successful list/show output evidence. It does not infer understanding or require an exact command sequence. Command tracing includes syntax/handler failures and committed configuration differences.

Member collection completion now queries the selected pool for live identities and prefix matches, suggests required block openers and omits already-edited members. Modify/delete object routes also carry object-kind metadata for name completion. Flat member/property lists are rejected with the nested-block form in the diagnostic.

Pool list views always project administrative session/state. The owner clarified the enabled defaults as user-enabled/user-up and disabled/forced-offline values as user-disabled/user-down. Health is reported by show. The listing normalizes absent or legacy monitor-derived fields without modifying stored data. This latest owner clarification supersedes the earlier illustrative mixed list output.

Owner-clarified dependency behavior is now implemented for node → member → pool → default-pool virtual. Node health/admin failures leave member list configuration unchanged. show uses disabled(parent) for inherited session disablement. No eligible members yields unavailable aggregate status; eligibility recovery restores availability. Unknown health counts only for administratively eligible members.

Owner clarification LTM-ADMIN-006 supersedes parent markers in configuration listings: inheritance appears only in runtime show output. Forced-offline reports offline / forced-offline while preserving independent Monitor Status; graceful disable retains healthy monitor availability but removes eligibility. Reason strings and audit/state-change records are labeled synthetic and do not claim byte-for-byte TMOS fidelity. Administrative changes and dependent member notifications share the configuration transaction; health events do not become administrative audit entries.

Owner-supplied reference leads (not captured appliance fixtures): [K000161866](https://my.f5.com/manage/s/article/K000161866), [K54106161](https://my.f5.com/manage/s/article/K54106161), [K13310](https://my.f5.com/manage/s/article/K13310), [K000092651](https://my.f5.com/manage/s/article/K000092651), [K30252226](https://my.f5.com/manage/s/article/K30252226). Exact release-specific reasons, monitor scheduling under overrides and log formats require validation.

## Phase 4A — bounded topology and configuration archives

| Family | Implemented forms/properties | Limits |
| --- | --- | --- |
| net interface | list [NAME], show [NAME], modify NAME enabled/disabled/description | Physical inventory/link observations supplied by instructor JSON; no create/delete or host access. Show is explicitly synthetic JSON. |
| net vlan | create/modify/delete/list [NAME]; explicit tag, description, interfaces add/delete/replace-all-with with tagged/untagged blocks | IPv4/default-domain training slice; explicit tag/membership required on create. No trunks, MTU, automatic tags or broader display options. |
| net self | create/modify/delete/list [NAME]; explicit address IPv4/PREFIX, vlan, description | No floating traffic groups, port lockdown, IPv6 or route domains. |
| net route | create/modify/delete/list [NAME]; explicit network CIDR/default, gw IPv4, description | Network immutable after creation. No recursive gateway, pool/VLAN routes, ECMP or policy routing. |
| show net route | Connected/static table in current scope | Synthetic JSON, no optional name/flags or exact appliance table fidelity. |
| sys ucs | save/load/delete NAME, list [NAME]; simple names normalized to .ucs | Database-owned configuration archives, not real UCS files. No host paths, downloads, encryption, passphrases, licensing or appliance compatibility. Existing names require explicit deletion before replacement. |
| completion | Routes, configured network identities, interface flags, collection/tagging grammar, archive names | Executable schemas plus explicitly labeled reference-only LTM resources; broader coverage is not implied. |

Opt-in `network` is a version-2 scenario field with explicit enabled boolean and interface inventory. Without it, all prior scenarios retain their behavior. Synthetic route/link reachability is sampled at initialization, explicit probe and the start of instructor advancement. Even advance --seconds 0 can sample; read-only trainee commands never do. Missing routes therefore affect monitored pool/VIP health on the next sample. A direct diagnostic path query reflects current configuration immediately. Monitors/application observations and administrative intent remain distinct. A route repair does not clear an independent application fault.

UCS-style load restores running objects/dependencies and updates the saved configuration for the selected appliance. Time, hidden faults, counters, pending events, grading/history and peers are retained; a normal trainee trace and synthetic archive event can be appended. Restored endpoints and changed monitor definitions may need fresh operational observations after config-only restore. Archives themselves are retained and travel with full-world instructor checkpoints. Unsupported/broken-reference archives fail atomically.

NET-SYS-001 source revision, hashes, validation gaps and URLs are recorded in [fixtures/network/evidence-001.json](fixtures/network/evidence-001.json). F5-maintained sources establish properties and some UCS forms; they do not establish exact 17.x output. All new operational views/errors remain explicitly simulator-labeled. Trunks, route domains, ARP, platform metrics/services, user/RBAC expansion and HA were outside Phase 4A.

## Nested pool-member creation correction

LTM-MEMBER-CREATE-007 covers the owner's exact `create ltm pool newpool members add { 1.1.1.1:80 { address 1.1.1.1 } }` form. Creation and member add/replace accept mixed endpoint atoms and optional member property blocks. Named members resolve existing nodes or create a node from explicit address; conflicting addresses and duplicate canonical endpoints fail atomically. Existing session/state-only modify remains bounded and its completion does not advertise address mutation.

Pool creation requires the members collection in this slice, but no longer requires explicit load-balancing-mode or monitor. Omitted mode uses the F5-documented round-robin default with default provenance. Omitted monitor remains absent, without an invented HTTP monitor or health observation. Complete monitorless operational behavior/default output still requires validation. Completion offers collection/block openers, known node prefixes ending in colon (the trainee supplies the port), supported properties and enum values.

The active profile is appliance-network-v2; v1 worlds/checkpoints upgrade through the declared compatibility path. Format-1 configuration archives from appliance-network-v1 remain loadable because their record format is compatible. Other unknown archive profiles remain rejected.

## Whole-surface completion audit

The owner requested completion at every command and word, including unimplemented resources labeled explicitly. The generic traversal now covers all 104 registered command routes (62 LTM routes) and 366 keyword/value/schema positions across modules. Typed live references include virtual default pools, pool monitors, profile parents/collections, persistence, SNAT pools, iRules, SSL certificate/key metadata, VLANs and physical interfaces. Collection actions, nested block openers/properties, enum values, display flags, prefix matches and qualified names share metadata; free text/numbers/addresses/source receive non-inserting input hints. Completion is read-only and offline.

The reported `modify ltm virtual NAME pool [Tab]` enumerates all live pools and qualifies names outside the current scope. Unique partial references complete and execute; deletions/restores are reflected without cached names. Existing blank-name singleton menus remain supported.

[LTM_COMMAND_INVENTORY.md](LTM_COMMAND_INVENTORY.md) lists every resource path recovered from the pinned F5-maintained SDK modules, including the supported verb subset. [COMPLETION_COVERAGE.json](COMPLETION_COVERAGE.json) records executable schema positions. The catalog has 139 resource paths and is **not a verified exhaustive TMOS 17.x command/property reference**. Official CloudDocs requests redirected/returned HTTP 503 and the attempted TechDocs reference returned 404. Unsupported catalog choices are labeled “reference only — not implemented; verb/version requires validation”; no unsupported property grammar or handler is invented.

## Phase 4B · Paired exercises

| Supported form | Scope |
| --- | --- |
| `list cm device [NAME]`, `show cm device [NAME]` | Pair inventory and synthetic role, trust and link status |
| `list cm device-group [NAME]` | One preconfigured manual sync-failover group |
| `list cm traffic-group [NAME]`, `show cm traffic-group [NAME]` | One configured floating group and current owner |
| `show cm sync-status` | Live comparison and direction of pending changes on connected peers |
| `run cm config-sync to-group GROUP [force-full-load-push]` | Atomic local-to-peer replacement of eligible objects |
| `run cm config-sync from-group GROUP` | Pull from the other device in the two-peer pair, subject to destination conflict checks |
| `show sys failover`, `run sys failover standby` | Local role and manual ownership transfer from the active peer |
| `simulator peer NAME` | Simulator-only viewpoint switch, with live device-name completion |

Names accept simple and /Common-qualified forms. [Behavior and limits](PHASE4B.md) · [Source evidence](fixtures/ha/evidence.json)

## Phase 5A output and help

| Form | Reference-backed display coverage |
| --- | --- |
| `show ltm node NAME`, `show ltm pool NAME [members]` | Illustrative TMOS 17.x status field order, ServerSide traffic heading and member traffic placement |
| `show ltm monitor https NAME` | Qualified identity and configured subset in the owner example’s order. Adaptive, TLS, destination and other default-expanded fields require validation. |
| `list ltm TYPE NAME` for core resources | Displays qualified identities outside Common. HTTPS monitor strings preserve literal CRLF escape sequences and supported quoting. |
| `help`, `?` | Registry-generated command usage and compact route list, respectively. Tab offers live values and labeled reference entries. |

The [node/pool fixture](fixtures/ltm/owner-example-001.json) and [HTTPS monitor fixture](fixtures/ltm/owner-https-example-003.json) are illustrative 17.x references with no point build. The official online reference returned HTTP 503 during Phase 5A. Exact appliance output, defaults and error text remain validation gaps.


Phase 6A adds instructor forms and deploys the existing trainee command registry over SSH. The command inventory and its TMOS fidelity limits also apply inside the image.


Synthetic workload now increments VIP counters alongside pool members, with shared pools aggregating member traffic from all attributed VIPs. This changes statistics behind the existing show/reset-stats routes. The instructor CLI adds --virtual, and the GUI selects a VIP. The completed-request model and illustrative counter sizing remain training approximations.


Live instructor scheduling updates existing show counters/health through the shared state engine. Pause/Resume, VIP rate controls and node/member fault lifecycle controls are instructor HTML forms. Existing trainee commands and completion schemas are unchanged. Instructor manual advance requires Pause when live scheduling is configured.

## Simulated bash and log diagnostics

| Entry or command | Supported form |
| --- | --- |
| run util bash | Enter the simulated diagnostic shell |
| cat | /var/log/ltm or /var/log/audit |
| tail | [-n COUNT] followed by either virtual log path |
| ping | [-c COUNT] followed by a configured node name or IP |
| curl | One HTTP(S) URL, with optional service port |
| tmsh | Return to TMSH, or execute one registered TMSH command |
| help / exit | Supported diagnostic usage / return to TMSH |

Logs use selected-device repository state. Node reachability faults and matching service faults affect diagnostics according to the owner-approved contract. Structured log entries include dependent node/member/pool/VIP transitions. Shell expansions, pipelines, redirection, arbitrary paths and other Linux utilities remain unsupported. Ping/curl return synthetic state snapshots. Exact appliance log wording, native utility output and point-build shell presentation require validation. The completion audit now contains 116 registered TMSH routes and 375 schema positions. Bash-specific command/path/target and nested TMSH completion have separate regressions.

Custom HTTP monitors now support the same explicit create/modify/list/show/delete subset as HTTPS monitors, with typed dependency protection and shared name resolution. Curl supports GET/HEAD, -I/-v/-k/-H/-X and corresponding long flags, including valid short clusters and options before/after the URL, in simulated bash and run util curl. The regenerated audit covers 121 registered routes and 400 schema positions. Server-backed scenarios return modeled HTTP headers/bodies; legacy scenarios retain their existing diagnostic summaries.

LTM logs use syslog-style rendering backed by fixtures/logs/evidence-001.json. Standalone VIP lines remain explicitly marked SIM-VIP pending verified point-build wording.


The practice pack adds modify ltm virtual NAME destination IPv4:PORT, including schema-driven completion and atomic virtual-address lifecycle handling. The command audit remains 121 registered routes and now covers 402 schema positions. Scenario grading adds explicit allow_missing targets and member_count/member_names conditions.

The scenario-authoring presentation cleanup changes only instructor HTML/CSS. It adds no trainee commands, completion schemas, grading conditions or scenario-format changes.

Automatic completion and custom-scenario deletion add instructor lifecycle behavior only. Existing trainee syntax and completion schemas are unchanged. Finishing every nonempty rubric freezes exercise progression; trainee commands remain available for inspection.

The instructor Network map is a read-only HTML projection with no new trainee commands or completion schemas. The owner clarified that enabled unknown members keep their pool/default-pool VIP available and may receive synthetic workload; the individual member remains unknown. Disabled, forced-offline and parent-blocked members remain ineligible. Existing known-healthy member counters are unchanged; exact native unknown-member counter semantics require validation. Yellow temporary-condition icons are legend-only because connection-limit behavior is outside current operational coverage.

The sustained-traffic fix changes storage contention handling and log retention only. Simulated operational logs retain 200 events per device; traffic bookkeeping uses a separate bounded window while accumulated counters, full audit, trainee history and grading evidence persist. Busy storage produces a simulator diagnostic and leaves the interactive shell usable. Command schemas and their completion inventory are unchanged.

The trainee Reason follow-up covers show ltm node, show ltm pool (with/without members) and show ltm virtual through shared operational projections. Failed monitors report a monitor-down symptom; unavailable pools/VIPs report child-member health. Detailed modeled Host/URI/protocol/port/receive-string/topology diagnoses remain internal. No grammar/completion changes. Native node health-failure, parent-only member and no-pool VIP wording remains unverified and absent; see fixtures/ltm/REASON_VALIDATION.md.

## Simulator-only trainee controls

| Command | Supported behavior | Limits |
| --- | --- | --- |
| simpause | Pause the shared exercise from TMSH (any module) or simulated bash | F5Trainer command, not native F5 syntax; requires a bound exercise |
| simrun | Resume the same run state used by the instructor GUI | Existing scheduler required for wall-time progression; completed attempts cannot resume |

Both commands are argument-free, recorded in trainee Review and available through Tab/help. TMSH and simulated bash prompts display RUNNING/PAUSED and redraw once per second to reflect GUI changes while preserving unfinished input. Status reads never initialize runtime or sample probes. Pause still freezes health checks/time/traffic/events/fault cycles per the owner clarification. The executable audit now contains 123 routes and 402 schema positions.

## In-place VIP profile collections and service-desk pack

modify ltm virtual NAME profiles add/delete/replace-all-with { PROFILE ... } supports flat builtin and custom profile names, scoped identities, atomic reference/dependency updates, and Tab completion (including attached-only deletion choices). Other fields, counters and time are preserved. create and modify share validation. Per-profile context/property blocks, profiles default/none, empty final collections and full transport-profile compatibility remain outside this slice. The syntax is sourced from the official latest virtual reference; evidence/build limits are in fixtures/ltm/virtual-profile-evidence-001.json.

The regenerated audit has 123 command routes and 406 positions. scenarios/service-desk-shift.json is a version-2 ungraded training scenario: ten tickets cover log review/mitigation, creation, member cleanup, shared-dependency retirement, replacement, backend HTTPS, wrong healthy backends, Host-sensitive monitoring, VIP destination and capacity. The standalone customer tickets and register contain expected records rather than answers; scenarios/SERVICE_DESK_GUIDE.md is instructor-only.
