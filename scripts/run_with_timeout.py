"""Fallback for the test runner when neither timeout nor gtimeout is installed."""

import math
import os
import signal
import subprocess
import sys


def run(seconds: float, command: list[str]) -> int:
    """Return GNU timeout's deadline status and shell-compatible signal statuses."""
    if not math.isfinite(seconds) or seconds < 0:
        print("timeout must be a nonnegative number of seconds", file=sys.stderr)
        return 125
    try:
        child = subprocess.Popen(command, start_new_session=True)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 127
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 126

    try:
        status = child.wait(timeout=seconds or None)
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        # Kill the group, not just pytest: a child can keep the runner's output
        # pipes open after its parent has died.
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        return 130 if isinstance(exc, KeyboardInterrupt) else 124
    return 128 - status if status < 0 else status


if __name__ == "__main__":
    seconds, *command = sys.argv[1:]
    sys.exit(run(float(seconds), command))
