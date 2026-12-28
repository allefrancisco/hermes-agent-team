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


def profile_dir(name):
    """The agent's folder, read from Hermes itself (its place changes with the system)."""
    shown = hermes("profile", "show", name)
    for line in shown.stdout.splitlines():
        if line.strip().startswith("Path:"):
            return Path(line.split(":", 1)[1].strip())
    return None


def skills(folder):
    """Every skill saved in a Hermes folder: name -> the skill's own folder."""
    root = Path(folder) / "skills"
    return {f.parent.name: f.parent for f in root.rglob("SKILL.md")} if root.is_dir() else {}


def factory_skills(folder):
    """Names of the skills Hermes itself ships, read from the list Hermes keeps."""
    listed = Path(folder) / "skills" / ".bundled_manifest"
    if not listed.is_file():
        return set()
    return {line.split(":")[0].strip() for line in listed.read_text(encoding="utf-8").splitlines() if line.strip()}


def copied_skills(folder, default):
    """Skills an agent holds that are a copy of the owner's own: not shipped by
    Hermes, and present under the same name in the owner's profile. A skill the
    agent saved by itself is not in that profile, so it is never listed here."""
    shipped = factory_skills(folder) | factory_skills(default)
    owners = skills(default)
    return {name: path for name, path in skills(folder).items() if name not in shipped and name in owners}


def copied_memory(folder, default):
    """Memory files in an agent's folder that are a byte-for-byte copy of the owner's."""
    found = []
    for name in ("MEMORY.md", "USER.md"):
        mine, owners = Path(folder) / "memories" / name, Path(default) / "memories" / name
        if mine.is_file() and owners.is_file() and mine.read_bytes() == owners.read_bytes():
            found.append(mine)
    return found
