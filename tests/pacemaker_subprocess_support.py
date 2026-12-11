"""Environment for running Pace Maker subprocesses with a temporary home."""

import os
import site


def isolated_pacemaker_env(home, src):
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("PACEMAKER_")
    }
    # Keep the parent's user-installed packages visible after redirecting HOME.
    if site.ENABLE_USER_SITE:
        env.setdefault("PYTHONUSERBASE", site.getuserbase())
    env.update(HOME=str(home), PYTHONPATH=src)
    return env
