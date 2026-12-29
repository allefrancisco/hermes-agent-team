"""The repository hosts the team can work on. One place knows each host's tool.

Every script that touches issues or pull requests goes through this file, so a
new host is added here and nowhere else. GitHub goes through `gh`; Azure
DevOps goes through `az` with its `azure-devops` extension. No external
dependency, and no text with a line break ever goes on a command line: a long
text travels in a file or as one line, so the same call works on Windows.
"""

import html
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import quote, unquote

from common import run

GITHUB, AZURE = "github", "azure-devops"
# Host -> the task system that goes with it, and the program the team uses to reach it.
HOSTS = {GITHUB: {"tasks": "github-issues", "program": "gh"},
         AZURE: {"tasks": "azure-boards", "program": "az"}}
PR_URL = re.compile(r"https://github\.com/[^\s/]+/[^\s/]+/pull/\d+"
                    r"|https://[^\s/]+/[^\s]+?/_git/[^\s/]+/pullrequest/\d+")
AZURE_DESCRIPTION_LIMIT = 3800  # Azure DevOps refuses a pull request description above 4000 characters.
# A project that already exists has work items of its own: the team marks the ones it creates and lists only those.
AZURE_TAG = "agent-team"
# The state names that mean finished, across the Azure DevOps process templates.
AZURE_FINISHED_STATES = ("Done", "Closed", "Removed")
# The state names that mean somebody is working on it, across the same templates.
AZURE_STARTED_STATES = ("Doing", "Active", "In Progress", "Committed")
AZURE_FINISHED = ", ".join(f"'{state}'" for state in AZURE_FINISHED_STATES)
OPEN, MERGED, CLOSED = "OPEN", "MERGED", "CLOSED"


class HostError(Exception):
    """The host refused or the address is not one the team knows."""


def plain(url):
    """A repository address as host/path, whatever way it was written."""
    url = unquote(url.strip())
    url = re.sub(r"^[A-Za-z+]+://", "", url)          # https://
    url = re.sub(r"^[^/@]*@", "", url)                # user or token before the host
    url = re.sub(r"^([^/:]+):(?!\d+/)", r"\1/", url)  # git@host:owner/repo
    return re.sub(r"\.git$", "", url.rstrip("/"))


def address(url):
    """The same, in lowercase, so two spellings of one repository compare equal."""
    return plain(url).lower()


def locate(url):
    """Where a repository is, read from its remote address or from a pull request link."""
    parts = plain(re.sub(r"/(pull|pullrequest)/\d+/?$", "", url.strip())).split("/")
    domain = parts[0].lower()
    if domain == "github.com" and len(parts) == 3:
        return {"host": GITHUB, "slug": f"{parts[1]}/{parts[2]}"}
    if domain == "dev.azure.com" and len(parts) == 5 and parts[3] == "_git":
        return {"host": AZURE, "org": f"https://dev.azure.com/{parts[1]}", "project": parts[2], "repo": parts[4]}
    if domain == "ssh.dev.azure.com" and len(parts) == 5 and parts[1] == "v3":
        return {"host": AZURE, "org": f"https://dev.azure.com/{parts[2]}", "project": parts[3], "repo": parts[4]}
    if domain.endswith(".visualstudio.com") and len(parts) == 4 and parts[2] == "_git":
        return {"host": AZURE, "org": f"https://{domain}", "project": parts[1], "repo": parts[3]}
    raise HostError(f"'{address(url)}' is not a repository on a host the team works on")


def pr_number(url):
    found = re.search(r"/(?:pull|pullrequest)/(\d+)$", url.strip())
    if not found or not PR_URL.fullmatch(url.strip()):
        raise HostError("pass the full link of the pull request")
    return found.group(1)


def call(program, *args):
    out = run(program, *args, cwd=str(Path.home()))  # outside any repository: never touches a branch or a worktree
    if out.returncode != 0:
        raise HostError((out.stderr or out.stdout).strip() or f"{program} failed")
    return out.stdout.strip()


def with_file(text, action):
    """Hand a text to a program through a file, and remove the file afterwards."""
    handle, name = tempfile.mkstemp(suffix=".txt")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        return action(name)
    finally:
        os.unlink(name)


def one_line(text):
    """A text as Azure DevOps stores work item texts: HTML, on a single line."""
    return html.escape(text.strip()).replace("\r", "").replace("\n", "<br>")


def az(where, *args):
    """Run az on the project's organization. An empty answer (no rows) reads as an empty list."""
    return call("az", *args, "--org", where["org"], "--output", "json") or "[]"


def repository_of(link):
    """The repository a pull request link belongs to, as address() writes it."""
    return address(re.sub(r"/(pull|pullrequest)/\d+/?$", "", link.strip()))


# ---------------------------------------------------------------- pull requests

def pr_view(url, full=False):
    """State, branches and title of a pull request; with `full`, also its description and comments.

    The reviewer reads what the author claims there, in the PR itself, and nowhere else.
    """
    where, number = locate(url), pr_number(url)
    if where["host"] == GITHUB:
        fields = "state,baseRefName,headRefName,title" + (",body,comments" if full else "")
        data = json.loads(call("gh", "pr", "view", url, "--json", fields))
        found = {"state": data["state"], "base": data["baseRefName"], "head": data["headRefName"],
                 "title": data.get("title") or ""}
        if full:
            found["body"] = data.get("body") or ""
            found["comments"] = [c.get("body", "") for c in data.get("comments") or []]
        return found
    data = json.loads(az(where, "repos", "pr", "show", "--id", number))
    state = {"active": OPEN, "completed": MERGED}.get(data["status"], CLOSED)
    short = lambda ref: re.sub(r"^refs/heads/", "", ref or "")  # noqa: E731
    found = {"state": state, "base": short(data["targetRefName"]), "head": short(data["sourceRefName"]),
             "detail": data.get("mergeStatus") or "", "title": data.get("title") or ""}
    if full:
        found["body"] = data.get("description") or ""
        threads = json.loads(az(where, "devops", "invoke", "--area", "git", "--resource", "pullRequestThreads",
                                "--route-parameters", f"project={where['project']}", f"repositoryId={where['repo']}",
                                f"pullRequestId={number}", "--http-method", "GET", "--api-version", "7.1"))
        # Only what people wrote: Azure DevOps also logs votes and pushes as "system" comments.
        found["comments"] = [c.get("content", "") for t in threads.get("value", []) for c in t.get("comments", [])
                             if c.get("commentType") in ("text", 1) and c.get("content")]
    return found


def pr_close_linked(url):
    """Close the tasks linked to a merged pull request, where the host does not do it by itself.

    GitHub closes an issue named by `Closes #N` with the merge. Azure DevOps keeps a linked
    work item open: each one is moved to the first finished state its process accepts.
    Returns the numbers it closed.
    """
    where, number = locate(url), pr_number(url)
    if where["host"] == GITHUB:
        return []
    closed = []
    for item in json.loads(az(where, "repos", "pr", "work-item", "list", "--id", number)):
        if item.get("fields", {}).get("System.State") in AZURE_FINISHED_STATES:
            continue
        for state in AZURE_FINISHED_STATES[:2]:  # 'Done' (Basic, Scrum) or 'Closed' (Agile, CMMI)
            try:
                az(where, "boards", "work-item", "update", "--id", str(item["id"]), "--state", state)
            except HostError:
                continue
            closed.append(str(item["id"]))
            break
        else:
            raise HostError(f"work item #{item['id']} accepts neither 'Done' nor 'Closed'")
    return closed


def pr_merge(url):
    """Squash the pull request into its target and delete its branch. The caller checks the target first.

    The commit it leaves carries the title of the pull request. Left alone, each host writes its
    own message: Azure DevOps "Merge pull request N from <branch> into <target>", and GitHub the
    message of the commit when the pull request has only one. The history of the team branch would
    then not say what entered it.
    """
    where, number = locate(url), pr_number(url)
    title = " ".join(pr_view(url)["title"].split())  # one line: a line break in an argument breaks on Windows
    if where["host"] == GITHUB:
        call("gh", "pr", "merge", url, "--squash", "--delete-branch",
             *(["--subject", f"{title} (#{number})"] if title else []))
    else:
        az(where, "repos", "pr", "update", "--id", number, "--status", "completed",
           "--squash", "true", "--delete-source-branch", "true",
           *(["--merge-commit-message", f"Merged PR {number}: {title}"] if title else []))


def pr_create(where, base, head, title, body, closes):
    if where["host"] == GITHUB:
        body = body + "".join(f"\nCloses #{n}" for n in closes)
        return with_file(body, lambda name: call(
            "gh", "pr", "create", "--repo", where["slug"], "--base", base, "--head", head,
            "--title", title, "--body-file", name)).splitlines()[-1]
    long = len(body) > AZURE_DESCRIPTION_LIMIT
    shown = body[:AZURE_DESCRIPTION_LIMIT] + "\n\n(The full text is in the first comment.)" if long else body
    links = ["--work-items", *closes] if closes else []
    data = json.loads(az(where, "repos", "pr", "create", "--project", where["project"], "--repository", where["repo"],
                         "--source-branch", head, "--target-branch", base, "--title", title,
                         "--description", *(line or " " for line in shown.splitlines()), *links))
    url = f"{where['org']}/{quote(where['project'])}/_git/{quote(where['repo'])}/pullrequest/{data['pullRequestId']}"
    if long:
        pr_comment(url, body)
    return url


def pr_comment(url, body):
    where, number = locate(url), pr_number(url)
    if where["host"] == GITHUB:
        with_file(body, lambda name: call("gh", "pr", "comment", url, "--body-file", name))
        return
    thread = json.dumps({"comments": [{"parentCommentId": 0, "content": body, "commentType": 1}], "status": 1})
    with_file(thread, lambda name: az(
        where, "devops", "invoke", "--area", "git", "--resource", "pullRequestThreads",
        "--route-parameters", f"project={where['project']}", f"repositoryId={where['repo']}",
        f"pullRequestId={number}", "--http-method", "POST", "--in-file", name, "--api-version", "7.1"))


# ----------------------------------------------------------------------- issues

def issue_create(where, title, body, kind, parent=None, kind_asked=False):
    """Create the task and return its number.

    `kind` is the work item type on Azure DevOps (Epic, Issue, Task...), and `parent` the task
    this one derives from. GitHub has neither: a type that was asked for and the parent are
    written as the first lines of the text.
    """
    if where["host"] == GITHUB:
        head = ([f"Type: {kind}"] if kind_asked else []) + ([f"Parent: #{parent}"] if parent else [])
        body = "\n".join(head + ["", body]) if head else body
        link = with_file(body, lambda name: call("gh", "issue", "create", "--repo", where["slug"],
                                                 "--title", title, "--body-file", name)).splitlines()[-1]
        return link.rstrip("/").split("/")[-1], link
    data = json.loads(az(where, "boards", "work-item", "create", "--project", where["project"],
                         "--type", kind, "--title", title, "--description", one_line(body),
                         "--fields", f"System.Tags={AZURE_TAG}"))
    if parent:
        az(where, "boards", "work-item", "relation", "add", "--id", str(data["id"]),
           "--relation-type", "parent", "--target-id", str(parent))
    return str(data["id"]), f"{where['org']}/{quote(where['project'])}/_workitems/edit/{data['id']}"


def issue_comment(where, number, body):
    if where["host"] == GITHUB:
        with_file(body, lambda name: call("gh", "issue", "comment", str(number), "--repo", where["slug"],
                                          "--body-file", name))
    else:
        az(where, "boards", "work-item", "update", "--id", str(number), "--discussion", one_line(body))


def issue_edit(where, number, title=None, body=None):
    """Change the title, the text, or both."""
    if where["host"] == GITHUB:
        change = ["--title", title] if title else []
        if body is None:
            call("gh", "issue", "edit", str(number), "--repo", where["slug"], *change)
        else:
            with_file(body, lambda name: call("gh", "issue", "edit", str(number), "--repo", where["slug"],
                                              *change, "--body-file", name))
        return
    change = (["--title", title] if title else []) + (["--description", one_line(body)] if body is not None else [])
    az(where, "boards", "work-item", "update", "--id", str(number), *change)


def issue_move(where, number, state):
    """Move the task to a state of its board. GitHub has two: open and closed."""
    if where["host"] == GITHUB:
        verb = {"open": "reopen", "closed": "close"}.get(state.lower())
        if not verb:
            raise HostError("an issue on GitHub is 'open' or 'closed': it has no other state")
        call("gh", "issue", verb, str(number), "--repo", where["slug"])
        return
    az(where, "boards", "work-item", "update", "--id", str(number), "--state", state)


def issue_start(where, number):
    """Show on the board that work on the task began. Returns the state it took, or None on GitHub, which has none."""
    if where["host"] == GITHUB:
        return None
    for state in AZURE_STARTED_STATES:
        try:
            az(where, "boards", "work-item", "update", "--id", str(number), "--state", state)
            return state
        except HostError:
            continue
    raise HostError(f"work item #{number} accepts none of: {', '.join(AZURE_STARTED_STATES)}")


def issue_close(where, number):
    """Close one task by hand: for the one the owner's merge left open."""
    if where["host"] == GITHUB:
        call("gh", "issue", "close", str(number), "--repo", where["slug"])
        return
    for state in AZURE_FINISHED_STATES[:2]:  # 'Done' (Basic, Scrum) or 'Closed' (Agile, CMMI)
        try:
            az(where, "boards", "work-item", "update", "--id", str(number), "--state", state)
            return
        except HostError:
            continue
    raise HostError(f"work item #{number} accepts neither 'Done' nor 'Closed'")


def issue_delete(where, number):
    """Delete a task created by mistake.

    On Azure DevOps only a work item the team created (its tag says so), and it goes to the
    recycle bin, from where a person can restore it. On GitHub the deletion is final.
    """
    if where["host"] == GITHUB:
        call("gh", "issue", "delete", str(number), "--repo", where["slug"], "--yes")
        return
    fields = json.loads(az(where, "boards", "work-item", "show", "--id", str(number))).get("fields", {})
    tags = [tag.strip() for tag in fields.get("System.Tags", "").split(";")]
    if AZURE_TAG not in tags:
        raise HostError(f"work item #{number} was not created by the team (no '{AZURE_TAG}' tag): it is not deleted")
    az(where, "boards", "work-item", "delete", "--id", str(number), "--yes")


def issue_view(where, number):
    if where["host"] == GITHUB:
        data = json.loads(call("gh", "issue", "view", str(number), "--repo", where["slug"],
                               "--json", "number,title,state,body,comments"))
        kind = re.search(r"^Type: (.+)$", data["body"] or "", re.M)
        parent = re.search(r"^Parent: #(\d+)$", data["body"] or "", re.M)
        return {"number": data["number"], "title": data["title"], "state": data["state"],
                "type": kind.group(1) if kind else "", "parent": int(parent.group(1)) if parent else None,
                "body": data["body"],
                "comments": [c.get("body", "") for c in data.get("comments", [])]}
    fields = json.loads(az(where, "boards", "work-item", "show", "--id", str(number))).get("fields", {})
    listed = json.loads(az(where, "devops", "invoke", "--area", "wit", "--resource", "comments",
                           "--route-parameters", f"project={where['project']}", f"workItemId={number}",
                           "--http-method", "GET", "--api-version", "7.1-preview"))
    return {"number": int(number), "title": fields.get("System.Title", ""), "state": fields.get("System.State", ""),
            "type": fields.get("System.WorkItemType", ""), "parent": fields.get("System.Parent"),
            "body": fields.get("System.Description", ""),
            "comments": [c.get("text", "") for c in reversed(listed.get("comments", []))]}


def issue_list(where):
    """The tasks of the project that are still open. On Azure DevOps, only the ones the team created."""
    if where["host"] == GITHUB:
        return json.loads(call("gh", "issue", "list", "--repo", where["slug"], "--state", "open",
                               "--limit", "200", "--json", "number,title,state"))
    project = where["project"].replace("'", "''")
    rows = json.loads(az(where, "boards", "query", "--project", where["project"], "--wiql",
                         "SELECT [System.Id], [System.Title], [System.State] FROM WorkItems "
                         f"WHERE [System.TeamProject] = '{project}' AND [System.Tags] CONTAINS '{AZURE_TAG}' "
                         f"AND [System.State] NOT IN ({AZURE_FINISHED}) ORDER BY [System.Id]"))
    return [{"number": row["id"], "title": row["fields"].get("System.Title", ""),
             "state": row["fields"].get("System.State", "")} for row in rows]
