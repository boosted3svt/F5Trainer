# Exercise database recovery

Run instructor commands on the Linux host as the account that owns the exercise database. On a dedicated SSH deployment, an administrator can use `sudo -u f5trainee` to run them. Keep backups in a location that the trainee account can write during checkpoint creation and that the administrator can store separately afterward.

## Create a backup

```sh
python -m simulator.training --database exercise.sqlite checkpoint --checkpoint exercise-backup.sqlite
```

A checkpoint captures both peers if the exercise has HA, together with running and saved configuration, events, grading history, archives and traffic-group ownership. The command uses SQLite’s backup interface and requires a new filename. Copy the completed checkpoint to separate storage.

## Recover to a new database

Use a fresh filename and preserve the original database for diagnosis. Run these commands from the directory where you want the recovered file, using the installed environment’s Python.

```sh
printf '%s\n' quit | python -m simulator --database recovered.sqlite
python -m simulator.training --database recovered.sqlite reset --checkpoint exercise-backup.sqlite
python -m simulator --database recovered.sqlite
```

Check one expected configuration and, for HA, confirm `show cm sync-status` and `show cm traffic-group`. Save a subsequent change with `save sys config` as usual. Leave any active trainee session before changing the SSH ForceCommand’s database path to the verified recovery file. Check the updated daemon configuration with `sshd -t` before reloading it.

For an intentional reset of a healthy database, disconnect the trainee and run `reset` against the existing exercise filename. This replaces its entire exercise state. For configuration-only rollback inside the trainee shell, use `load sys config` or the simulator’s UCS-style archive commands. [Configuration archive scope](../PHASE4A.md)

## Recover a busy live container

From the directory containing your Compose file, a temporary `docker compose restart` releases process-held locks while retaining the named data volume. Pause the exercise if the old console becomes available. Install the sustained-traffic fix with:

```sh
docker compose pull
docker compose up -d
```

The updated container compacts old operational logs before opening SSH/web, retains the latest 200 operational events per device and keeps traffic bookkeeping in a separate bounded window. Configured objects, counters, trainee command history, administrative audit, grading progress and completion remain intact. The exercise clock resumes from its committed value and does not catch up container downtime.

Live databases now use SQLite WAL. The instructor Checkpoints action and the checkpoint command above use SQLite's backup API and include committed WAL content in a standalone checkpoint. Use that completed checkpoint for file transfer and external storage.
