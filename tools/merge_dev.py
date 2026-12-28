#!/usr/bin/env python3
"""Merge into dev a PR approved in review. Only the review agent uses it.

Usage:
  python tools/merge_dev.py PR_URL

Checks that the PR is open and that it targets the team branch (dev, or the
one the project declares), merges it (squash), deletes the PR branch on the
remote and confirms on the host that the merge landed. Works on every host
tools/host.py knows. Refuses any PR with another target: main belongs to the owner.
Exit 0: merged and confirmed. Exit 1: refused, with the reason.
"""

import os
import sys
import time
from pathlib import Path

import host
import project
from common import team

DEFAULT_BRANCH = "dev"
WAIT_SECONDS = (0, 2, 4, 8, 16)  # Azure DevOps completes a pull request a moment after accepting the request.


def refuse(reason):
    print(f"refused: {reason}", file=sys.stderr)
    sys.exit(1)


def team_branch():
    """The team branch the project declares, when run from the project folder. Never an owner-only name."""
    values = project.declared(Path.cwd()) or {}
    branch = values.get("Team branch") or DEFAULT_BRANCH
    if branch.lower() in project.OWNER_ONLY or branch == values.get("Owner branch"):
        refuse(f"'{branch}' cannot be the team branch")
    return branch


def view(url):
    try:
        return host.pr_view(url)
    except host.HostError as error:
        refuse(f"could not read the PR: {error}")


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if sys.argv[1:] in (["-h"], ["--help"]) else 1)
    url = sys.argv[1]
    if not host.PR_URL.fullmatch(url):
        refuse("pass the full PR URL")
    reviewers = [a["name"] for a in team() if a.get("merges_dev")]
    profile = os.environ.get("HERMES_PROFILE", "")
    if profile not in reviewers:
        refuse(f"only the review agent ({', '.join(reviewers)}) merges into the team branch; "
               f"this agent is '{profile or 'unknown'}'")

    branch, info = team_branch(), view(url)
    if info["base"] != branch:
        refuse(f"the PR targets '{info['base']}': this script only merges into {branch}")
    if info["state"] != host.OPEN:
        refuse(f"the PR is not open: {info['state']}")

    try:
        host.pr_merge(url)
    except host.HostError as error:
        refuse(f"the merge failed: {error}")
    for seconds in WAIT_SECONDS:
        time.sleep(seconds)
        after = view(url)
        if after["state"] == host.MERGED:
            print(f"merged into {branch} and confirmed: {url} (branch {info['head']} deleted on the remote)")
            return
    refuse("the host does not confirm the merge" + (f" ({after['detail']})" if after.get("detail") else "")
           + ": a branch policy may be holding the pull request")


if __name__ == "__main__":
    main()
