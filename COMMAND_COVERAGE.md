# TMSH command coverage

Phase 1G has validated the bounded forms below. They are partial TMOS compatibility. Unknown forms and properties fail explicitly. The host launches the local CLI with --database PATH. Interactive input omits the host tmsh prefix.

| Family | Implemented subset | Limits |
| --- | --- | --- |
| create ltm node NAME | address IPV4 | Unqualified names and IPv4 only |
| list/show ltm node NAME | Explicit configuration, derived administration/health, observed or synthetic counters | Topic help, defaults and exact negative output need further validation |
| modify ltm node NAME | description, session user-disabled/user-enabled, state user-down/user-up | Address mutation and other properties unsupported |
| create ltm pool NAME | Explicit mode round-robin/least-connections-member, monitor http/custom HTTPS, members add with IP:port or node:port | Other algorithms and compound monitor expressions unsupported |
| modify ltm pool NAME | monitor, members add/delete/replace-all-with endpoint blocks, members modify nested session/state blocks | Other member properties unsupported |
| list/show ltm pool NAME [members] | Configuration, derived health/eligibility/counts, traffic, optional member sections for show | Collection display flags unsupported |
| create ltm monitor https NAME | Explicit defaults-from https, interval, timeout, send, recv | Other monitor types and inherited default expansion unsupported |
| modify ltm monitor https NAME | Any implemented creation field | Other monitor properties unsupported |
| list/show ltm monitor https NAME | Explicit configured fields and their labels | Full default-expanded show requires validation |
| create ltm virtual NAME | IPv4 destination, tcp/http with optional clientssl, pool, SNAT automap | These are supported standard virtual examples. Poolless and other virtual types remain unsupported. |
| modify ltm virtual NAME | pool | Destination/profile edits unsupported |
| list/show ltm virtual NAME | Configuration and availability derived from default pool | Detailed appliance counters/reasons and profile execution unsupported |
| virtual address | Implicit creation by destination IP, shared ownership, auto-delete after last associated virtual deletion, list by IP | Direct create/modify and non-default auto-delete unsupported |
| delete ltm TYPE NAME | node, pool, virtual, virtual-address, monitor https | References are enforced with simulator diagnostics |
| save/load sys config | Save latest configuration revision and explicitly restore it after process restart | Load preserves runtime. Appliance reboot policy and message wording need release validation |
| cd, pwd, help, ?, exit, quit | Module navigation, route inventory, session exit | Partition/folder semantics and appliance topic help pending |

## Runtime and fidelity boundaries

Instructor Python functions observe, probe and advance in simulator.modules.ltm.runtime provide synthetic health results, response matching, timeout expiry and completed-request workloads. These controls are outside the trainee TMSH grammar. Clock and random state are persisted and checkpointed. In the bounded model, healthy disabled members retain health but lose new-work eligibility. Forced-offline members have offline effective availability. Pool availability follows effective member health, while active count follows eligibility. Virtual availability follows its configured pool.

These aggregation and timeout policies are simulator approximations requiring TMOS 17.x behavioral validation. Probe timing is controlled explicitly by the instructor. The full scheduler and richer workloads belong to the training phase. No configured addresses are contacted. Unknown health remains unknown. Administrative Reason strings are omitted where exact wording is unverified. No inherited defaults are invented.

The illustrative reference stores formatted counters. New exercises use raw integer counters. Workload simulation rejects abbreviated counter snapshots rather than guessing their original values. Counter rendering currently uses raw integers. reset-stats, display switches, qualified paths, IPv6, other LTM families, networking, administration, HA and GTM remain unimplemented.

## Evidence

- LTM-EXAMPLE-001 contains owner illustrative TMOS 17.x node/pool views. Member requests and sessions belong under Traffic, as confirmed by the owner. The point build is unknown.
- LTM-COMMAND-002 and LTM-MONITOR-003 are owner-supplied creation and HTTPS monitor forms. Send strings retain their backslash escapes.
- LTM-ADMIN-004 checks administrative state mappings against F5's maintained pool-member module. The source maps disabled to user-up/user-disabled, forced_offline to user-down/user-disabled, and enabled to user-up/user-enabled. [Pinned source](https://github.com/F5Networks/f5-ansible/blob/e3fa4ed40ba0f5b902913ae36b51440e36965cc6/ansible_collections/f5networks/f5_modules/plugins/modules/bigip_pool_member.py)
- LTM-ADDRESS-005 checks implicit virtual-address creation, address naming, last-user auto-delete and referenced deletion constraints against the F5 virtual-address module. [Pinned source](https://github.com/F5Networks/f5-ansible/blob/e3fa4ed40ba0f5b902913ae36b51440e36965cc6/ansible_collections/f5networks/f5_modules/plugins/modules/bigip_virtual_address.py)

Support claims remain bounded by the form and properties in this matrix. Add evidence and regression checks when expanding a row.

Current execution checkpoint is maintained in [STATE.md](STATE.md). Phase 1G local acceptance has passed. Native interactive SSH validation remains blocked.
