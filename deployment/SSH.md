# Native Linux SSH deployment

This recipe is the native Linux deployment option and uses the host’s OpenSSH service. The planned Docker deployment bundles OpenSSH and the instructor HTTP service. [Roadmap](../ROADMAP.md) The supplied fragment launches the simulator immediately after public-key authentication for the dedicated f5trainee account.

## Host preparation

An administrator should create the dedicated account with a valid shell, install the project under /opt/f5trainer, and create /var/lib/f5trainer owned by f5trainee with mode 0700. Keep application files owned by the administrator and writable only by the administrator.

As administrator, create the virtual environment and install the wheel. Run the import check from outside the checkout.

```sh
python3 -m venv /opt/f5trainer/.venv
/opt/f5trainer/.venv/bin/python -m pip install /path/to/f5trainer-0.1.0-py3-none-any.whl
/opt/f5trainer/.venv/bin/python -I -c 'import simulator; print(simulator.__file__)'
```

The wheel requires Python 3.10 or newer. It resolves Lark and prompt-toolkit from your Python package index.

Install the trainee's public key in the account's ~/.ssh/authorized_keys. Keep ~/.ssh mode 0700 and authorized_keys mode 0600, owned by f5trainee. Generate the private key on the trainee's computer. Set the account password policy according to the host's OpenSSH requirements.

To prepare the sample exercise and its checkpoint, run these commands as the trainee account:

```sh
/opt/f5trainer/.venv/bin/python -I -m simulator.training --database /var/lib/f5trainer/exercise.sqlite prepare
/opt/f5trainer/.venv/bin/python -I -m simulator.training --database /var/lib/f5trainer/exercise.sqlite checkpoint --checkpoint /var/lib/f5trainer/baseline.sqlite
```

Install [sshd-f5trainer.conf](sshd-f5trainer.conf) in the distribution's sshd include directory. Check how the main sshd configuration includes fragments, run sshd -t, and review sshd -T -C user=f5trainee,host=HOST,addr=CLIENT_ADDRESS before reloading the service. Preserve existing administration access during deployment.

## Desktop verification

After verifying the host-key fingerprint through a trusted channel, connect with `ssh -t f5trainee@HOST`. Expect the simulator banner and prompt immediately. Run `create ltm node ssh_check address 192.0.2.50`, `save sys config` and `quit`. Reconnect and run `list ltm node ssh_check` to check persistence. Use a fresh exercise database for this smoke test.

From the same desktop, verify that `ssh f5trainee@HOST pwd`, `sftp f5trainee@HOST` and `ssh -W 127.0.0.1:22 f5trainee@HOST` each fail. Host-wide policy and the order of sshd configuration fragments can affect what the account inherits. Check the effective options for the account from the intended client address.

ForceCommand invokes the packaged simulator with `python -I` and `--ssh-login`. Isolated Python mode loads the administrator’s installation independently of the login directory and user Python environment. The application rejects SSH_ORIGINAL_COMMAND and noninteractive login. DisableForwarding and PermitUserRC no constrain the SSH transport. The host account remains dedicated to this simulator.

## Current validation

In Phase 5A, OpenSSH 10.0p2 accepted the supplied fragment and resolved public-key authentication, disabled forwarding, permitted PTY and the expected ForceCommand. An isolated loopback daemon authenticated an ephemeral public key and rejected remote commands, the SFTP subsystem and direct forwarding. The installed ForceCommand invocation launched successfully from a local PTY under Python 3.10.12.

Interactive SSH authenticated, then the unprivileged daemon aborted while setting PTY ownership and writing login records. The cloud system SSH service was left intact. A full login and reconnect test on a root-managed Linux host is still pending.

For checkpoint backup and restoration, see [Exercise database recovery](RECOVERY.md).
