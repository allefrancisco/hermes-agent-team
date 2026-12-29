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
from urllib.parse import quote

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
    # An agent's own session runs with HERMES_HOME on its profile folder: that is the active one.
    active = os.environ.get("HERMES_HOME", "")
    if os.path.join("profiles", "") in active:
        profile = Path(active).name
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
    if args[:2] == ["plugins", "list"]:
        installed = state.setdefault("plugins", {}).get(profile, [])
        if "--json" in args:
            print(json.dumps([{"name": name, "status": "enabled"} for name in installed]))
        else:
            for name in installed:
                print(name)
        return 0
    if args[:2] == ["plugins", "install"]:
        installed = state.setdefault("plugins", {}).setdefault(profile, [])
        if args[2] not in installed:
            installed.append(args[2])
        (home / "profiles" / profile / "plugins" / args[2]).mkdir(parents=True, exist_ok=True)
        save(state)
        print(f"installed {args[2]}")
        return 0
    if args[:2] == ["cron", "list"]:
        for job in state["cron"]:
            if job.get("profile", "default") == profile:
                print(f"    Name:      {job['name']}")
        return 0
    if args[:2] == ["cron", "create"]:
        folder = home if profile == "default" else home / "profiles" / profile
        script = folder / "scripts" / option(args, "--script")
        if not script.is_file():  # the real hermes refuses a job whose script is not there
            print(f"Failed to create job: Script file not found: {script}", file=sys.stderr)
            return 1
        state["cron"].append({"schedule": args[2], "name": option(args, "--name"),
                              "script": option(args, "--script"), "profile": profile})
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
            shown = {"state": pr["state"], "baseRefName": pr["base"], "headRefName": pr["head"],
                     "title": pr.get("title", "")}
            if "body" in option(args, "--json"):
                shown.update(body=pr.get("body", ""), comments=[{"body": c} for c in pr.get("comments", [])])
            print(json.dumps(shown))
        return 0
    issues = state.setdefault("issues", {})
    if args[:2] == ["pr", "create"]:
        url = f"https://github.com/{option(args, '--repo')}/pull/{len(state['prs']) + 1}"
        state["prs"][url] = {"state": "OPEN", "base": option(args, "--base"), "head": option(args, "--head"),
                             "title": option(args, "--title"),
                             "body": Path(option(args, "--body-file")).read_text(encoding="utf-8")}
        save(state)
        print(url)
        return 0
    if args[:2] == ["pr", "comment"]:
        state["prs"][args[2]].setdefault("comments", []).append(
            Path(option(args, "--body-file")).read_text(encoding="utf-8"))
        save(state)
        return 0
    if args[:2] == ["issue", "create"]:
        number = str(len(issues) + 1)
        issues[number] = {"title": option(args, "--title"), "state": "OPEN", "comments": [],
                          "body": Path(option(args, "--body-file")).read_text(encoding="utf-8")}
        save(state)
        print(f"https://github.com/{option(args, '--repo')}/issues/{number}")
        return 0
    if args[:2] == ["issue", "comment"]:
        issues[args[2]]["comments"].append(Path(option(args, "--body-file")).read_text(encoding="utf-8"))
        save(state)
        return 0
    if args[:2] == ["issue", "edit"]:
        if option(args, "--title"):
            issues[args[2]]["title"] = option(args, "--title")
        if option(args, "--body-file"):
            issues[args[2]]["body"] = Path(option(args, "--body-file")).read_text(encoding="utf-8")
        save(state)
        return 0
    if args[:2] in (["issue", "close"], ["issue", "reopen"]):
        issues[args[2]]["state"] = "CLOSED" if args[1] == "close" else "OPEN"
        save(state)
        return 0
    if args[:2] == ["issue", "delete"]:
        if "--yes" not in args:
            print("gh would ask a person here", file=sys.stderr)
            return 1
        del issues[args[2]]
        save(state)
        return 0
    if args[:2] == ["issue", "view"]:
        issue = issues[args[2]]
        print(json.dumps({"number": int(args[2]), "title": issue["title"], "state": issue["state"],
                          "body": issue["body"], "comments": [{"body": text} for text in issue["comments"]]}))
        return 0
    if args[:2] == ["issue", "list"]:
        print(json.dumps([{"number": int(n), "title": i["title"], "state": i["state"]} for n, i in issues.items()
                          if option(args, "--state") != "open" or i["state"] == "OPEN"]))
        return 0
    if args[:2] == ["pr", "merge"]:
        state["prs"][args[2]].update(state="MERGED", commit=option(args, "--subject"))
        save(state)
        return 0
    return unknown("gh", args)


def az(args, state):
    """Azure DevOps through az: pull requests, work items and the raw calls repo.py makes."""
    if args[:2] == ["account", "show"]:
        return cloud("az")(args, state)
    prs, items = state["prs"], state.setdefault("items", {})
    org = option(args, "--org")

    def link(number):
        return f"{org}/{quote(option(args, '--project'))}/_git/{quote(option(args, '--repository'))}/pullrequest/{number}"

    def find(number):
        return next((pr for url, pr in prs.items() if url.startswith(org) and url.endswith(f"/pullrequest/{number}")), None)

    if args[:3] == ["repos", "pr", "show"]:
        pr = find(option(args, "--id"))
        if pr is None:
            print("TF401180: the requested pull request was not found", file=sys.stderr)
            return 1
        status = {"OPEN": "active", "MERGED": "completed"}.get(pr["state"], "abandoned")
        print(json.dumps({"status": status, "targetRefName": f"refs/heads/{pr['base']}",
                          "sourceRefName": f"refs/heads/{pr['head']}", "mergeStatus": pr.get("merge", "succeeded"),
                          "title": pr.get("title", ""), "description": pr.get("body", "")}))
        return 0
    if args[:4] == ["repos", "pr", "work-item", "list"]:
        pr = find(option(args, "--id"))
        print(json.dumps([{"id": int(n), "fields": {"System.State": items[n]["state"]}}
                          for n in pr.get("closes", [])]))
        return 0
    if args[:3] == ["repos", "pr", "update"]:
        pr = find(option(args, "--id"))
        if option(args, "--status") == "completed" and not pr.get("policy"):
            pr.update(state="MERGED", commit=option(args, "--merge-commit-message"))
        save(state)
        print("{}")
        return 0
    if args[:3] == ["repos", "pr", "create"]:
        number = len(prs) + 1
        start = args.index("--description") + 1
        lines = []
        while start < len(args) and not args[start].startswith("--"):
            lines.append(args[start])
            start += 1
        prs[link(number)] = {"state": "OPEN", "base": option(args, "--target-branch"),
                             "head": option(args, "--source-branch"), "title": option(args, "--title"),
                             "body": "\n".join(lines),
                             "closes": args[args.index("--work-items") + 1:args.index("--org")] if "--work-items" in args else []}
        save(state)
        print(json.dumps({"pullRequestId": number}))
        return 0
    if args[:3] == ["boards", "work-item", "create"]:
        number = str(len(items) + 1)
        items[number] = {"title": option(args, "--title"), "type": option(args, "--type"),
                         "body": option(args, "--description"), "comments": [], "state": "To Do",
                         "fields": option(args, "--fields")}
        save(state)
        print(json.dumps({"id": int(number)}))
        return 0
    if args[:3] == ["boards", "work-item", "update"]:
        item = items[option(args, "--id")]
        if option(args, "--state"):
            # A process accepts only its own state names: the item says which, as the real one does.
            if option(args, "--state") not in ["To Do", "Doing"] + item.get("finished_states", ["Done"]):
                print(f"TF401320: '{option(args, '--state')}' is not a valid state", file=sys.stderr)
                return 1
            item["state"] = option(args, "--state")
        if option(args, "--discussion"):
            item["comments"].append(option(args, "--discussion"))
        if option(args, "--title"):
            item["title"] = option(args, "--title")
        if option(args, "--description"):
            item["body"] = option(args, "--description")
        save(state)
        print("{}")
        return 0
    if args[:4] == ["boards", "work-item", "relation", "add"]:
        items[option(args, "--id")][option(args, "--relation-type")] = int(option(args, "--target-id"))
        save(state)
        print("{}")
        return 0
    if args[:3] == ["boards", "work-item", "delete"]:
        if "--yes" not in args or "--destroy" in args:
            print("the fake az deletes only with --yes and never destroys", file=sys.stderr)
            return 1
        del items[option(args, "--id")]
        save(state)
        print("{}")
        return 0
    if args[:3] == ["boards", "work-item", "show"]:
        item = items[option(args, "--id")]
        fields = {"System.Title": item["title"], "System.State": item["state"],
                  "System.Description": item["body"], "System.WorkItemType": item.get("type", "")}
        if "System.Tags=" in item.get("fields", ""):
            fields["System.Tags"] = item["fields"].split("System.Tags=")[1]
        if "parent" in item:  # the real az sends this field only when there is a parent
            fields["System.Parent"] = item["parent"]
        print(json.dumps({"fields": fields}))
        return 0
    if args[:2] == ["boards", "query"]:
        rows = [{"id": int(n), "fields": {"System.Title": i["title"], "System.State": i["state"]}}
                for n, i in items.items() if i["state"] != "Done"]
        if rows:  # the real az prints nothing at all when no row matches
            print(json.dumps(rows))
        return 0
    if args[:2] == ["devops", "invoke"]:
        route = dict(part.split("=", 1) for part in args[args.index("--route-parameters") + 1:] if "=" in part
                     and not part.startswith("--"))
        if option(args, "--resource") == "pullRequestThreads" and option(args, "--http-method") == "GET":
            pr = find(route["pullRequestId"])
            threads = [{"comments": [{"content": "Policy check queued", "commentType": "system"}]}]
            threads += [{"comments": [{"content": text, "commentType": "text"}]} for text in pr.get("comments", [])]
            print(json.dumps({"value": threads, "count": len(threads)}))
            return 0
        if option(args, "--resource") == "pullRequestThreads":
            sent = json.loads(Path(option(args, "--in-file")).read_text(encoding="utf-8"))
            find(route["pullRequestId"]).setdefault("comments", []).append(sent["comments"][0]["content"])
            save(state)
            print("{}")
            return 0
        if option(args, "--resource") == "comments":
            newest_first = list(reversed(items[route["workItemId"]]["comments"]))
            print(json.dumps({"comments": [{"text": text} for text in newest_first]}))
            return 0
    return unknown("az", args)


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
    programs = {"hermes": hermes, "gh": gh, "aws": cloud("aws"), "az": az, "gcloud": cloud("gcloud")}
    sys.exit(programs[program](arguments, current))
