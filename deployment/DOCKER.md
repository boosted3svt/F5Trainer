# Run F5Trainer on a Docker server

The Linux x86-64 image runs the trainee SSH service on port 22 and the instructor console on port 8080. Docker supplies Python. A fresh installation starts with the graded failed-web-member exercise.

## Start the trainer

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

**Instructor.** Retrieve the generated password on the server with `docker exec f5trainer cat /data/instructor/password`. The username is `instructor`. The example binds HTTP to server loopback. From a desktop, forward the port using your normal **server administration SSH account** and keep that connection open.

```sh
ssh -N -L 8080:127.0.0.1:8080 admin@SERVER
```

Open [the instructor console](http://127.0.0.1:8080/) on the desktop. For shared remote browser access, use an HTTPS reverse proxy in front of the loopback port. HTTP Basic sign-in needs encrypted transport when crossing a network.

## Run an exercise

- **Exercise** shows the scenario and simulated clock. Choose a pool member to fail or recover immediately. To schedule a change, enter its absolute simulation second. Advance time to that second to apply the event. Synthetic requests target the selected pool. Paired scenarios also expose device selection, link and trust controls.
- **Scenarios** starts a bundled or saved exercise. Select a template, edit its JSON and give the copy a new name. **Validate and save** checks commands, object dependencies and scenario inputs before making the copy available. Starting a scenario replaces the active exercise.
- **Checkpoints** saves and restores the full exercise, including grading and clock. Disconnect the trainee before starting a scenario or restoring a checkpoint. Other instructor actions work while the trainee is connected.
- **Review** displays per-device objectives, recorded trainee commands and exercise events in graded scenarios. Version 1 scenarios have no grading rubric.

## Replace the container

Keep `f5trainer-data` and the key mount. Pull the desired image, stop and remove the old container, and repeat the run command with the same volume. The volume preserves the database, checkpoints, authored scenarios, SSH host identity and instructor password. Use one running container per volume. Mount a different volume for an independent installation.

The publication workflow tests each image before pushing `latest` and the full Git commit SHA as separate tags. For a fixed deployment, use the commit tag. To repeat the SSH, browser-form and persistence checks locally, run `python3 deployment/container/smoke.py f5trainer:local` on the Docker host with an OpenSSH client installed. The check uses a disposable volume, key and loopback ports.
