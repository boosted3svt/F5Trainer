# Phase 4B · HA and configuration synchronization

## Try it

From the checkout, prepare a fresh exercise database and launch the trainee shell. The scenario opens on `bigip-a`.

```bash
python -m simulator.training --database ha.sqlite prepare --scenario scenarios/ha-web.json
python -m simulator --database ha.sqlite
```

Run these commands in order. The node description gives you something concrete to compare.

```text
show cm sync-status
modify ltm node web01 description awaiting-sync
show cm sync-status
simulator peer bigip-b
list ltm node web01
simulator peer bigip-a
run cm config-sync to-group web-ha
simulator peer bigip-b
list ltm node web01
show cm sync-status
```

The first lookup on B shows the original node. The second shows `description "awaiting-sync"` and the status returns to `In Sync`. Tab completes group and device names, including partial names. `simulator peer` switches your viewpoint and resets navigation to the root. The prompt identifies the selected device. To start a new shell directly on B, use `python -m simulator --database ha.sqlite --peer bigip-b`.

Move the traffic group and verify ownership from both devices.

```text
simulator peer bigip-a
run sys failover standby
show sys failover
simulator peer bigip-b
show sys failover
show cm traffic-group traffic-group-1
```

A now reports standby, B reports active, and B owns the traffic group. Repeat the status commands after exiting and relaunching to verify persistence. The pair can fail over while the configurations differ.

## Instructor exercises

- For a connectivity exercise, run `python -m simulator.training --database ha.sqlite ha-link down` outside the trainee shell. Make a shared config edit. Check `show cm device` and `show cm sync-status` and try to sync. Restore the link with `ha-link up` and retry. `ha-trust down` and `ha-trust up` control the independent simulated trust condition.
- To test a conflict, edit the same node description independently on both peers. A normal push reports a simulator diagnostic and preserves both versions. Inspect the node on both peers. Once you have chosen the authoritative copy, run `run cm config-sync to-group web-ha force-full-load-push` **on the device whose copy you want to keep**. This replaces the destination’s entire eligible configuration, including eligible objects created only on that destination.
- To exercise the new owner after failover, run `python -m simulator.training --database ha.sqlite advance --peer bigip-b --seconds 5 --pool web_pool --requests 10`. Inspect both pools with `show ltm pool web_pool members`. Only the owner receives those synthetic requests. Monitoring and scheduled events continue on both devices as the common exercise clock advances.
- Instructor fault, recover, probe, grade, review and status accept `--peer NAME`. Without it, controls use the scenario’s starting peer. The ordinary objective schema works per peer. The sample is an ungraded walkthrough. Checkpoint/reset captures and restores the entire pair.

## Scope and persistence

| Operation | What changes |
| --- | --- |
| Edit or delete an object | Running configuration and dependencies on the selected peer |
| Manual config-sync | The destination’s eligible running records, including property provenance, and its validated dependency graph |
| `save sys config` | The selected peer’s saved configuration |
| `save/load sys ucs` | A configuration archive local to the selected peer, under the existing archive rules |
| Manual failover | The owner of the single traffic group and eligibility for future synthetic workload |
| Exit and relaunch | Reopens both running configurations, owner, sync baseline and runtime |
| Instructor checkpoint/reset | The entire exercise, including saved revisions, both peers’ runtime and the clock |

The training policy shares supported LTM objects, their partitions/folders and synthetic certificate/key metadata. Network interfaces, VLANs, self IPs and routes remain device-local. So do archive catalogs, health observations, counters and command histories. When a sync removes a member, its destination observations and counters expire. A changed monitor needs a fresh destination observation. Save explicitly on each device when the exercise calls for a saved revision.

Version-2 JSON opts in with an `ha` object. Required fields are `devices` (two distinct names), `device_group`, `traffic_group`, `owner` and `start_peer`. Common starting commands, health, faults, objectives and events are applied independently to both devices. Optional boolean `connected` and `trusted` default to true for the training pair. Optional `peer_setup` maps a device name to additional `commands` and/or `health` applied after the common baseline. For example, the following addition **inside** the `ha` object starts B with pending changes.

```json
"peer_setup": {
  "bigip-b": {
    "commands": ["modify ltm node web01 description standby-edit"]
  }
}
```

This milestone models two preprovisioned devices, one manual sync-failover group and one floating traffic group. Enrollment, automatic sync/failover, multiple groups, split brain, connection mirroring, native trust handshakes and heartbeat protocols remain outside this slice. The simulator labels its operational views. F5-maintained sources support the sync directions and status names. Exact TMOS 17.x display wording, native conflict handling, save behavior and failover transcripts still require validation. [Evidence record](fixtures/ha/evidence.json)
