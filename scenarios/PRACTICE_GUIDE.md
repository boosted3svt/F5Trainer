# Instructor guide for the practice scenario pack

These six version-2 JSON files require the release that supports allow_missing objectives, member_count/member_names checks and VIP destination editing. The published image bundles the scenarios in the Scenarios selector.

Every exercise includes underlying backend listeners, Host/URI requirements and response bodies. No live generators or cycling faults start automatically. Operational health follows the configured monitor. Allow about one monitor interval after a repair.

Review shows the named objectives. Configuration checks describe the current state and can regress if changes are undone. Observation checks remember successful output exposure. Preservation checks can already be green at the start. There are 50 objectives across the pack.

## Import or launch

After updating the image, select any practice-01 through practice-06 exercise in Scenarios. Disconnect the trainee and click Start scenario.

For manual import, open Scenarios → Author a scenario, choose a unique library name, paste a complete JSON file into Scenario JSON, then click Validate and save. Select the saved exercise to start it. The JSON id remains the grading scenario identity.

For a native installation, prepare a new database and launch it using:

```sh
python -m simulator.training --database practice.sqlite prepare --scenario scenarios/practice-01-wrong-member-port.json
python -m simulator --database practice.sqlite
```

Share each scenario description as the trainee brief. Keep the reference commands with the instructor. The following commands are instructor answer keys. Enter them at the trainee TMSH prompt. A final save sys config is useful practice but is outside the scored objectives.

## practice-01-wrong-member-port

Repair web_pool. The server web01 at 192.0.2.11 listens on HTTP port 80, accepts Host app.training.example, and serves /health with body app-ready. The VIP web_vip should remain 198.51.100.11:80. Inspect the pool, correct the member endpoint, and verify availability. Preserve the web_http monitor and a single-member pool.

### Scored objectives

- Inspect pool members
- Remove incorrect port 8080
- Configure member on port 80
- Retain exactly one correct member
- Preserve the assigned monitor
- Restore member health
- Restore pool availability
- Verify VIP availability and destination

### Reference solution

```tmsh
show ltm pool web_pool members
modify ltm pool web_pool members delete { web01:8080 }
modify ltm pool web_pool members add { web01:80 }
```

Wait for the monitor to sample, then use the instructor Review tab to confirm every objective is green.

## practice-02-wrong-monitor-protocol

Repair secure_pool without changing its member port. secure01 at 192.0.2.21 listens on HTTPS port 443, accepts Host secure.training.example and serves /health with body secure-ready. Create HTTPS monitor secure_https using interval 5, timeout 16 and a matching GET/Host/receive string. Attach it to the pool. Preserve secure01:443 and the existing VIP/backend TLS settings.

### Scored objectives

- Inspect failing pool
- Create matching HTTPS monitor
- Attach HTTPS monitor
- Preserve the correct member endpoint
- Restore monitored member
- Restore secure pool
- Verify secure VIP

### Reference solution

```tmsh
show ltm pool secure_pool members
create ltm monitor https secure_https defaults-from https interval 5 timeout 16 send "GET /health HTTP/1.1\r\nHost: secure.training.example\r\nConnection: close\r\n\r\n" recv "secure-ready"
modify ltm pool secure_pool monitor secure_https
```

Wait for the monitor to sample, then use the instructor Review tab to confirm every objective is green.

## practice-03-new-deployment

Deploy a new HTTP application. Create nodes orders01=192.0.2.31 and orders02=192.0.2.32. Both servers listen on HTTP port 8080, accept Host orders.training.example and serve /health with body orders-ready. Create HTTP monitor orders_http with interval 5, timeout 16, a GET /health request carrying that Host header, and recv orders-ready. Create round-robin pool orders_pool with exactly orders01:8080 and orders02:8080. Create orders_vip at 198.51.100.31:80 using tcp/http profiles, automap and default pool orders_pool. Inspect operational members after deployment.

### Scored objectives

- Create orders01 node
- Create orders02 node
- Create application monitor
- Create round robin pool
- Assign application monitor
- Add first application member
- Add second application member
- Verify exact deployment membership
- Create correctly linked VIP
- Verify application availability
- Inspect deployed members

### Reference solution

```tmsh
create ltm node orders01 address 192.0.2.31
create ltm node orders02 address 192.0.2.32
create ltm monitor http orders_http defaults-from http interval 5 timeout 16 send "GET /health HTTP/1.1\r\nHost: orders.training.example\r\nConnection: close\r\n\r\n" recv "orders-ready"
create ltm pool orders_pool load-balancing-mode round-robin monitor orders_http members add { orders01:8080 orders02:8080 }
create ltm virtual orders_vip destination 198.51.100.31:80 profiles add { tcp http } pool orders_pool source-address-translation { type automap }
show ltm pool orders_pool members
```

Wait for the monitor to sample, then use the instructor Review tab to confirm every objective is green.

## practice-04-replace-member

Replace retiring member web02:80 in web_pool with replacement web04:80 at 192.0.2.44. Keep web01:80 and web03:80, with exactly three members at completion. The replacement node is not configured yet. All backends listen on HTTP 80, accept Host app.training.example and serve /health with body app-ready. Replace the member and verify the replacement and pool health.

### Scored objectives

- Inspect original membership
- Create replacement node
- Remove retiring member
- Add healthy replacement member
- Verify final member total is three
- Preserve exact final membership
- Preserve pool availability
- Preserve VIP binding

### Reference solution

```tmsh
show ltm pool web_pool members
create ltm node web04 address 192.0.2.44
modify ltm pool web_pool members replace-all-with { web01:80 web03:80 web04:80 }
```

Wait for the monitor to sample, then use the instructor Review tab to confirm every objective is green.

## practice-05-add-capacity

Add two new servers to web_pool. Configure web03=192.0.2.53 and web04=192.0.2.54 and add web03:80/web04:80. Preserve web01:80 and web02:80. Finish with exactly four members using the existing web_http monitor and web_vip. Every server listens on HTTP 80, accepts Host app.training.example and serves /health with body app-ready.

### Scored objectives

- Inspect capacity before changes
- Create web03 node
- Create web04 node
- Add healthy web03 member
- Add healthy web04 member
- Reach four members
- Preserve original and new membership
- Preserve monitor assignment
- Verify VIP remains available

### Reference solution

```tmsh
show ltm pool web_pool members
create ltm node web03 address 192.0.2.53
create ltm node web04 address 192.0.2.54
modify ltm pool web_pool members add { web03:80 web04:80 }
```

Wait for the monitor to sample, then use the instructor Review tab to confirm every objective is green.

## practice-06-correct-vip-address

Correct the destination address of web_vip from its mistaken value to exactly 198.51.100.61:80. Keep its existing name, web_pool, tcp/http profiles and automap. The healthy backend web01=192.0.2.61 serves HTTP port 80, Host app.training.example, URI /health and body app-ready. Inspect the VIP before changing it and verify the final operational view.

### Scored objectives

- Inspect existing VIP configuration
- Correct destination IP and retain port
- Preserve default pool
- Preserve TCP HTTP profiles and automap
- Preserve backend membership
- Verify corrected VIP operational state
- Inspect corrected VIP status

### Reference solution

```tmsh
list ltm virtual web_vip
modify ltm virtual web_vip destination 198.51.100.61:80
show ltm virtual web_vip
```

Wait for the monitor to sample, then use the instructor Review tab to confirm every objective is green.
