"""Fallback for the test runner when neither timeout nor gtimeout is installed."""

import math
import os
import signal
import subprocess
import sys


def kill_group(child: subprocess.Popen) -> None:
    # A descendant can hold the runner's output pipe open after pytest exits.
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run(seconds: float, command: list[str]) -> int:
    """Return GNU timeout's deadline status and shell-compatible signal statuses."""
    if not math.isfinite(seconds) or seconds < 0:
        print("timeout must be a nonnegative number of seconds", file=sys.stderr)
        return 125

    child = None
    terminated = False

    def on_terminate(_signum, _frame):
        nonlocal terminated
        terminated = True
        if child is not None:
            kill_group(child)

    previous_handler = signal.signal(signal.SIGTERM, on_terminate)
    try:
        try:
            child = subprocess.Popen(command, start_new_session=True)
        except FileNotFoundError as exc:
            print(exc, file=sys.stderr)
            return 127
        except OSError as exc:
            print(exc, file=sys.stderr)
            return 126

        if terminated:
            kill_group(child)

        try:
            status = child.wait(timeout=seconds or None)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            kill_group(child)
            child.wait()
            if terminated:
                return 128 + signal.SIGTERM
            return 130 if isinstance(exc, KeyboardInterrupt) else 124
        if terminated:
            return 128 + signal.SIGTERM
        return 128 - status if status < 0 else status
    finally:
        signal.signal(signal.SIGTERM, previous_handler)


if __name__ == "__main__":
    seconds, *command = sys.argv[1:]
    sys.exit(run(float(seconds), command))
