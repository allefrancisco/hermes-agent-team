#!/usr/bin/env python3
"""Install or update the agent team in the Hermes on this machine.

Usage:
  python tools/install.py                       install or update
  python tools/install.py --skills              also install the team's skills
  python tools/install.py --skills --replace AGENT/SKILL     take the team's version
  python tools/install.py --skills --keep-both AGENT/SKILL   keep both versions
  python tools/install.py --help                show this text

For each agent in agents/team.json: creates the agent if it does not exist and
writes its persona, display name, description, icon, command blocks, automatic
context compression and the protection of instruction files.
The model is personal: team.json gives each agent a level (deep or standard),
and .local/models.json, outside git and one per machine, gives each level its
provider, model and reasoning effort. Without that file the models are left as
they are, and the run says so. When the file declares delegation routes, the
agent marked "delegates" (the guardian) gets the official advanced-delegation
plugin and those routes, the named model each subagent runs on. It also
keeps the owner's own Hermes out of the agent: it removes the skills and the
memory copied from the owner's profile and turns the shared memory off. Then turns off the board's automatic
decomposition, leaves the board with no default assignee, sets how many cards run at
a time (three, and one per agent) and creates the routine that completes the delivery
card when the owner merges.

The team's skills live in agents/<name>/skills/<skill>/. Without --skills they are
only listed. With it, a skill the agent does not have is installed, one unchanged
since the last delivery is updated, and one the agent changed is left as it is:
the run says so, and the owner chooses with --replace or --keep-both.

Runs on Windows, Linux and macOS, with the Python standard library only.
Running it again is safe: it reapplies what is in this folder.
Exit 0: everything applied. Exit 1: a step failed, listed on screen.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

from common import ROOT, copied_memory, copied_skills, hermes, model_for, profile_dir, read_models, run, skills, team

ROUTINE = "Sync merges with the board"
BRIDGE = "sync_merges.py"
# The official plugin that lets delegate_task pick a named model route per subagent.
DELEGATION_PLUGIN = "advanced-delegation"
# Where a team skill lands in an agent that does not have it yet, and the record of what was delivered.
SKILLS_CATEGORY = "agent-team"
DELIVERED = "team-skills.json"
# Parallel work starts small: one card per agent, three on the board at a time.
MAX_IN_PROGRESS, MAX_PER_AGENT = 3, 1

# Blocked in every agent: merge, approval, force push and push to main.
# The merge into dev goes through merge_dev.py, which refuses any other target.
# On Azure DevOps the agents reach pull requests through repo.py only: completing, voting,
# changing a policy and the raw API calls are blocked.
# Hermes does not treat a cloud command as dangerous, so the commands that change an
# environment are blocked here: destroying, in every agent; changing, in every agent that
# team.json does not mark with changes_cloud.
DENY = ["gh pr merge*", "gh pr review*", "gh api*pulls*merge*", "git push*--force*",
        "git push* -f*", "git push*:main*", "git push*:master*", "git push origin main*",
        "git push origin master*", "gh repo delete*",
        "az repos pr update*", "az repos pr set-vote*", "az repos pr reviewer*", "az repos pr policy*",
        "az repos policy*", "az repos delete*", "az devops invoke*", "az rest*",
        "terraform* destroy*", "terraform*-destroy*"]
DENY_CHANGE = ["terraform* apply*", "terraform* import*",
               # publishing code to an Azure Function: the zip deployment and the Core Tools
               "az functionapp deploy*", "func* publish*",
               # restarting, stopping, changing or deleting an Azure PostgreSQL server
               "az postgres*server restart*", "az postgres*server stop*",
               "az postgres*server update*", "az postgres*server delete*"]

failures = []


def step(label, result):
    if result.returncode != 0:
        failures.append(f"{label}: {(result.stderr or result.stdout).strip()[:200]}")
    return result.returncode == 0


def off_main():
    """The branch this clone is on when it is a git checkout outside main, else None.

    The agents read rules.md and run tools/ straight from this folder, so what it holds
    must be what was approved. A copy with no git of its own (a download, a test) is not checked.
    """
    top = run("git", "-C", str(ROOT), "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not os.path.samefile(top.stdout.strip(), ROOT):
        return None
    head = run("git", "-C", str(ROOT), "symbolic-ref", "--short", "-q", "HEAD")
    branch = head.stdout.strip() or "a commit with no branch"
    return None if branch == "main" else branch


def isolate(name, folder, default):
    """Keep the owner's own Hermes out of the agent: no skill, memory or memory
    service of the owner reaches the team. What the agent saved by itself stays."""
    for skill, path in sorted(copied_skills(folder, default).items()):
        shutil.rmtree(path)
        print(f"{name}: removed the owner's skill '{skill}'")
    for path in copied_memory(folder, default):
        path.unlink()
        print(f"{name}: removed the copy of the owner's {path.name}")
    # The agent works from the card, the issue and the repository: no memory crosses projects.
    step(f"{name}: memory service", hermes("-p", name, "config", "set", "memory.provider", ""))
    step(f"{name}: memory", hermes("-p", name, "config", "set", "memory.memory_enabled", "false"))
    step(f"{name}: owner profile", hermes("-p", name, "config", "set", "memory.user_profile_enabled", "false"))


def render(text):
    # Notes for people (such as where the agent's name comes from) stay out of the agent's prompt.
    text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.DOTALL)
    return (text.replace("{{OPERATING_MODEL}}", ROOT.as_posix())
                .replace("{{PYTHON}}", Path(sys.executable).as_posix()))


def owner_note():
    """What every agent must know about the owner of this machine, from .local/owner.md.

    That file stays outside git: the repository is public, and the note is personal. It is
    about the owner, never about a project, so it reaches the agents with their persona.
    """
    path = ROOT / ".local" / "owner.md"
    text = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    if not text:
        return ""
    return ("\n\n# The owner of this machine\n\n"
            "Private. It shapes how you talk to the owner. Never write it "
            "in a project, an issue, a pull request, a card or a commit.\n\n" + text + "\n")


def set_display_name(folder, shown):
    """Name shown in the app. The agent's identifier stays lowercase."""
    meta = folder / "profile.yaml"
    lines = meta.read_text(encoding="utf-8").splitlines() if meta.exists() else []
    lines = [line for line in lines if not line.startswith("display_name:")]
    if not any("hermes-bots" in line for line in lines):
        lines += ["ui_meta:", "  hermes-bots: {}"]
    lines.append(f"display_name: {shown}")
    meta.write_text("\n".join(lines) + "\n", encoding="utf-8")


def delegation_plugin_installed(name):
    """Whether the plugin the delegation routes need is already enabled in the agent."""
    listed = hermes("-p", name, "plugins", "list", "--json")
    if listed.returncode != 0:
        return False
    try:
        installed = json.loads(listed.stdout)
    except ValueError:
        return False
    return any(plugin.get("name") == DELEGATION_PLUGIN and plugin.get("status") == "enabled"
               for plugin in installed)


def install_delegation(name, delegation):
    """The routes the agent picks a subagent's model from: a named route per kind of task.

    Model routes need the official advanced-delegation plugin in the agent's profile. It is
    installed once, from the Hermes catalog; without network the step fails and says so.
    """
    if not delegation_plugin_installed(name):
        if step(f"{name}: delegation plugin", hermes("-p", name, "plugins", "install", DELEGATION_PLUGIN,
                                                     "--enable", "--yes-deps")):
            print(f"{name}: plugin {DELEGATION_PLUGIN} installed")
    backend = "model_map"
    step(f"{name}: delegation backend", hermes("-p", name, "config", "set", "delegation.backend", backend))
    step(f"{name}: delegation routes", hermes(
        "-p", name, "config", "set", f"delegation.backends.{backend}.options",
        json.dumps(delegation["options"])))
    step(f"{name}: delegation default", hermes(
        "-p", name, "config", "set", f"delegation.backends.{backend}.default", delegation["default"]))


def install_model(name, choice):
    """The agent's provider, model and effort, from .local/models.json."""
    step(f"{name}: model", hermes("-p", name, "config", "set", "model.default", choice["model"]))
    # Provider selection is per profile: without it a new session stops before its first turn.
    step(f"{name}: provider", hermes("-p", name, "config", "set", "model.provider", choice["provider"]))
    if choice.get("reasoning_effort"):
        step(f"{name}: effort", hermes("-p", name, "config", "set", "agent.reasoning_effort",
                                       choice["reasoning_effort"]))


def install_agent(agent, default, models):
    name = agent["name"]
    source = ROOT / "agents" / name
    folder = profile_dir(name)
    if folder is None:
        # No --clone: that would copy the owner's skills, memory and settings into the agent.
        if not step(f"{name}: create", hermes("profile", "create", name, "--no-alias")):
            return
        folder = profile_dir(name)
        print(f"{name}: created")
    if folder is None or not folder.is_dir():
        failures.append(f"{name}: could not find the agent's folder")
        return

    if default is not None and folder != default:
        isolate(name, folder, default)

    soul = folder / "SOUL.md"
    if soul.is_symlink():
        soul.unlink()
    soul.write_text(render((source / "persona.md").read_text(encoding="utf-8")) + owner_note(), encoding="utf-8")

    if models:
        install_model(name, model_for(agent, models))
    step(f"{name}: command blocks", hermes("-p", name, "config", "set", "approvals.deny", json.dumps(
        DENY + ([] if agent.get("changes_cloud") else DENY_CHANGE))))
    # A new agent is born with compression off: a long card would hit the context limit and stop.
    step(f"{name}: compression", hermes("-p", name, "config", "set", "compression.enabled", "true"))
    # Hermes asks a person before any write to AGENTS.md. A card has nobody to answer, and at
    # the birth of a project the question stops the work for a file that goes through a PR anyway:
    # only the agents marked in team.json write those files without asking.
    step(f"{name}: instruction files", hermes(
        "-p", name, "config", "set", "security.protected_instruction_files",
        "false" if agent.get("writes_instruction_files") else "true"))
    step(f"{name}: description", hermes("profile", "describe", name, "--text", agent["description"]))
    step(f"{name}: board tools", hermes("-p", name, "tools", "enable", "kanban"))
    if agent.get("delegates") and models and models.get("delegation"):
        install_delegation(name, models["delegation"])
    set_display_name(folder, agent["display"])

    avatar = source / "avatar.png"
    if avatar.is_file():
        assets = folder / "assets"
        assets.mkdir(exist_ok=True)
        for old in assets.glob("avatar.*"):
            old.unlink()
        shutil.copyfile(avatar, assets / "avatar.png")
    shown = model_for(agent, models) if models else None
    print(f"{name}: {agent['display']} | {agent['level']}"
          + (f" | {shown['model']} on {shown['provider']}" if shown else ""))


# ----------------------------------------------------------------------- skills

def team_skills():
    """The skills the team carries: (agent, skill name, folder), from agents/<name>/skills/<skill>/."""
    found = []
    for agent in team():
        root = ROOT / "agents" / agent["name"] / "skills"
        if root.is_dir():
            found += [(agent["name"], skill.name, skill) for skill in sorted(root.iterdir())
                      if (skill / "SKILL.md").is_file()]
    return found


def signature(folder):
    """One hash for a skill folder: every file, by its path inside the folder and its bytes."""
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        digest.update(path.relative_to(folder).as_posix().encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def put_skill(source, target, name=None):
    """Copy a skill folder over the target. With `name`, the copy answers to that name."""
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    if name:
        page = target / "SKILL.md"
        page.write_text(re.sub(r"^name: .*?$", f"name: {name}", page.read_text(encoding="utf-8"), count=1,
                               flags=re.MULTILINE), encoding="utf-8")


def install_skills(choices):
    """Deliver the team's skills to its agents without losing what an agent changed by itself.

    Absent: installed. Unchanged since the last delivery: updated. Changed by the agent: left as
    it is, unless the owner chose, for that skill, --replace or --keep-both. The hash of what
    was delivered is kept in the agent's profile, in DELIVERED.
    """
    for agent, skill, source in team_skills():
        folder = profile_dir(agent)
        if folder is None:
            failures.append(f"{agent}: could not find the agent's folder for the skill '{skill}'")
            continue
        record = folder / DELIVERED
        delivered = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else {}
        target = skills(folder).get(skill) or folder / "skills" / SKILLS_CATEGORY / skill
        new, label = signature(source), f"{agent}/{skill}"
        current = signature(target) if target.is_dir() else None
        choice = choices.get(label)
        if current is None:
            put_skill(source, target)
            said = "installed"
        elif current == new:
            said = "up to date"
        elif current == delivered.get(skill) or choice == "replace":
            put_skill(source, target)
            said = "updated" if current == delivered.get(skill) else "replaced the agent's version"
        elif choice == "keep-both":
            put_skill(source, folder / "skills" / SKILLS_CATEGORY / f"{skill}-team", name=f"{skill}-team")
            print(f"{label}: kept the agent's version and saved the team's as '{skill}-team'")
            continue
        else:
            print(f"{label}: changed by the agent, left as it is. Choose with --replace {label} "
                  f"or --keep-both {label}")
            continue
        delivered[skill] = new
        record.write_text(json.dumps(delivered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{label}: {said}")


def install_routine():
    home = profile_dir("default")
    if home is None:
        failures.append("routine: could not find the Hermes folder")
        return
    scripts = home / "scripts"
    scripts.mkdir(exist_ok=True)
    target = (ROOT / "tools" / "sync_merged.py").as_posix()
    (scripts / BRIDGE).write_text(
        "# Bridge to the operating model script. Generated by tools/install.py.\n"
        "import subprocess\n"
        "import sys\n"
        f'sys.exit(subprocess.call([sys.executable, r"{target}"]))\n', encoding="utf-8")
    # The guardian runs install from a session of his own: name the owner's Hermes (the default
    # profile), or a command without it lands in the agent's profile instead.
    if ROUTINE in hermes("-p", "default", "cron", "list").stdout:
        print("routine: already exists")
    elif step("routine: create", hermes("-p", "default", "cron", "create", "every 2m", "--name", ROUTINE,
                                        "--script", BRIDGE, "--no-agent", "--deliver", "local")):
        print("routine: created")


def parser():
    top = argparse.ArgumentParser(prog="install.py", description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("--skills", action="store_true", help="also install the team's skills")
    top.add_argument("--replace", action="append", default=[], metavar="AGENT/SKILL",
                     help="with --skills: replace the agent's changed version with the team's")
    top.add_argument("--keep-both", action="append", default=[], metavar="AGENT/SKILL",
                     help="with --skills: keep the agent's changed version and add the team's as <skill>-team")
    return top


def main():
    options = parser().parse_args()
    choices = {label: "replace" for label in options.replace}
    choices.update({label: "keep-both" for label in options.keep_both})
    known = {f"{agent}/{skill}" for agent, skill, _ in team_skills()}
    unknown = sorted(set(choices) - known)
    if unknown:
        print(f"no team skill named {', '.join(unknown)}; the team carries: {', '.join(sorted(known)) or 'none'}",
              file=sys.stderr)
        sys.exit(1)
    if choices and not options.skills:
        print("--replace and --keep-both choose for --skills: add --skills", file=sys.stderr)
        sys.exit(1)
    if hermes("--version").returncode != 0:
        print("the hermes command was not found: install Hermes first", file=sys.stderr)
        sys.exit(1)
    branch = off_main()
    if branch:
        print(f"this clone is on {branch}; nothing was installed. The agents read rules.md and run tools/ "
              "from this folder: install from main (git checkout main, then git pull --ff-only)", file=sys.stderr)
        sys.exit(1)
    default = profile_dir("default")
    models, problems = read_models()
    if problems:
        # A broken file must not leave some agents on one model and the rest on another.
        print(".local/models.json has problems; nothing was installed:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        sys.exit(1)
    if models is None:
        print("no .local/models.json: the agents' models are left as they are. "
              "Copy templates/models.example.json to .local/models.json to set them.")
    for agent in team():
        install_agent(agent, default, models)
    if options.skills:
        install_skills(choices)
    elif team_skills():
        print("team skills, not installed (run with --skills to install them): "
              + ", ".join(f"{agent}/{skill}" for agent, skill, _ in team_skills()))
    # The orchestrator builds the map: the board does not decompose a card by itself.
    step("board: automatic decomposition",
         hermes("-p", "default", "config", "set", "kanban.auto_decompose", "false"))
    # A card with no assignee never runs: the orchestrator holds the queue with one until the owner's ok.
    step("board: no default assignee", hermes("-p", "default", "config", "set", "kanban.default_assignee", ""))
    # Independent cards run together, within these limits.
    step("board: cards at a time", hermes("-p", "default", "config", "set", "kanban.max_in_progress",
                                          str(MAX_IN_PROGRESS)))
    step("board: cards per agent", hermes("-p", "default", "config", "set", "kanban.max_in_progress_per_profile",
                                          str(MAX_PER_AGENT)))
    install_routine()
    if failures:
        print("\nfailed:")
        for failure in failures:
            print(f"  {failure}")
        sys.exit(1)
    print("\ninstalled. Close and reopen the Hermes app to see the agents.")


if __name__ == "__main__":
    main()
