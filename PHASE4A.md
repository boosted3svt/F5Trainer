# Phase 4A — topology, reachability and configuration recovery

Status: complete for this bounded scope, Sol / High. Baseline: 187 tests; final: 209 passing on Python 3.10.12 and 3.12.14. Installed-wheel acceptance on Python 3.10.12 passed. HA/config-sync is next, Astra / High, pending a separate handoff.

## Accepted design

The owner approved opt-in topology evaluation per scenario and configuration-only named simulator UCS-style archives. Existing JSON versions 1/2 remain compatible. No host interfaces, packets, external probes or real UCS files are involved.

1. Compose an appliance dependency profile from module-owned declarations. Keep the existing LTM repository entry point as a compatibility wrapper. Register networking/system operations through the existing registry; do not change parser or dispatcher.
2. Add a bounded IPv4/default-route-domain network slice: instructor-supplied physical interface inventory and link observations; interface enable/disable/description; VLAN tag and explicit tagged/untagged membership; self IP address/prefix and VLAN; gateway static routes. Require explicit training inputs instead of guessing appliance defaults. Protect interface/VLAN/self references and partition/folder lifetimes.
3. Opt-in scenario `network` data declares interfaces with explicit admin/link state and optional topology evaluation. Resolve connected prefixes and static routes by longest prefix, with directly connected next hops and an active VLAN/interface path. Equal-cost ambiguity returns unknown; do not simulate ECMP, recursive routes, route domains, ARP, return routing or client-side traffic.
4. Keep observed application health separate from sampled topology reachability. Sample topology at scenario initialization, explicit probe, and instructor advancement boundaries. Route changes do not rewrite configured node/member administration. A route repair becomes visible to pool health on the next synthetic topology sample; independent injected failures remain failures. Read-only diagnostics can inspect current topology immediately. Sampling is a documented training approximation, not TMOS monitor scheduler fidelity.
5. Add named configuration archives using `save/load/list/delete sys ucs` forms, stored inside the selected simulator database. Restore the entire selected appliance configuration and rebuild dependencies atomically; preserve instructor time, faults, history, rubric, statistics and peers. Snapshot/checkpoint remains the full-world mechanism. Archive names are identifiers, never host paths. Archives are not BIG-IP-compatible files. No licensing/password/encryption/import/export options in this slice.
6. Add a version-2 missing-route exercise and a backup/change/restore walkthrough. Validate through normal shell entry, grading, restart, checkpoint/reset and Python 3.10/3.12 regression.

## Coverage and exit checks

- Configuration CRUD/list and completion for VLAN/self/route; list/show/modify existing interfaces.
- Clear simulator-labeled topology diagnostics, including unreachable and unknown cases; no fabricated syslog or exact F5 runtime table claims.
- A missing route can be diagnosed and repaired; the next sample recovers dependent member/pool/VIP availability without overriding an application fault.
- Backup restores VIPs, pools, members, nodes, monitors, profiles and topology, including objects changed or deleted after backup. Missing/invalid archives fail atomically.
- Legacy scenarios/databases retain behavior. Configuration/profile migration, archives and topology survive process reopen and full-world checkpoint reset.
- Tests guard against real network/subprocess execution and prove partition isolation and read-only rendering.

## Evidence and deferred work

F5-maintained f5-ansible revision e3fa4ed40ba0f5b902913ae36b51440e36965cc6: bigip_vlan, bigip_selfip, bigip_static_route, bigip_interface, bigip_ucs and bigip_ucs_fetch. These establish property/reference semantics and UCS command forms, not exact 17.x output. CloudDocs v17 URLs returned the generic landing page; latest reference requests returned HTTP 503. Exact wording, omitted defaults, monitor timing and archive side effects require validation.

Trunks, route domains, ARP, resource metrics, services, user/RBAC expansion and broader system administration are deferred until a training objective requires them. They remain unimplemented, not implicitly complete.

The owner requested a primary instructor web GUI at final handoff: scenario selection, configuration, faults, time/workload, checkpoints, grading and review via buttons/tabs/forms. Preserve the no-REST constraint; propose server-rendered forms at that milestone. Optional AI remains independent and optional. Do not implement either interface or AI in 4A.
