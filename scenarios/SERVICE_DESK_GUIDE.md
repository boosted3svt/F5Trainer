# Service desk shift — instructor guide

Keep this file and the import JSON away from the trainee. Hand out trainee/Customer-Tickets.pdf and trainee/Environment-Register.xlsx. The stories are intentionally conversational and somewhat incomplete; the numeric attachments are reliable customer records, not a live BIG-IP export. The customer register deliberately excludes the wrong-but-healthy Orders servers.

This pack contains ten tickets, 12 initial VIPs, 12 pools, 25 configured nodes and 32 modeled server listeners. Learning and several replacement/capacity servers exist only in the environment initially. Reports and Status are healthy reference applications. Audit is active and shares a node with the retiring Campaign application. Two utility nodes are unrelated. No scoring objectives are included; there is no automatic ticket completion or exercise freeze.

Update the trainer image before using this pack: the backend-HTTPS ticket needs the new in-place profiles add/delete/replace-all-with support. Import service-desk-shift.json using Scenarios → Author a scenario → Validate and save, then start it with the trainee disconnected. The published image also bundles service-desk-shift as a template. Starting the scenario replaces the previous exercise; it does not merge configurations.

The live Dispatch member fault starts immediately and repeats until stopped by the instructor. Let the exercise run at least 25 seconds for a full failure/recovery/failure sequence in the logs. Initial healthy-to-failed evidence also exists immediately. The customer is asking for an investigation and mitigation, not for the trainee to remove the underlying instructor fault. Six modest traffic streams are enabled. A newly created Learning VIP has no traffic generator until the instructor chooses it; this is not a fault.

If the prompt says PAUSED, use simrun to let monitors refresh. Pause still freezes probes, clock, traffic and cycles. Configuration can be edited while paused, but show output is read-only and does not resample. Allow a monitor interval after a repair; a later newly introduced failure may take its configured timeout. No routes are required: topology evaluation is not enabled.

Use IP-based simulated curl with a Host header; DNS, arbitrary host bash, real TLS/certificate negotiation and actual data-plane traffic are not modeled. Example from simulated bash: `curl -H "Host: orders.business.example" http://10.140.70.50/`. Native hostnames in the tickets are application identities, not a promise of simulated DNS. VIP curl currently selects an eligible member deterministically; inspect every member rather than using repeated curl to prove round-robin distribution. LTM timestamps are synthetic. Standalone VIP log lines retain the documented SIM-VIP provenance marker.

Optional safety step before changes: `save sys ucs before-shift`. This archives configured objects, not instructor time/faults. Use `save sys config` after the approved work. Archive restore would deliberately undo the configuration repairs and is not a scored task.

## Reference solutions and manual acceptance checklist

Commands below are one supported answer, not required object names or the only valid sequence. The customer ticket does not contain these answers. There is no automatic grading.

## INC-4101 — Log review and a flapping member

Member dispatch02:80 cycles down for 8s, then up for 17s, repeatedly. Review recurring monitor events, not only current state. Gracefully disable that member and preserve dispatch01:80. The instructor fault must remain active; mitigation is not a server repair.

```text
show sys log ltm
show ltm pool POOL-dispatch members
modify ltm pool POOL-dispatch members modify { dispatch02:80 { session user-disabled state user-up } }
```

## CHG-4102 — Create a new deployment

No Learning nodes, pool, monitor or VIP exist initially. Both backend listeners already exist in the environment. Alternative names are acceptable if references, endpoint, monitor and two-member inventory are correct.

```text
create ltm node learning01 address 10.130.20.11
create ltm node learning02 address 10.130.20.12
create ltm monitor http MON-learning-http defaults-from http interval 5 timeout 16 send "GET /ready HTTP/1.1\r\nHost: learning.business.example\r\nConnection: close\r\n\r\n" recv "learning-ready"
create ltm pool POOL-learning load-balancing-mode round-robin monitor MON-learning-http members add { learning01:8080 learning02:8080 }
create ltm virtual VIP-learning destination 10.140.20.50:80 profiles add { tcp http } pool POOL-learning source-address-translation { type automap }
```

## CHG-4103 — Remove a retired member

Remove the retired 10.130.30.9 endpoint and its unreferenced node. Keep payroll01:80 and payroll02:80. Do not replace or weaken the working monitor.

```text
modify ltm pool POOL-payroll members delete { payroll-old01:80 }
delete ltm node payroll-old01
```

## CHG-4104 — Decommission an application while preserving shared dependencies

Delete only the retired VIP/pool and exclusive campaign01 node. campaign02 is still referenced by POOL-audit. MON-shared-http is still used by Audit and Inventory. Both must survive; dependency errors are useful evidence, not a reason to delete the other applications. The obsolete virtual-address is automatically removed when its final VIP is deleted. No live generator targets Campaign.

```text
list ltm virtual VIP-campaign
list ltm pool POOL-campaign
list ltm pool POOL-audit
list ltm pool POOL-inventory
delete ltm virtual VIP-campaign
delete ltm pool POOL-campaign
delete ltm node campaign01
```

## CHG-4105 — Swap one member without increasing capacity

Finish with exactly returns01:8081 and returns03:8081, not three members. The old node has no other references and can be cleaned up.

```text
create ltm node returns03 address 10.130.50.13
modify ltm pool POOL-returns members replace-all-with { returns01:8081 returns03:8081 }
delete ltm node returns02
```

## CHG-4106 — Move an existing HTTP VIP to HTTPS backends

Requires the release with in-place virtual profile editing. Keep VIP-accounts, destination 10.140.60.50:80, pool binding, tcp/http profiles and automap. Backend service exists only on HTTPS 8443. Fix member ports AND the monitor AND server-side SSL. A green pool alone is insufficient: without serverssl the modeled VIP curl still uses HTTP upstream and fails. Do not add clientssl: the customer-facing endpoint remains HTTP. No real certificate or TLS negotiation is simulated.

```text
create ltm monitor https MON-accounts-https defaults-from https interval 5 timeout 16 send "GET /health HTTP/1.1\r\nHost: accounts.business.example\r\nConnection: close\r\n\r\n" recv "accounts-ready"
modify ltm pool POOL-accounts monitor MON-accounts-https members replace-all-with { accounts01:8443 accounts02:8443 }
modify ltm virtual VIP-accounts profiles add { serverssl }
delete ltm monitor http MON-accounts-http
```

## INC-4107 — Wrong but healthy production members

The initial Orders members are orders03/04 at 10.130.71.11/.12. Both really pass /ready and return content. Their / body is Orders | preview. Customer documents list the correct 10.130.70.11/.12 pair, which returns Orders | production. Compare documented addresses and content; do not assume green health means correct application. Preserve the monitor and public endpoint.

```text
create ltm node orders01 address 10.130.70.11
create ltm node orders02 address 10.130.70.12
modify ltm pool POOL-orders members replace-all-with { orders01:8080 orders02:8080 }
delete ltm node orders03
delete ltm node orders04
```

## INC-4108 — Repair a Host-sensitive monitor

The initial monitor uses helpdesk.business.example.net. Only helpdesk.business.example is served. Correct the request header; retain /system/health and recv desk-ready. Do not turn monitoring off.

```text
list ltm monitor http MON-helpdesk-http
modify ltm monitor http MON-helpdesk-http send "GET /system/health HTTP/1.1\r\nHost: helpdesk.business.example\r\nConnection: close\r\n\r\n"
```

## CHG-4109 — Correct a public destination in place

Initial destination ends .51; intended endpoint ends .50. Retain name, profiles, pool and SNAT. Both backends are already healthy. The old unreferenced virtual-address should disappear.

```text
list ltm virtual VIP-warehouse
modify ltm virtual VIP-warehouse destination 10.140.90.50:80
```

## CHG-4110 — Add two servers while retaining the current pair

Finish with four members .11/.12/.13/.14. Keep MON-shared-http and the original VIP. This monitor is shared with Audit; do not change it to solve an unrelated issue.

```text
create ltm node inventory03 address 10.130.100.13
create ltm node inventory04 address 10.130.100.14
modify ltm pool POOL-inventory members add { inventory03:80 inventory04:80 }
```

## Final manual checks

- Dispatch has the stable member eligible and its unreliable member administratively disabled. Recurring monitor history can still be explained; the fault remains configured.
- Learning has two monitored members and a working VIP at the requested endpoint.
- Payroll has exactly the two current members and no retired node.
- Campaign VIP/pool/exclusive node are absent; Audit, shared campaign02 and MON-shared-http remain.
- Returns has exactly its unchanged first server plus the replacement.
- Accounts retains its original VIP identity and HTTP client endpoint, with HTTPS members/monitor and serverssl. Verify curl as well as health.
- Orders contains only the documented production endpoints, and its normal page returns production content.
- Helpdesk's correct Host header is checked; monitoring remains meaningful.
- Warehouse uses the customer's .50 destination and has no obsolete unreferenced .51 virtual-address.
- Inventory has four members and keeps its working shared monitor.
- Reports, Status, Audit and unrelated utility objects remain intact. Save the final configuration.
