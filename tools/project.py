#!/usr/bin/env python3
"""Read what a project declares about itself and check it against the machine.

Usage:
  python tools/project.py check [FOLDER]           the repository and the commit identity
  python tools/project.py check --cloud [FOLDER]   also the cloud account logged in
  python tools/project.py show [FOLDER]            print the declared values as JSON

The team carries no knowledge of any project. Everything specific to one lives
in the section "Hermes Agent Team" of the AGENTS.md at the root of that
project: one line per value, written as "- Name: value". This script reads the
section and compares it with what is real in the folder: the origin remote,
the git commit e-mail and, with --cloud, the account the cloud tool is logged
into. FOLDER defaults to the current folder; a worktree of the project works.
Exit 0: declared and real agree. Exit 1: the differences, listed on screen.
"""

import json
import re
import sys
from pathlib import Path

from common import run

SECTION = "Hermes Agent Team"
REQUIRED = ("Repository host", "Repository", "Tasks", "Team branch", "Owner branch", "Commit identity", "Cloud")
# Repository host -> the domains its remotes use, and the task system that goes with it.
HOSTS = {
    "github": {"domains": ("github.com",), "tasks": "github-issues"},
    "azure-devops": {"domains": ("dev.azure.com", "visualstudio.com"), "tasks": "azure-boards"},
}
# The hosts the team's scripts and personas can work on today.
SUPPORTED = ("github",)
# Cloud -> the command that prints the account the tool on this machine is logged into.
CLOUDS = {
    "aws": ("aws", "sts", "get-caller-identity", "--query", "Account", "--output", "text"),
    "azure": ("az", "account", "show", "--query", "id", "--output", "tsv"),
    "gcp": ("gcloud", "config", "get-value", "project"),
}


def declared(folder):
    """The values of the section, or None when the file or the section is missing."""
    path = Path(folder) / "AGENTS.md"
    if not path.is_file():
        return None
    found = re.search(rf"^## {SECTION}[ \t]*\n(.*?)(?=^## |\Z)",
                      path.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    if not found:
        return None
    lines = re.findall(r"^- ([A-Za-z ]+?):[ \t]*(.*?)[ \t]*$", found.group(1), re.MULTILINE)
    return {name.strip(): value.strip("` ") for name, value in lines}


def address(url):
    """A repository address reduced to host/path, so two spellings of one repository compare equal."""
    url = url.strip().lower()
    url = re.sub(r"^[a-z+]+://", "", url)          # https://
    url = re.sub(r"^[^/@]*@", "", url)             # user or token before the host
    url = re.sub(r"^([^/:]+):(?!\d+/)", r"\1/", url)  # git@host:owner/repo
    url = re.sub(r"\.git$", "", url.rstrip("/"))
    return url


def git(folder, *args):
    out = run("git", *args, cwd=str(folder))
    return out.stdout.strip() if out.returncode == 0 else ""


def check(folder, cloud):
    values = declared(folder)
    if values is None:
        return [f'the project\'s AGENTS.md has no section "{SECTION}"']
    findings = []
    for name in REQUIRED:
        value = values.get(name, "")
        if not value or value.startswith("<"):
            findings.append(f"'{name}' is not filled in")
    if findings:
        return findings

    host = values["Repository host"].lower()
    if host not in HOSTS:
        return [f"repository host '{host}' is unknown: use one of {', '.join(sorted(HOSTS))}"]
    if host not in SUPPORTED:
        findings.append(f"the team has no tools for the repository host '{host}' yet")
    if values["Tasks"].lower() != HOSTS[host]["tasks"]:
        findings.append(f"tasks '{values['Tasks']}' do not go with the host '{host}': "
                        f"expected '{HOSTS[host]['tasks']}'")

    wanted, origin = address(values["Repository"]), git(folder, "remote", "get-url", "origin")
    if not any(domain in wanted.split("/")[0] for domain in HOSTS[host]["domains"]):
        findings.append(f"the repository address is not on the host '{host}'")
    if not origin:
        findings.append("this folder has no origin remote")
    elif address(origin) != wanted:
        findings.append(f"the origin remote is '{address(origin)}', and the project declares '{wanted}'")

    identity = re.search(r"<([^<>\s]+@[^<>\s]+)>", values["Commit identity"])
    email = git(folder, "config", "user.email")
    if not identity:
        findings.append("'Commit identity' must be written as: Name <e-mail>")
    elif email.lower() != identity.group(1).lower():
        findings.append(f"git commits here as '{email or 'nobody'}', and the project declares '{identity.group(1)}'")

    provider = values["Cloud"].lower()
    if provider != "none":
        account = values.get("Cloud account", "")
        if provider not in CLOUDS:
            findings.append(f"cloud '{provider}' is unknown: use none or one of {', '.join(sorted(CLOUDS))}")
        elif not account or account.startswith("<"):
            findings.append("'Cloud account' is not filled in")
        elif cloud:
            logged = run(*CLOUDS[provider])
            if logged.returncode != 0:
                findings.append(f"could not read the {provider} account logged in on this machine")
            elif logged.stdout.strip().lower() != account.lower():
                findings.append(f"the {provider} tool is logged into '{logged.stdout.strip()}', "
                                f"and the project declares '{account}'")
    elif cloud:
        findings.append("the project declares no cloud: nothing may be done on one")
    return findings


def main():
    args = sys.argv[1:]
    cloud = "--cloud" in args
    args = [a for a in args if a != "--cloud"]
    if not args or args[0] not in ("check", "show") or len(args) > 2:
        print(__doc__)
        sys.exit(0 if args[:1] in (["-h"], ["--help"]) else 1)
    folder = Path(args[1]) if len(args) == 2 else Path.cwd()
    if args[0] == "show":
        values = declared(folder)
        if values is None:
            print(f'the project\'s AGENTS.md has no section "{SECTION}"', file=sys.stderr)
            sys.exit(1)
        print(json.dumps(values, indent=2, ensure_ascii=False))
        return
    findings = check(folder, cloud)
    if findings:
        for finding in findings:
            print(finding)
        print("project: declared and real do not agree")
        sys.exit(1)
    print("project: ok")


if __name__ == "__main__":
    main()
