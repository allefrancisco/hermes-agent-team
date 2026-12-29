#!/usr/bin/env python3
"""Check this folder before a commit or after a clone.

Usage:
  python tools/doctor.py

Checks the team (agents/team.json — each agent's level and who delegates —, each
agent's persona, icon and the skills the team carries), the models file of this machine (.local/models.json,
when there is one) and the example in templates/, and the portability rules,
which hold for Windows, Linux and macOS:
  - no file carries a machine path, a private name or "~/";
  - no shell script: a script is Python, standard library only;
  - no script calls the shell or builds a command with a fixed Python name;
  - file names have no space, no accent and no duplicate that differs only in case;
  - every text file is UTF-8.
The proof that the scripts run on the three systems is the tests/ folder,
which continuous integration runs on every PR to main. Only the rules that can be
checked by reading the files live here.
It also reads the message of every commit not pushed yet, for a private name or
a machine path. Where the team is installed on this machine, it also checks that no agent
holds a skill or a memory of the owner's own Hermes, nor shares its memory service.
Exit 0: all good. Exit 1: there are findings, listed on screen.
"""

import ast
import json
import py_compile
import re
import sys

from common import LEVELS, ROOT, copied_memory, copied_skills, model_findings, profile_dir, read_models, run, team

KNOWN_MARKS = {"{{OPERATING_MODEL}}", "{{PYTHON}}"}
MACHINE_PATH = re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\", re.IGNORECASE)
HOME_SHORTHAND = re.compile(r"(^|[\s`\"'(])~/")
FIXED_PYTHON = re.compile(r"(^|[\s`\"'(])python3? +[\w./{-]+\.py")
SHELL_SCRIPT = {".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9._/-]+$")
TEXT = {".md", ".py", ".json", ".txt", ".yml", ".yaml", ""}
LOCAL_MODULES = {"common", "fake_cli", "host", "project"}
# Documents that teach a command to a person may write "python tools/x.py".
HUMAN_DOCS = {"README.md", "AGENTS.md"}
findings = []


def repo_files():
    listed = run("git", "ls-files", "--cached", "--others", "--exclude-standard", cwd=str(ROOT))
    names = listed.stdout.splitlines() if listed.returncode == 0 else []
    return [ROOT / n for n in names if (ROOT / n).is_file()]


def private_names():
    """Private names known to this machine, one per line, in .local/names.txt (outside git)."""
    path = ROOT / ".local" / "names.txt"
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def check_models():
    """The model of each level is personal and stays outside git; the example shows the format."""
    names = [agent["name"] for agent in team()]
    example = ROOT / "templates" / "models.example.json"
    try:
        found = model_findings(json.loads(example.read_text(encoding="utf-8")), names)
    except (OSError, ValueError) as error:
        found = [str(error)]
    findings.extend(f"templates/models.example.json: {problem}" for problem in found)
    _, found = read_models()
    findings.extend(f".local/models.json: {problem}" for problem in found)


def check_team():
    for agent in team():
        folder = ROOT / "agents" / agent["name"]
        for key in ("name", "display", "level", "description"):
            if not agent.get(key):
                findings.append(f"team.json: {agent.get('name', '?')} has no '{key}'")
        if agent.get("level") and agent["level"] not in LEVELS:
            findings.append(f"team.json: {agent['name']} level '{agent['level']}' is not one of {', '.join(LEVELS)}")
        for key in ("model", "provider", "delegation"):
            if key in agent:
                findings.append(f"team.json: {agent['name']} names '{key}'; it belongs in .local/models.json")
        if not re.match(r"^[a-z][a-z0-9]*$", agent["name"]):
            findings.append(f"team.json: '{agent['name']}' must be lowercase letters and digits only")
        if not (folder / "persona.md").is_file():
            findings.append(f"{agent['name']}: persona.md is missing")
            continue
        if not (folder / "avatar.png").is_file():
            findings.append(f"{agent['name']}: avatar.png is missing")
        marks = set(re.findall(r"\{\{[A-Z_]+\}\}", (folder / "persona.md").read_text(encoding="utf-8")))
        for mark in sorted(marks - KNOWN_MARKS):
            findings.append(f"{agent['name']}: unknown mark {mark} in the persona")
    if sum(1 for a in team() if a.get("merges_dev")) != 1:
        findings.append("team.json: exactly one agent must have merges_dev")
    if sum(1 for a in team() if a.get("delegates")) != 1:
        findings.append("team.json: exactly one agent must have delegates")


def check_skills():
    """The skills the team carries: one folder per skill, with a SKILL.md that names it."""
    for agent in team():
        root = ROOT / "agents" / agent["name"] / "skills"
        if not root.is_dir():
            continue
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            where = f"agents/{agent['name']}/skills/{folder.name}"
            page = folder / "SKILL.md"
            if not page.is_file():
                findings.append(f"{where}: SKILL.md is missing")
                continue
            text = page.read_text(encoding="utf-8").replace("\r\n", "\n")  # a Windows checkout may add \r
            head = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
            fields = dict(re.findall(r"^(\w+): *(.+)$", head.group(1), re.MULTILINE)) if head else {}
            if fields.get("name") != folder.name:
                findings.append(f"{where}: the 'name' in SKILL.md must be '{folder.name}'")
            if not fields.get("description"):
                findings.append(f"{where}: SKILL.md has no 'description'")
            if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", folder.name):
                findings.append(f"{where}: a skill name is lowercase words joined by '-'")


def check_python(rel, path):
    try:
        py_compile.compile(str(path), doraise=True)
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (py_compile.PyCompileError, SyntaxError) as error:
        findings.append(f"{rel}: syntax error: {error}")
        return
    stdlib = getattr(sys, "stdlib_module_names", None)
    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules = [node.module or ""]
        for module in modules:
            top = module.split(".")[0]
            if stdlib is not None and top not in stdlib and top not in LOCAL_MODULES:
                findings.append(f"{rel}:{node.lineno}: imports '{top}', which is not in the standard library")
        if isinstance(node, ast.keyword) and node.arg == "shell" and getattr(node.value, "value", None) is True:
            findings.append(f"{rel}:{node.value.lineno}: calls the shell (shell=True)")
        if isinstance(node, ast.Attribute) and node.attr in ("system", "popen") \
                and getattr(node.value, "id", "") == "os":
            findings.append(f"{rel}:{node.lineno}: calls the shell (os.{node.attr})")


def check_files():
    names = private_names()
    files = repo_files()
    seen = {}
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        if not SAFE_NAME.match(rel):
            findings.append(f"{rel}: file name with a space, an accent or a symbol")
        if rel.lower() in seen:
            findings.append(f"{rel}: differs only in case from {seen[rel.lower()]}")
        seen[rel.lower()] = rel
        if path.suffix.lower() in SHELL_SCRIPT:
            findings.append(f"{rel}: shell script; write it in Python")
        if path.suffix == ".py":
            check_python(rel, path)
        if path.suffix not in TEXT:
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            findings.append(f"{rel}: not UTF-8")
            continue
        if rel == "tools/doctor.py":
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if MACHINE_PATH.search(line):
                findings.append(f"{rel}:{number}: machine path")
            if HOME_SHORTHAND.search(line):
                findings.append(f"{rel}:{number}: uses '~/', which does not work on every system")
            if rel not in HUMAN_DOCS and path.suffix == ".md" and FIXED_PYTHON.search(line):
                findings.append(f"{rel}:{number}: command with a fixed Python name; use the {{{{PYTHON}}}} mark")
            for name in names:
                if name.lower() in line.lower():
                    findings.append(f"{rel}:{number}: private name '{name}'")
    if not any(f.relative_to(ROOT).as_posix().startswith(".github/workflows/") for f in files):
        findings.append("continuous integration is missing in .github/workflows/")


def memory_service(folder):
    """The external memory service named in the agent's settings, or an empty string."""
    config = folder / "config.yaml"
    if not config.is_file():
        return ""
    block = re.search(r"^memory:\n((?:[ \t]+.*\n?)*)", config.read_text(encoding="utf-8"), re.MULTILINE)
    found = re.search(r"^[ \t]+provider:[ \t]*(.*)$", block.group(1), re.MULTILINE) if block else None
    return found.group(1).strip().strip("'\"") if found else ""


def check_messages():
    """The message of every commit not pushed yet: it is public the moment it is pushed."""
    listed = run("git", "log", "@{upstream}..HEAD", "--format=%h %B", cwd=str(ROOT))
    if listed.returncode != 0:  # not a repository, or a branch that follows no remote one
        return
    names = private_names()
    for line in listed.stdout.splitlines():
        if MACHINE_PATH.search(line):
            findings.append("commit message not pushed yet: machine path")
        for name in names:
            if name.lower() in line.lower():
                findings.append(f"commit message not pushed yet: private name '{name}'")


def check_installed():
    """Where the team is installed: nothing of the owner's own Hermes lives in an agent."""
    default = profile_dir("default")
    if default is None:
        return
    for agent in team():
        folder = profile_dir(agent["name"])
        if folder is None or folder == default:
            continue
        for skill in sorted(copied_skills(folder, default)):
            findings.append(f"{agent['name']}: holds the owner's skill '{skill}'; run install.py")
        for path in copied_memory(folder, default):
            findings.append(f"{agent['name']}: holds a copy of the owner's {path.name}; run install.py")
        service = memory_service(folder)
        if service:
            findings.append(f"{agent['name']}: shares the memory service '{service}'; run install.py")


def main():
    if len(sys.argv) > 1:
        print(__doc__)
        sys.exit(0 if sys.argv[1] in ("-h", "--help") else 1)
    check_team()
    check_models()
    check_skills()
    check_files()
    check_messages()
    check_installed()
    for program in ("hermes", "git"):
        if run(program, "--version").returncode != 0:
            print(f"warning: the program '{program}' was not found on this machine")
    if all(run(program, "--version").returncode != 0 for program in ("gh", "az")):
        print("warning: neither 'gh' (GitHub) nor 'az' (Azure DevOps) was found on this machine")
    if findings:
        for finding in findings:
            print(finding)
        print("doctor: there are findings")
        sys.exit(1)
    print("doctor: ok")


if __name__ == "__main__":
    main()
