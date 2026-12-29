#!/usr/bin/env python3
"""Complete the delivery cards whose PR the owner has already merged.

Usage:
  python tools/sync_merged.py                check every board
  python tools/sync_merged.py BOARD          check one board
  python tools/sync_merged.py --dry-run      only show what it would do

The delivery agent leaves the card blocked with the reason
"Delivery validated. Waiting for the owner's merge: <PR link>". The merge is
the owner's act, done wherever the owner likes. This script reads the blocked
cards, asks the repository host for the state of each one's PR and completes the card once
the merge is done. It never merges. On a host that keeps the tasks of a merged PR
open (Azure DevOps), it also closes the tasks linked to that PR.

The routine created by install.py runs this script every 2 minutes. It prints
only when something happened, so the routine stays silent the rest of the time.
Exit 0: checked. Exit 1: a step failed.
"""

import json
import re
import sys

import host
from common import hermes

WAITING = re.compile(r"Waiting for the owner's merge", re.IGNORECASE)


def boards():
    """Board slugs, read from the Hermes listing."""
    listed = hermes("kanban", "boards", "list", "--json")
    if listed.returncode != 0:
        return []
    return [board["slug"] for board in json.loads(listed.stdout or "[]")]


def kanban(board, *args):
    return hermes("kanban", "--board", board, *args)


def block_reason(board, task_id):
    """Reason of the card's most recent block, or an empty string."""
    shown = kanban(board, "show", task_id, "--json")
    if shown.returncode != 0:
        return ""
    blocked = [e for e in json.loads(shown.stdout).get("events", []) if e.get("kind") == "blocked"]
    if not blocked:
        return ""
    payload = blocked[-1].get("payload") or {}
    return str(payload.get("reason", "")) if isinstance(payload, dict) else str(payload)


def sync(board, dry_run):
    listed = kanban(board, "list", "--status", "blocked", "--json")
    if listed.returncode != 0:
        print(f"[{board}] failed to read the board: {listed.stderr.strip()}")
        return False
    tasks = json.loads(listed.stdout or "[]")
    tasks = tasks.get("tasks", tasks) if isinstance(tasks, dict) else tasks
    ok = True
    for task in tasks:
        task_id = task["id"]
        reason = block_reason(board, task_id)
        if not WAITING.search(reason):
            continue
        found = host.PR_URL.search(reason)
        if not found:
            print(f"[{board}] {task_id}: waiting for the merge, but the reason has no PR link")
            ok = False
            continue
        url = found.group(0)
        try:
            state = host.pr_view(url)["state"]
        except host.HostError as error:
            print(f"[{board}] {task_id}: could not read {url}: {error}")
            ok = False
            continue
        if state != host.MERGED:
            if dry_run:
                print(f"[{board}] {task_id}: waiting for the owner's merge ({url})")
            continue
        if dry_run:
            print(f"[{board}] {task_id}: merged at {url}; would close its linked tasks and complete the card")
            continue
        try:
            closed = host.pr_close_linked(url)
        except host.HostError as error:
            print(f"[{board}] {task_id}: merged, but its linked tasks did not close: {error}. "
                  f"Close them by hand.")
            closed, ok = [], False
        done = kanban(board, "complete", task_id, "--summary", f"Merged by the owner: {url}")
        if done.returncode != 0:
            print(f"[{board}] {task_id}: merged, but the card did not complete: "
                  f"{(done.stderr or done.stdout).strip()}")
            ok = False
            continue
        print(f"[{board}] {task_id}: merged at {url}; card completed"
              + (f"; closed {', '.join('#' + n for n in closed)}" if closed else ""))
    return ok


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry_run = "--dry-run" in sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if len(args) > 1:
        print(__doc__)
        sys.exit(1)
    results = [sync(board, dry_run) for board in (args or boards())]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
