"""Fake programs for the tests: they imitate hermes, gh and the cloud tools.

The tests put two shims on the PATH, `hermes` and `gh`, that call this file.
That way the scripts in tools/ run for real, on any system, without Hermes
installed and without touching GitHub. The state lives in a JSON file
(FAKE_STATE). Only the commands the scripts use are imitated: a new command in
a script needs its imitation here.
"""

import json
import os
import sys
from pathlib import Path

STATE = Path(os.environ["FAKE_STATE"])

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


def save(state):
    STATE.write_text(json.dumps(state), encoding="utf-8")


def option(args, flag):
    return args[args.index(flag) + 1] if flag in args else None


def unknown(program, args):
    print(f"{program}: command not imitated: {' '.join(args)}", file=sys.stderr)
    return 2


def hermes(args, state):
    home = Path(state["home"])
    profile = "default"
    if args[:1] == ["-p"]:
        profile, args = args[1], args[2:]
    if args == ["--version"]:
        print("Fake Hermes")
        return 0
    if args[:2] == ["profile", "show"]:
        folder = home if args[2] == "default" else home / "profiles" / args[2]
        if not folder.is_dir():
            print(f"profile '{args[2]}' does not exist", file=sys.stderr)
            return 1
        print(f"Profile: {args[2]}\nPath:    {folder}")
        return 0
    if args[:2] == ["profile", "create"]:
        (home / "profiles" / args[2]).mkdir(parents=True)
        state.setdefault("created", []).append(args[2:])
        save(state)
        return 0
    if args[:2] == ["profile", "describe"]:
        text = option(args, "--text")
        (home / "profiles" / args[2] / "profile.yaml").write_text(
            f"description: '{text}'\ndescription_auto: false\n", encoding="utf-8")
        return 0
    if args[:2] == ["config", "set"]:
        state["config"].setdefault(profile, {})[args[2]] = args[3]
        save(state)
        return 0
    if args[:2] == ["tools", "enable"]:
        state["tools"].append([profile, args[2]])
        save(state)
        return 0
    if args[:2] == ["cron", "list"]:
        for job in state["cron"]:
            print(f"    Name:      {job['name']}")
        return 0
    if args[:2] == ["cron", "create"]:
        state["cron"].append({"schedule": args[2], "name": option(args, "--name"),
                              "script": option(args, "--script")})
        save(state)
        return 0
    if args[:4] == ["kanban", "boards", "list", "--json"]:
        print(json.dumps([{"slug": slug} for slug in state["cards"]]))
        return 0
    if args[:2] == ["kanban", "--board"]:
        cards, rest = state["cards"].get(args[2], {}), args[3:]
        if rest[:1] == ["list"]:
            print(json.dumps([{"id": k} for k, card in cards.items() if card["status"] == "blocked"]))
            return 0
        if rest[:1] == ["show"]:
            reason = cards[rest[1]]["reason"]
            print(json.dumps({"events": [{"kind": "blocked", "payload": {"reason": reason}}]}))
            return 0
        if rest[:1] == ["complete"]:
            cards[rest[1]]["status"] = "done"
            save(state)
            return 0
    return unknown("hermes", args)


def gh(args, state):
    if args == ["--version"]:
        print("Fake gh")
        return 0
    if args[:2] == ["pr", "view"]:
        pr = state["prs"].get(args[2])
        if pr is None:
            print("no pull requests found", file=sys.stderr)
            return 1
        if "--jq" in args:
            print(pr["state"])
        else:
            print(json.dumps({"state": pr["state"], "baseRefName": pr["base"], "headRefName": pr["head"]}))
        return 0
    if args[:2] == ["pr", "merge"]:
        state["prs"][args[2]]["state"] = "MERGED"
        save(state)
        return 0
    return unknown("gh", args)


def cloud(program):
    """A cloud tool that prints the account it is logged into, whatever the question."""
    def answer(args, state):
        account = state.get("cloud", {}).get(program)
        if account is None:
            print("not logged in", file=sys.stderr)
            return 1
        print(account)
        return 0
    return answer


if __name__ == "__main__":
    current = json.loads(STATE.read_text(encoding="utf-8"))
    program, arguments = sys.argv[1], sys.argv[2:]
    programs = {"hermes": hermes, "gh": gh, "aws": cloud("aws"), "az": cloud("az"), "gcloud": cloud("gcloud")}
    sys.exit(programs[program](arguments, current))
