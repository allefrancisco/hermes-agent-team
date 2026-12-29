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


# Which model each level runs on is personal: it lives in .local/models.json, outside git,
# one per machine. templates/models.example.json shows the format.
MODELS = ROOT / ".local" / "models.json"
LEVELS = ("deep", "standard")
MODEL_KEYS = ("provider", "model", "reasoning_effort")


def model_findings(data, names):
    """What is wrong with a models file, as a list of findings; empty when it is right."""
    if not isinstance(data, dict):
        return ["it is not a JSON object"]
    found = []
    levels = data.get("levels")
    if not isinstance(levels, dict):
        return ["'levels' is missing"]
    for level in LEVELS:
        choice = levels.get(level)
        if not isinstance(choice, dict) or not choice.get("provider") or not choice.get("model"):
            found.append(f"level '{level}' needs 'provider' and 'model'")
    for level in sorted(set(levels) - set(LEVELS)):
        found.append(f"unknown level '{level}'")
    for name, choice in (data.get("agents") or {}).items():
        if name not in names:
            found.append(f"'agents' names '{name}', who is not in the team")
        elif not isinstance(choice, dict) or not choice or set(choice) - set(MODEL_KEYS):
            found.append(f"'agents.{name}' may set only {', '.join(MODEL_KEYS)}")
    delegation = data.get("delegation")
    if delegation:
        options = [o for o in delegation.get("options") or [] if isinstance(o, dict)]
        if not options:
            found.append("'delegation' has no options")
        for option in options:
            for key in ("name", "description", "provider", "model"):
                if not option.get(key):
                    found.append(f"a delegation option has no '{key}'")
        if delegation.get("default") not in [o.get("name") for o in options]:
            found.append("the delegation default is not one of its options")
    return found


def placeholders(data, where=""):
    """Every value still left as the example's '<...>' mark, by where it is in the file."""
    if isinstance(data, dict):
        return [found for key, value in data.items() for found in placeholders(value, f"{where}.{key}".lstrip("."))]
    if isinstance(data, list):
        return [found for i, value in enumerate(data) for found in placeholders(value, f"{where}[{i}]")]
    return [where] if isinstance(data, str) and data.startswith("<") else []


def read_models(path=MODELS):
    """The models file and its findings: (None, []) when there is none on this machine."""
    if not path.is_file():
        return None, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        return None, [f"it is not valid JSON: {error}"]
    found = model_findings(data, [agent["name"] for agent in team()])
    found += [f"'{where}' is still the example's mark: fill it in with your own value"
              for where in placeholders(data)]
    return (None if found else data), found


def model_for(agent, models):
    """Provider, model and effort for one agent: its level, then what the file sets for it alone."""
    choice = dict(models["levels"][agent["level"]])
    choice.update((models.get("agents") or {}).get(agent["name"], {}))
    return choice


def run(program, *args, cwd=None):
    """Run a program from the PATH and return the result, without raising."""
    exe = shutil.which(program)
    if exe is None:
        return subprocess.CompletedProcess([program, *args], 127, "", f"{program} not found on the PATH")
    return subprocess.run([exe, *args], text=True, capture_output=True,
                          encoding="utf-8", errors="replace", cwd=cwd)


def hermes(*args):
    return run("hermes", *args)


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
