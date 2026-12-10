"""Set the fixed trainee account password from a single-line Docker secret."""
from pathlib import Path
import subprocess
import sys

with Path(sys.argv[1]).open("rb") as source:
    password = source.read(1024).removesuffix(b"\n").removesuffix(b"\r")
if not 1 <= len(password) <= 511 or any(c in password for c in (b"\n", b"\r", b"\0")):
    sys.exit("The trainee password must be one nonempty line of at most 511 bytes.")
subprocess.run(["chpasswd"], input=b"f5trainee:" + password + b"\n", check=True)
