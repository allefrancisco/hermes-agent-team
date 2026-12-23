"""Shared helpers for the scripts: find the programs and read the team. No external dependency."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Always write UTF-8, so non-ASCII text survives a console set to another encoding.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

# The Hermes scheduler runs with a short PATH: add the usual places.
# They go at the END: whatever is already on the caller's PATH wins.
_EXTRA = [Path.home() / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
os.environ["PATH"] = os.pathsep.join(
    [os.environ.get("PATH", "")] + [str(p) for p in _EXTRA if p.is_dir()])


def team():
    return json.loads((ROOT / "agents" / "team.json").read_text(encoding="utf-8"))


def run(program, *args, cwd=None):
    """Run a program from the PATH and return the result, without raising."""
    exe = shutil.which(program)
    if exe is None:
        return subprocess.CompletedProcess([program, *args], 127, "", f"{program} not found on the PATH")
    return subprocess.run([exe, *args], text=True, capture_output=True,
                          encoding="utf-8", errors="replace", cwd=cwd)


def hermes(*args):
    return run("hermes", *args)


def gh(*args):
    # Outside any repository: gh never touches a local branch or a worktree.
    return run("gh", *args, cwd=str(Path.home()))
