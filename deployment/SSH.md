# Native Linux SSH deployment

This recipe targets a Linux host with a root-managed OpenSSH service. The supplied fragment launches the simulator immediately after public-key authentication for the dedicated f5trainee account.

## Host preparation

An administrator should create the dedicated account with a valid shell, install the project under /opt/f5trainer, and create /var/lib/f5trainer owned by f5trainee with mode 0700. Keep application files owned by the administrator and writable only by the administrator.

Create /opt/f5trainer/.venv with Python 3.11 or newer and install the built F5Trainer wheel there. Verify the package can be imported from outside the repository.

Install the trainee's public key in the account's ~/.ssh/authorized_keys. Keep ~/.ssh mode 0700 and authorized_keys mode 0600, owned by f5trainee. Generate the private key on the trainee's computer. Set the account password policy according to the host's OpenSSH requirements.

Optionally prepare the baseline as the trainee account:

```sh
/opt/f5trainer/.venv/bin/python -m simulator.training --database /var/lib/f5trainer/exercise.sqlite prepare
/opt/f5trainer/.venv/bin/python -m simulator.training --database /var/lib/f5trainer/exercise.sqlite checkpoint --checkpoint /var/lib/f5trainer/baseline.sqlite
```

Install [sshd-f5trainer.conf](sshd-f5trainer.conf) in the distribution's sshd include directory. Check how the main sshd configuration includes fragments, run sshd -t, and review sshd -T -C user=f5trainee,host=HOST,addr=CLIENT_ADDRESS before reloading the service. Preserve existing administration access during deployment.

## Desktop verification

Connect with ssh -t f5trainee@HOST after verifying the host-key fingerprint through a trusted channel. The first interactive prompt should be the simulator. Create/save an object, exit, reconnect and list it. Verify that exit closes the SSH connection, with remote commands, SFTP and forwarding rejected.

ForceCommand invokes the packaged simulator with --ssh-login. The application rejects SSH_ORIGINAL_COMMAND and noninteractive login. DisableForwarding and PermitUserRC no constrain the SSH transport. The host account remains dedicated to this simulator.

## Current validation

OpenSSH 10.0p2 accepted the supplied fragment and resolved the expected ForceCommand, public-key authentication, disabled forwarding and permitted TTY settings. An isolated loopback daemon authenticated the test key and rejected remote commands, subsystem requests and forwarding. Local interactive simulator tests passed.

Interactive SSH could not complete in the selected cloud container. The unprivileged daemon aborted during PTY/login-record handling, and sudo is unavailable. No system daemon configuration was changed. Native root-managed SSH login and access from another desktop remain deferred deployment checks, as accepted by the owner after Phase 1G. Automatic launch for f5trainee remains required. No temporary test listener is intended as a deployed service.
