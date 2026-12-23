# Run F5Trainer on a Docker server

The Linux x86-64 image runs the trainee SSH service on port 22 and the instructor console on port 8080. Docker supplies Python. A fresh installation starts with the graded failed-web-member exercise.

## Password login with Docker Compose

On the Docker server, save [compose.yaml](../compose.yaml) in a directory for this trainer or use the copy at the root of your clone. For an installation without a clone, download it with:

```sh
curl -fsSLO https://raw.githubusercontent.com/boosted3svt/F5Trainer/main/compose.yaml
```

From that directory, use Bash to set the trainee password. Compose mounts the file into the container as a secret. Startup applies it to the fixed SSH account `f5trainee`.

```bash
umask 077
read -rsp 'Choose a trainee SSH password: ' trainee_pw && printf '\n'
printf '%s\n' "$trainee_pw" > trainee_password.txt
unset trainee_pw
```

The default mappings are SSH **220 → 22** and instructor HTTP **127.0.0.1:8080 → 8080**. To customize them, create a `.env` alongside the Compose file. For example:

```dotenv
SSH_PORT=2222
INSTRUCTOR_PORT=9080
```

If migrating from the documented `docker run` installation, stop the old container first with `docker stop f5trainer`. Compose reuses its `f5trainer-data` volume, including exercises. Instructor sign-in uses admin/admin. If you previously chose another volume, put its name in `F5TRAINER_VOLUME` in `.env`.

```sh
docker compose pull
docker compose up -d
```

From the trainee desktop, run `ssh -p 2222 f5trainee@SERVER` for the example above or use port `220` with the defaults. Enter the trainee password to launch the simulator. For the instructor, sign in with username `admin` and password `admin`. With the example ports, run `ssh -N -L 9080:127.0.0.1:9080 admin@SERVER` through the Docker host's administration account and open `http://127.0.0.1:9080/`.

To rotate the trainee password, update the secret file and run `docker compose up -d --force-recreate`. For image updates, run `docker compose pull && docker compose up -d`. The named volume keeps progress across container replacement. Keep the volume when taking the service down. Setting `SSH_BIND` or `INSTRUCTOR_BIND` in `.env` selects the host listening address. For instructor access across a network, use the SSH tunnel or place an HTTPS proxy in front of the loopback service.

## Public-key login with docker run

On your **server**, put the trainee desktop’s **public** SSH key in `$HOME/f5trainee.pub`. The desktop keeps the private key. Choose a named volume for this installation.

```sh
docker pull ghcr.io/boosted3svt/f5trainer:latest
docker run -d --name f5trainer --restart unless-stopped \
  -p 220:22 -p 127.0.0.1:8080:8080 \
  --mount type=volume,src=f5trainer-data,dst=/data \
  --mount "type=bind,src=$HOME/f5trainee.pub,dst=/run/secrets/trainee.pub,readonly" \
  ghcr.io/boosted3svt/f5trainer:latest
```

To build from the repository, run `docker build -t f5trainer:local .` from its root and use `f5trainer:local` in the run command. A shim or shell wrapper on the Docker host is unnecessary.

## Connect from a desktop

**Trainee.** Use the private key matching the mounted public key, and substitute your server for SERVER.

```sh
ssh -p 220 -i ~/.ssh/id_ed25519 f5trainee@SERVER
```

After login, try `show ltm pool training_pool members`. Type `exit` to disconnect. The next login opens the same exercise.

**Instructor.** Sign in with username `admin` and password `admin`. The example binds HTTP to server loopback. From a desktop, forward the port using your normal **server administration SSH account** and keep that connection open.

```sh
ssh -N -L 8080:127.0.0.1:8080 admin@SERVER
```

Open [the instructor console](http://127.0.0.1:8080/) on the desktop. For shared remote browser access, use an HTTPS reverse proxy in front of the loopback port. HTTP Basic sign-in needs encrypted transport when crossing a network.

## Run an exercise

- **Exercise** shows the scenario and simulated clock. Choose a pool member to fail or recover immediately. To schedule a change, enter its absolute simulation second. Advance time to that second to apply the event. Synthetic requests target the selected VIP and update its default pool and eligible members. A shared pool accumulates traffic from each VIP that uses it. Select Clock only with zero requests to advance events without generating traffic. Paired scenarios also expose device selection, link and trust controls.
- **Scenarios** starts a bundled or saved exercise. Select a template, edit its JSON and give the copy a new name. **Validate and save** checks commands, object dependencies and scenario inputs before making the copy available. Starting a scenario replaces the active exercise.
- **Checkpoints** saves and restores the full exercise, including grading and clock. Disconnect the trainee before starting a scenario or restoring a checkpoint. Other instructor actions work while the trainee is connected.
- **Review** displays per-device objectives, recorded trainee commands and exercise events in graded scenarios. Version 1 scenarios have no grading rubric.

## Replace the container

Keep `f5trainer-data` and the SSH credential mount. Pull the desired image, stop and remove the old container, and repeat the run command with the same volume. The volume preserves the database, checkpoints, authored scenarios, SSH host identity. Instructor sign-in uses admin/admin. Use one running container per volume. Mount a different volume for an independent installation.

The publication workflow tests each image before pushing `latest` and the full Git commit SHA as separate tags. For a fixed deployment, use the commit tag. To repeat the SSH, browser-form and persistence checks locally, run `python3 deployment/container/smoke.py f5trainer:local` on the Docker host with Docker Compose v2 and an OpenSSH client installed. The check uses a disposable volume, key and loopback ports.

If Start scenario reports a connected trainee, disconnect the trainee and click Start scenario again. The selected scenario stays on the retry form. Refreshing a page leaves the existing exercise running. A successful start opens Exercise with simulation time 0s and reloads the scenario's initial health and scheduled events.


Synthetic traffic uses the existing completed-request model. Current Connections and Current Sessions return to zero after each completed batch. Bytes, packets, requests and total connections accumulate per VIP and member. Resetting one object's statistics changes that object's displayed baseline independently. Existing pool traffic from earlier images has no recorded VIP attribution and stays in the existing pool totals.

For CLI automation, use `python -m simulator.training --database exercise.sqlite advance --seconds 5 --requests 100 --virtual training_vip`. Existing `--pool` calls infer a VIP when exactly one uses the pool, and preserve pool-only exercises when there is no VIP. If several VIPs use the pool, specify `--virtual`.

## Live dashboard

The container runs the exercise continuously, even when the trainee disconnects or the instructor closes the browser. Sign in as admin/admin.

- Select a VIP in Traffic generator to reveal its rate slider. Choose 0–1000 completed requests per second and click Start / apply rate. Use its Start, Stop or Delete controls in the generator list to manage it. Each VIP has an independent generator, and its default pool receives the attributed traffic. A standby device's generators wait for ownership.
- Choose Pool member health failure, a pool and one of its available members. Or choose Node health failure and a node. Choose Stay down or Cycle between down and healthy. Cycling reveals separate down and healthy durations from 1 to 3600 seconds.
- Active issues shows each fault's phase. Stop removes its health overlay. Delete also removes its definition. Existing scenario failures, topology problems and trainee administration remain effective. A healthy interval exposes those underlying inputs, so a separate underlying failure can keep the target down.
- Disabling a member mitigates its traffic while the underlying injected fault continues. Re-enabling the member can expose that failure again. The instructor controls when to stop the fault.
- Pause exercise freezes traffic, recurring faults and scheduled scenario events. Resume continues at the retained phase. Rates use whole requests per second and fault durations use whole seconds. Workload remains a synthetic completed-request model.
- Device status, counters and activity refresh automatically while preserving unfinished form inputs. Used fault targets are managed through their existing issue controls. Validation errors stay on the dashboard with the entered values.
- Checkpoints include generator settings, faults, cycle phase and pause state. Restoring or starting an exercise coordinates with the scheduler and still requires the trainee to disconnect. Container replacement resumes logical progress without generating traffic or replaying cycles for container downtime. A new scenario starts fresh with no live generators or injected live faults.

The instructor CLI remains available for automation. Pause the live exercise before manually advancing time. Running the native Python shell/CLI alone retains deterministic manual stepping. The background scheduler is launched by the container entry point.

## Trainee logs and simulated bash

From the trainee TMSH prompt, use:

```text
show sys log ltm
show sys log audit
run util bash
```

At the simulated bash prompt, try:

```text
cat /var/log/ltm
tail -n 20 /var/log/ltm
cat /var/log/audit
ping -c 4 192.0.2.10
curl http://192.0.2.10:80/
tmsh show ltm pool training_pool members
exit
```

Exit returns to TMSH. A subsequent TMSH exit disconnects SSH. Tab completes the supported shell commands, virtual log paths and current diagnostic targets. Prefixing a command with tmsh delegates to the existing TMSH parser and completion engine. Quoted TMSH property values survive this delegation.

The LTM virtual log includes timestamped synthetic health inputs and derived node, pool-member, pool and VIP status transitions. Administrative changes remain visible in the audit virtual log. Each device in an HA exercise has its own logs. Log contents persist in the exercise database and checkpoints.

The owner-approved diagnostic model treats a configured node as reachable unless node health or topology contradicts it. A Node health / reachability failure blocks ping and direct curl. A pool-member failure affects the matching service port and can leave ping working. Direct curl uses service health independently of administrative disable, while a VIP diagnostic derives default-pool eligibility. Unconfigured endpoints, unsupported service ports and conflicting service observations return unknown. Reads do not advance the clock or send traffic.

Responses are synthetic structured snapshots, with a bounded echo count for ping. Log lines and prompt formatting remain simulator output. The source/evidence limits are in fixtures/diagnostics/evidence-001.json.

## Scenario builder and backend services

Open Scenario builder to define the exercise, underlying listeners, VIP/pool, configured members, starting problems and monitor. Listener IP/port/protocol, allowed Host names, hosted URIs and response bodies are separate from the member/monitor configuration. This supports intentional wrong ports, wrong Host/URI/receive strings, administrative node states and preloaded persistent/cycling faults. Review, then Save scenario or Save and start. Starting still requires the trainee to disconnect.

For an immediate example, start wrong-member-port from Scenarios. Its backend listens on 192.0.2.10:80, serves /health for Host app.example.com, and returns healthy. The member is deliberately configured on port 81. Correct its configuration to restore availability.

At the simulated bash prompt, all these forms are supported:

```sh
curl -IvkH "Host: app.example.com" http://192.0.2.10/health
curl -I -v -k -H "Host: app.example.com" http://192.0.2.10/health
curl -H "Host: app.example.com" http://192.0.2.10/health -Ivk
```

The quoted header and URL are separate shell arguments. A wrong Host or URI yields 404. A correct backend response can coexist with a down pool if its receive string is wrong. Model-based behavior requires a scenario with environment facts; older scenarios preserve their previous summaries.

LTM virtual logs now render syslog-style member/pool transitions and recovery. Exact standalone VIP text could not be verified, so those transitions use explicit SIM-VIP lines. The synthetic epoch and process ID zero preserve deterministic replay. Source hashes and validation limits are in fixtures/logs/evidence-001.json.

## Network map

Open the Network map tab for a live, read-only view of the selected appliance. Blank search includes all stored configuration and pool members, including unassigned objects. Exact names match exactly; use `*web01`, `web01*` or `*web01*` for suffix, prefix or contained-name matching. Local and fully qualified names are accepted. Matching nodes/members retain their VIP/pool context. Type/status filters narrow the selection, and Clear restores the complete view.

Expand any row for configuration, operational status and references. Updates arrive every two seconds while keeping expanded details and unsaved filters. Shared pools repeat under their VIPs; standalone sections cover unassigned pools, nodes and iRules. Other object types appear in generic inventory groups. The legend explains color/shape and current fidelity limits. An enabled unknown member stays blue but keeps its pool/default-pool VIP green; disabled or parent-blocked members do not qualify.

Long-running traffic uses bounded operational logs (latest 200 events per device) and separate bounded traffic bookkeeping. Configuration, total counters, audit, command history and grading evidence persist. Startup automatically compacts legacy logs before accepting SSH/web sessions. The database uses SQLite WAL for concurrent readers and a serialized writer; use instructor Checkpoints for standalone database backups. [Recovery/update instructions](RECOVERY.md#recover-a-busy-live-container)

## Trainee pause controls

Both trainee prompts display RUNNING or PAUSED. GUI changes redraw the status while the trainee is idle, preserving any partially typed command. In either simulated shell the trainee can run simpause to pause or simrun to resume; these are F5Trainer commands rather than native TMSH syntax. They share the GUI setting. Pause still freezes health checks, traffic, exercise time, events and fault cycling. The bundled scheduler resumes these after simrun without an instructor present. Completed graded exercises remain paused and reject resume until a new attempt or earlier checkpoint is loaded.
