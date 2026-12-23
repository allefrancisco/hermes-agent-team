#!/usr/bin/env python3
"""Merge into dev a PR approved in review. Only the review agent uses it.

Usage:
  python tools/merge_dev.py PR_URL

Checks that the PR is open and that it targets the dev branch, merges it
(squash), deletes the PR branch on the remote and confirms on GitHub that the
merge landed. Refuses any PR with another target: main belongs to the owner.
Exit 0: merged and confirmed. Exit 1: refused, with the reason.
"""

import json
import os
import re
import sys

from common import gh, team

TEAM_BRANCH = "dev"
PR_URL = re.compile(r"^https://github\.com/[^\s/]+/[^\s/]+/pull/\d+$")


def refuse(reason):
    print(f"refused: {reason}", file=sys.stderr)
    sys.exit(1)


def pr_info(url):
    out = gh("pr", "view", url, "--json", "state,baseRefName,headRefName")
    if out.returncode != 0:
        refuse(f"could not read the PR: {(out.stderr or out.stdout).strip()}")
    return json.loads(out.stdout)


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if sys.argv[1:] in (["-h"], ["--help"]) else 1)
    url = sys.argv[1]
    if not PR_URL.match(url):
        refuse("pass the full PR URL")
    reviewers = [a["name"] for a in team() if a.get("merges_dev")]
    profile = os.environ.get("HERMES_PROFILE", "")
    if profile not in reviewers:
        refuse(f"only the review agent ({', '.join(reviewers)}) merges into {TEAM_BRANCH}; "
               f"this agent is '{profile or 'unknown'}'")

    info = pr_info(url)
    if info["baseRefName"] != TEAM_BRANCH:
        refuse(f"the PR targets '{info['baseRefName']}': this script only merges into {TEAM_BRANCH}")
    if info["state"] != "OPEN":
        refuse(f"the PR is not open: {info['state']}")

    merged = gh("pr", "merge", url, "--squash", "--delete-branch")
    if merged.returncode != 0:
        refuse(f"the merge failed: {(merged.stderr or merged.stdout).strip()}")
    if pr_info(url)["state"] != "MERGED":
        refuse("GitHub does not confirm the merge")
    print(f"merged into {TEAM_BRANCH} and confirmed: {url} (branch {info['headRefName']} deleted on the remote)")


if __name__ == "__main__":
    main()
