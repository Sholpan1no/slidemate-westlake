"""Run a project command with a wall-time limit and retain its diagnostic log."""
import os
from pathlib import Path
import signal
import subprocess
import sys

log = Path(sys.argv[1])
seconds = int(sys.argv[2])
with log.open('x') as stream:
    process = subprocess.Popen(sys.argv[3:], stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        code = process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        code = 124
print('\n'.join(log.read_text().splitlines()[-30:]))
raise SystemExit(code)
