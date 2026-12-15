"""Unit coverage for the per-file runner, with a synthetic pytest module."""

import shlex
import shutil
import subprocess
import sys
from pathlib import Path


def test_runner_continues_after_import_error_without_gnu_tools(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    repo = Path(__file__).resolve().parents[2]
    for name in ("run_tests.sh", "run_with_timeout.py"):
        source = repo / "scripts" / name
        if source.exists():
            shutil.copy(source, scripts / name)

    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("01_collection", "02_import", "03_pass", "04_timeout", "05_signal"):
        (tests / f"test_{name}.py").touch()

    modules = tmp_path / "modules"
    package = modules / "pytest"
    package.mkdir(parents=True)
    (modules / "claude_agent_sdk.py").touch()
    (package / "__init__.py").touch()
    (package / "__main__.py").write_text(
        """
import os
import signal
import sys
import time

case = sys.argv[1]
if "01_collection" in case:
    print("ERROR collecting fixture: unrelated failure")
    raise SystemExit(2)
if "02_import" in case:
    print("ModuleNotFoundError: No module named 'synthetic_missing'")
    raise SystemExit(2)
if "03_pass" in case:
    print("3 passed, 2 skipped, 1 xfailed in 0.01s")
    raise SystemExit(0)
if "04_timeout" in case:
    time.sleep(20)
if "05_signal" in case:
    os.kill(os.getpid(), signal.SIGTERM)
raise SystemExit(4)
""",
        encoding="utf-8",
    )

    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("awk", "basename", "date", "dirname", "sed", "tail"):
        (tools / name).symlink_to(shutil.which(name))
    grep = tools / "grep"
    native_grep = shlex.quote(shutil.which("grep"))
    grep.write_text(
        "#!/bin/sh\ncase \"$1\" in *P*) exit 2;; esac\n"
        f"exec {native_grep} \"$@\"\n",
        encoding="utf-8",
    )
    grep.chmod(0o755)

    result = subprocess.run(
        [shutil.which("bash"), str(scripts / "run_tests.sh"), "--quick"],
        env={
            "PATH": str(tools),
            "HOME": str(tmp_path),
            "TMPDIR": str(tmp_path),
            "PYTHONPATH": str(modules),
            "PACEMAKER_TEST_PYTHON": sys.executable,
            "PACEMAKER_TEST_TIMEOUT": "1",
        },
        capture_output=True,
        text=True,
        timeout=12,
        check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "hint: missing module 'synthetic_missing'" in result.stdout
    assert "3 passed, 2 skipped, 1 xfailed" in result.stdout
    assert "TIMEOUT" in result.stdout
    assert "KILLED (signal 15)" in result.stdout
    assert "TOTAL: 3 passed, 0 failed, 0 errored, 2 skipped" in result.stdout
