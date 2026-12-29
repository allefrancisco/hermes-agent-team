#!/usr/bin/env python3
"""The team's one door to the repository host: issues, comments and pull requests.

Usage (run it from the project folder, or from a worktree of it):
  python tools/repo.py issue-create --title T --body-file FILE
  python tools/repo.py issue-comment NUMBER --body-file FILE
  python tools/repo.py issue-view NUMBER
  python tools/repo.py issue-list
  python tools/repo.py pr-create --base BRANCH --title T --body-file FILE [--head BRANCH] [--closes N ...]
  python tools/repo.py pr-view PR_LINK
  python tools/repo.py pr-comment PR_LINK --body-file FILE

The same commands work on every host the team supports. The host is the one
the project declares in the section "Hermes Agent Team" of its AGENTS.md, and
nothing runs unless that section agrees with the folder (tools/project.py).
On Azure DevOps an issue is a work item, and --closes links the work items to
the pull request. A short text may go in --body TEXT instead of --body-file.
pr-view prints the state, the branches, the title, the description and the
comments: what the author claims is read there.
It never merges: the merge into the team branch is tools/merge_dev.py, and the
merge into the owner branch belongs to the owner.
Exit 0: done, with the link or the number printed. Exit 1: refused, with the reason.
"""

import argparse
import json
import sys
from pathlib import Path

import host
import project
from common import run


def stop(reason):
    print(f"refused: {reason}", file=sys.stderr)
    sys.exit(1)


def body_of(args):
    if args.body_file:
        path = Path(args.body_file)
        if not path.is_file():
            stop(f"the file '{args.body_file}' does not exist")
        return path.read_text(encoding="utf-8")
    if args.body:
        return args.body
    stop("give the text with --body-file FILE or --body TEXT")


def parser():
    top = argparse.ArgumentParser(prog="repo.py", description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = top.add_subparsers(dest="command", required=True)

    def command(name, *, number=False, link=False, text=False):
        sub = commands.add_parser(name)
        if number:
            sub.add_argument("number", type=int)
        if link:
            sub.add_argument("link")
        if text:
            sub.add_argument("--body-file")
            sub.add_argument("--body")
        return sub

    command("issue-create", text=True).add_argument("--title", required=True)
    command("issue-comment", number=True, text=True)
    command("issue-view", number=True)
    command("issue-list")
    create = command("pr-create", text=True)
    create.add_argument("--base", required=True)
    create.add_argument("--head")
    create.add_argument("--title", required=True)
    create.add_argument("--closes", nargs="*", default=[], type=int, action="extend")  # a repeated --closes adds, it does not replace
    command("pr-view", link=True)
    command("pr-comment", link=True, text=True)
    return top


def main():
    args = parser().parse_args()
    folder = Path.cwd()
    findings = project.check(folder, cloud=False)
    if findings:
        stop("the project does not declare what is real here: " + "; ".join(findings))
    values = project.declared(folder)
    where = host.locate(values["Repository"])
    if hasattr(args, "link") and host.repository_of(args.link) != host.address(values["Repository"]):
        stop("that pull request is not in the repository this project declares")

    if args.command == "issue-create":
        number, link = host.issue_create(where, args.title, body_of(args), values.get("Work item type") or "Task")
        print(f"#{number} {link}")
    elif args.command == "issue-comment":
        host.issue_comment(where, args.number, body_of(args))
        print(f"commented on #{args.number}")
    elif args.command == "issue-view":
        print(json.dumps(host.issue_view(where, args.number), indent=2, ensure_ascii=False))
    elif args.command == "issue-list":
        print(json.dumps(host.issue_list(where), indent=2, ensure_ascii=False))
    elif args.command == "pr-create":
        head = args.head or run("git", "branch", "--show-current", cwd=str(folder)).stdout.strip()
        if not head:
            stop("could not read the current branch: pass --head")
        if head == args.base:
            stop(f"the pull request would go from '{head}' into itself")
        print(host.pr_create(where, args.base, head, args.title, body_of(args), [str(n) for n in args.closes]))
    elif args.command == "pr-view":
        print(json.dumps(host.pr_view(args.link, full=True), indent=2, ensure_ascii=False))
    elif args.command == "pr-comment":
        host.pr_comment(args.link, body_of(args))
        print("commented on the pull request")


if __name__ == "__main__":
    try:
        main()
    except host.HostError as error:
        stop(str(error))
