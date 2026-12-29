"""Portability proof: runs the scripts for real, against a fake hermes and a fake gh.

Runs the same on Windows, Linux and macOS: python -m unittest discover -s tests
The test clone lives in a folder with a space and an accent in its name, on purpose.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FAKE = Path(__file__).resolve().parent / "fake_cli.py"
WAITING = "Delivery validated. Waiting for the owner's merge: "


class Sandbox:
    """A clone of the model, an empty Hermes and the fake shims on the PATH."""

    def __init__(self, base):
        self.base = Path(base)
        self.clone = self.base / "folder with spacé" / "model"
        self.home = self.base / "hermes"
        self.state_file = self.base / "state.json"
        self.home.mkdir(parents=True)
        self.clone.mkdir(parents=True)
        for name in ("agents", "templates", "tools"):
            shutil.copytree(REPO / name, self.clone / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(REPO / "rules.md", self.clone / "rules.md")
        self.save({"home": str(self.home), "config": {}, "tools": [], "cron": [], "cards": {}, "prs": {}})
        shims = self.base / "shims"
        shims.mkdir()
        for program in ("hermes", "gh", "aws", "az", "gcloud"):
            if os.name == "nt":
                (shims / f"{program}.cmd").write_text(
                    f'@"{sys.executable}" "{FAKE}" {program} %*\r\n', encoding="utf-8")
            else:
                shim = shims / program
                shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" {program} "$@"\n', encoding="utf-8")
                shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, FAKE_STATE=str(self.state_file),
                        PATH=str(shims) + os.pathsep + os.environ.get("PATH", ""))
        self.env.pop("HERMES_PROFILE", None)
        # Two guards, so the test never touches a real Hermes installation:
        # HERMES_HOME points to the test folder, and the hermes on the PATH must be the fake one.
        self.env["HERMES_HOME"] = str(self.home)
        probe = subprocess.run(
            [shutil.which("hermes", path=self.env["PATH"]) or "hermes", "--version"],
            env=self.env, text=True, capture_output=True, encoding="utf-8", errors="replace")
        if "Fake Hermes" not in probe.stdout:
            raise RuntimeError("the fake hermes is not first on the PATH: test aborted")

    def save(self, state):
        self.state_file.write_text(json.dumps(state), encoding="utf-8")

    def state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def tool(self, script, *args, profile=None):
        env = dict(self.env, HERMES_PROFILE=profile) if profile else self.env
        return subprocess.run([sys.executable, str(self.clone / "tools" / script), *args],
                              env=env, text=True, capture_output=True, encoding="utf-8", errors="replace")


class PortabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.box = Sandbox(self.tmp.name)
        self.team = json.loads((REPO / "agents" / "team.json").read_text(encoding="utf-8"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_install_creates_the_team_and_can_run_twice(self):
        for _ in range(2):
            result = self.box.tool("install.py")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no .local/models.json", result.stdout, "without the file the run says so")
        state = self.box.state()
        for agent in self.team:
            folder = self.box.home / "profiles" / agent["name"]
            soul = (folder / "SOUL.md").read_text(encoding="utf-8")
            self.assertNotIn("{{", soul, f"{agent['name']}: a mark was left in the persona")
            self.assertNotIn("<!--", soul, f"{agent['name']}: the note for people reached the agent")
            self.assertTrue(soul.startswith("# Who you are"), f"{agent['name']}: persona does not start at its title")
            self.assertIn(self.box.clone.resolve().as_posix(), soul, f"{agent['name']}: persona without the clone path")
            meta = (folder / "profile.yaml").read_text(encoding="utf-8")
            self.assertEqual(meta.count(f"display_name: {agent['display']}"), 1)
            self.assertIn("description:", meta)
            self.assertTrue((folder / "assets" / "avatar.png").is_file())
            config = state["config"][agent["name"]]
            for key in ("model.default", "model.provider", "agent.reasoning_effort"):
                self.assertNotIn(key, config, f"{agent['name']}: without .local/models.json the model is not touched")
            self.assertIn("gh pr merge", config["approvals.deny"])
            self.assertIn("az repos pr update", config["approvals.deny"])
            self.assertIn("terraform* destroy*", config["approvals.deny"])
            (self.assertNotIn if agent.get("changes_cloud") else self.assertIn)(
                "terraform* apply*", config["approvals.deny"], f"{agent['name']}: who changes an environment")
            (self.assertNotIn if agent.get("changes_cloud") else self.assertIn)(
                "az functionapp deploy*", config["approvals.deny"], f"{agent['name']}: who publishes code")
            (self.assertNotIn if agent.get("changes_cloud") else self.assertIn)(
                "az postgres*server restart*", config["approvals.deny"], f"{agent['name']}: who restarts a database")
            self.assertEqual(config["compression.enabled"], "true")
            self.assertEqual(config["security.protected_instruction_files"],
                             "false" if agent.get("writes_instruction_files") else "true")
        free = [a["name"] for a in self.team if a.get("writes_instruction_files")]
        self.assertEqual(free, ["jobs", "lovelace"],
                         "only the agents that write a project's AGENTS.md do it without asking")
        self.assertEqual([a["name"] for a in self.team if a.get("changes_cloud")], ["gutenberg"],
                         "only the delivery agent changes an environment")
        self.assertEqual(state.get("plugins", {}), {}, "without routes on this machine no plugin is installed")
        board = state["config"]["default"]
        self.assertEqual(board["kanban.auto_decompose"], "false")
        self.assertEqual(board["kanban.default_assignee"], "", "a card with no assignee must never run")
        self.assertEqual((board["kanban.max_in_progress"], board["kanban.max_in_progress_per_profile"]), ("3", "1"),
                         "parallel work starts at three cards, one per agent")
        self.assertEqual(len(state["cron"]), 1, "the routine must exist only once")

    def models(self, data):
        (self.box.clone / ".local").mkdir(exist_ok=True)
        (self.box.clone / ".local" / "models.json").write_text(json.dumps(data), encoding="utf-8")

    def test_install_refuses_a_clone_that_is_not_on_main(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.box.clone), *args], text=True, capture_output=True)
        self.assertEqual(git("init").returncode, 0)
        git("symbolic-ref", "HEAD", "refs/heads/dev")
        result = self.box.tool("install.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("this clone is on dev; nothing was installed", result.stderr)
        self.assertEqual(self.box.state()["config"], {}, "a clone outside main changes no agent")
        git("symbolic-ref", "HEAD", "refs/heads/main")
        self.assertEqual(self.box.tool("install.py").returncode, 0)

    def test_install_sets_each_agent_from_the_models_file_of_this_machine(self):
        example = json.loads((REPO / "templates" / "models.example.json").read_text(encoding="utf-8"))
        example["levels"] = {"deep": {"provider": "p-deep", "model": "m-deep", "reasoning_effort": "high"},
                             "standard": {"provider": "p-std", "model": "m-std"}}
        example["agents"] = {"socrates": {"model": "m-own"}}
        example["delegation"]["options"] = [
            {"name": "simple", "description": "small", "provider": "p-route", "model": "m-cheap"},
            {"name": "deep", "description": "judgement", "provider": "p-route", "model": "m-deep"}]
        self.models(example)
        result = self.box.tool("install.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        state = self.box.state()
        for agent in self.team:
            config = state["config"][agent["name"]]
            level = example["levels"][agent["level"]]
            expected = "m-own" if agent["name"] == "socrates" else level["model"]
            self.assertEqual(config["model.default"], expected, agent["name"])
            self.assertEqual(config["model.provider"], level["provider"], agent["name"])
            if level.get("reasoning_effort"):
                self.assertEqual(config["agent.reasoning_effort"], level["reasoning_effort"], agent["name"])
            else:
                self.assertNotIn("agent.reasoning_effort", config, agent["name"])
        guardian = next(a for a in self.team if a.get("delegates"))
        config = state["config"][guardian["name"]]
        self.assertEqual(state["plugins"], {guardian["name"]: ["advanced-delegation"]},
                         "the plugin the routes need is installed once, in the guardian alone")
        self.assertEqual(config["delegation.backend"], "model_map")
        routes = {route["name"]: route for route in json.loads(config["delegation.backends.model_map.options"])}
        self.assertEqual(sorted(routes), ["deep", "simple"])
        self.assertEqual(routes, {o["name"]: o for o in example["delegation"]["options"]})
        self.assertEqual(config["delegation.backends.model_map.default"], example["delegation"]["default"])

    def test_a_models_file_without_routes_installs_no_plugin(self):
        self.models({"levels": {"deep": {"provider": "p", "model": "m"}, "standard": {"provider": "p", "model": "s"}}})
        self.assertEqual(self.box.tool("install.py").returncode, 0)
        self.assertEqual(self.box.state().get("plugins", {}), {})

    def test_a_broken_models_file_installs_nothing_and_doctor_reports_it(self):
        self.models({"levels": {"deep": {"provider": "p"}}, "agents": {"nobody": {"model": "x"}}})
        result = self.box.tool("install.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing was installed", result.stderr)
        self.assertEqual(self.box.state()["config"], {}, "a broken file changes no agent")
        report = self.box.tool("doctor.py").stdout
        for finding in ("level 'deep' needs 'provider' and 'model'", "level 'standard' needs",
                        "'agents' names 'nobody'"):
            self.assertIn(finding, report)

    def test_the_example_copied_unfilled_is_refused_by_install_and_doctor(self):
        self.models(json.loads((REPO / "templates" / "models.example.json").read_text(encoding="utf-8")))
        result = self.box.tool("install.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing was installed", result.stderr)
        self.assertIn("'levels.deep.model' is still the example's mark: fill it in", result.stderr)
        self.assertIn("'delegation.options[0].provider'", result.stderr)
        self.assertEqual(self.box.state()["config"], {}, "an unfilled file changes no agent")
        self.assertIn("fill it in", self.box.tool("doctor.py").stdout)

    def test_the_team_file_names_levels_and_no_model(self):
        for agent in self.team:
            self.assertIn(agent["level"], ("deep", "standard"), agent["name"])
            for key in ("model", "provider", "delegation"):
                self.assertNotIn(key, agent, f"{agent['name']}: '{key}' belongs in .local/models.json")
        self.assertEqual([a["name"] for a in self.team if a["level"] == "standard"],
                         ["lovelace", "eames", "gutenberg"])

    def test_install_run_from_an_agents_session_still_targets_the_owner_hermes(self):
        """The guardian runs install from a session of his own: the routine belongs to the default profile."""
        guardian = next(a for a in self.team if a.get("delegates"))
        env = dict(self.box.env, HERMES_HOME=str(self.box.home / "profiles" / guardian["name"]))
        result = subprocess.run([sys.executable, str(self.box.clone / "tools" / "install.py")], env=env,
                                text=True, capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([(job["profile"], job["name"]) for job in self.box.state()["cron"]],
                         [("default", "Sync merges with the board")])

    def test_install_keeps_the_owners_hermes_out_of_the_agents(self):
        def skill(folder, name):
            (folder / "skills" / "any" / name).mkdir(parents=True)
            (folder / "skills" / "any" / name / "SKILL.md").write_text(name, encoding="utf-8")

        home, agent = self.box.home, self.box.home / "profiles" / self.team[0]["name"]
        for folder in (home, agent):  # an agent born as a copy of the owner's profile
            skill(folder, "shipped")
            skill(folder, "owners-own")
            (folder / "skills" / ".bundled_manifest").write_text("shipped:0\n", encoding="utf-8")
            (folder / "memories").mkdir()
            (folder / "memories" / "MEMORY.md").write_text("the owner's notes", encoding="utf-8")
        skill(agent, "learned-by-the-agent")
        (agent / "config.yaml").write_text("memory:\n  provider: shared\n", encoding="utf-8")

        before = self.box.tool("doctor.py").stdout
        for finding in ("holds the owner's skill 'owners-own'", "copy of the owner's MEMORY.md",
                        "shares the memory service 'shared'"):
            self.assertIn(finding, before)
        self.assertNotIn("learned-by-the-agent", before)

        result = self.box.tool("install.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        kept = sorted(p.parent.name for p in agent.rglob("SKILL.md"))
        self.assertEqual(kept, ["learned-by-the-agent", "shipped"])
        self.assertFalse((agent / "memories" / "MEMORY.md").exists())
        self.assertTrue((home / "skills" / "any" / "owners-own" / "SKILL.md").is_file(), "the owner's profile is untouched")
        self.assertTrue((home / "memories" / "MEMORY.md").is_file(), "the owner's profile is untouched")
        state = self.box.state()
        for created in state["created"]:
            self.assertFalse([a for a in created if a.startswith("--clone")], "an agent must not be born as a copy")
        for member in self.team:
            config = state["config"][member["name"]]
            self.assertEqual(config["memory.provider"], "")
            self.assertEqual(config["memory.memory_enabled"], "false")
            self.assertEqual(config["memory.user_profile_enabled"], "false")
        self.assertNotIn("holds", self.box.tool("doctor.py").stdout)

    AZURE = {"Repository host": "azure-devops", "Tasks": "azure-boards", "Work item type": "Issue",
             "Repository": "https://dev.azure.com/Org/My%20Project/_git/Repo"}

    def project(self, origin="https://token@github.com/Owner/Repo.git", **changed):
        """A real git repository whose AGENTS.md is the template, filled in."""
        folder = Path(self.tmp.name) / "a project"
        if not folder.is_dir():
            folder.mkdir()
            for command in (["init", "-q"], ["remote", "add", "origin", origin],
                            ["config", "user.email", "ana@example.com"], ["checkout", "-q", "-b", "card-1"]):
                subprocess.run(["git", *command], cwd=folder, check=True, capture_output=True)
        subprocess.run(["git", "remote", "set-url", "origin", origin], cwd=folder, check=True, capture_output=True)
        values = {"Repository host": "github", "Repository": "https://github.com/owner/repo", "Tasks": "github-issues",
                  "Work item type": None, "Team branch": "dev", "Owner branch": "main",
                  "Commit identity": "Ana <ana@example.com>", "Cloud": "none",
                  "Cloud account": None, "Cloud region": None, "Secrets": "none"}
        values.update(changed)
        lines = []
        for line in (REPO / "templates" / "AGENTS-project.md").read_text(encoding="utf-8").splitlines():
            name = line[2:].split(":")[0] if line.startswith("- ") else None
            if name in values:
                line = None if values[name] is None else f"- {name}: {values[name]}"
            if line is not None:
                lines.append(line)
        (folder / "AGENTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(folder)

    def test_the_template_as_it_is_does_not_pass_the_check(self):
        folder = Path(self.tmp.name) / "unfilled"
        folder.mkdir()
        shutil.copy(REPO / "templates" / "AGENTS-project.md", folder / "AGENTS.md")
        result = self.box.tool("project.py", "check", str(folder))
        self.assertEqual(result.returncode, 1)
        self.assertIn("'Repository host' is not filled in", result.stdout)
        self.assertIn("'Commit identity' is not filled in", result.stdout)
        (folder / "AGENTS.md").write_text("# A project\n", encoding="utf-8")
        self.assertIn("has no section", self.box.tool("project.py", "check", str(folder)).stdout)

    def test_the_project_check_compares_declared_and_real(self):
        ok = self.box.tool("project.py", "check", self.project())
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertNotIn("token", ok.stdout)
        cases = {"the origin remote is": {"Repository": "https://github.com/owner/another"},
                 "git commits here as": {"Commit identity": "Ana <other@example.com>"},
                 "the origin remote is 'github.com/owner/repo'": self.AZURE,
                 "do not go with the host": {"Tasks": "azure-boards"},
                 "the repository address is not on the host": {"Repository host": "azure-devops", "Tasks": "azure-boards"},
                 "the team branch cannot be 'main'": {"Team branch": "main", "Owner branch": "release"},
                 "it must differ from the owner branch": {"Team branch": "dev", "Owner branch": "dev"},
                 "has no tools for the repository host 'somewhere'": {"Repository host": "somewhere"}}
        for finding, changed in cases.items():
            result = self.box.tool("project.py", "check", self.project(**changed))
            self.assertEqual(result.returncode, 1, finding)
            self.assertIn(finding, result.stdout)
            self.assertNotIn("token", result.stdout, "a credential in the remote must never be printed")

    def repo(self, folder, *args, profile=None):
        env = dict(self.box.env, HERMES_PROFILE=profile) if profile else self.box.env
        return subprocess.run([sys.executable, str(self.box.clone / "tools" / args[0]), *args[1:]], cwd=folder,
                              env=env, text=True, capture_output=True, encoding="utf-8", errors="replace")

    def issue_life(self, folder, github):
        """An epic, an issue derived from it, and every change an issue can go through."""
        def repo(*args):
            result = self.repo(folder, "repo.py", *args)
            self.assertEqual(result.returncode, 0, f"{args}: {result.stdout}{result.stderr}")
            return result.stdout.strip()

        def seen(number):
            return json.loads(repo("issue-view", number))

        self.assertTrue(repo("issue-create", "--title", "An epic", "--body", "The whole", "--type", "Epic").startswith("#2 "))
        self.assertTrue(repo("issue-create", "--title", "A child", "--body", "One part", "--parent", "2").startswith("#3 "))
        self.assertEqual((seen("2")["type"], seen("2")["parent"]), ("Epic", None))
        self.assertEqual(seen("3")["parent"], 2, "the derived issue names its epic")
        self.assertIn("One part", seen("3")["body"])

        self.assertEqual(repo("issue-edit", "3", "--title", "A child, renamed"), "edited #3")
        self.assertEqual(repo("issue-edit", "3", "--body", "Parent: #2\n\nOther text" if github else "Other text"), "edited #3")
        self.assertEqual((seen("3")["title"], seen("3")["parent"]), ("A child, renamed", 2))
        self.assertIn("Other text", seen("3")["body"])
        self.assertEqual(self.repo(folder, "repo.py", "issue-edit", "3").returncode, 1, "an edit says what changes")

        self.assertEqual(repo("issue-start", "2"), "#2 stays open: this host has no state for work in progress" if github
                         else "moved #2 to Doing")
        if github:
            repo("issue-move", "3", "--state", "closed")
            self.assertEqual(seen("3")["state"], "CLOSED")
            repo("issue-move", "3", "--state", "open")
            self.assertEqual(seen("3")["state"], "OPEN")
            refused = self.repo(folder, "repo.py", "issue-move", "3", "--state", "Doing")
            self.assertIn("'open' or 'closed'", refused.stderr)
        else:
            repo("issue-move", "3", "--state", "Doing")
            self.assertEqual(seen("3")["state"], "Doing")
            refused = self.repo(folder, "repo.py", "issue-move", "3", "--state", "No such state")
            self.assertEqual(refused.returncode, 1, "a state the board does not have is refused")

        self.assertEqual(repo("issue-close", "3"), "closed #3")
        self.assertEqual(seen("3")["state"], "CLOSED" if github else "Done")
        self.assertEqual([i["number"] for i in json.loads(repo("issue-list"))], [1, 2], "a closed issue leaves the list")

        self.assertEqual(repo("issue-delete", "3"), "deleted #3")
        self.assertEqual(self.repo(folder, "repo.py", "issue-view", "3").returncode, 1, "a deleted issue is gone")
        if not github:
            state = self.box.state()
            state["items"]["9"] = {"title": "Somebody else's", "type": "Bug", "body": "", "comments": [], "state": "To Do"}
            self.box.save(state)
            refused = self.repo(folder, "repo.py", "issue-delete", "9")
            self.assertEqual(refused.returncode, 1)
            self.assertIn("was not created by the team", refused.stderr)
            self.assertIn("9", self.box.state()["items"], "a work item of the project is never deleted")

    def cycle_on(self, folder, pr_link, closes_in_body):
        """The calls the agents make in one delivery, the same on every host."""
        text = Path(self.tmp.name) / "text.md"
        text.write_text("First line\n\nSecond line, with \"quotes\" & an accent: é", encoding="utf-8")
        created = self.repo(folder, "repo.py", "issue-create", "--title", "A part", "--body-file", str(text))
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
        self.assertTrue(created.stdout.startswith("#1 "))
        self.assertEqual(self.repo(folder, "repo.py", "issue-comment", "1", "--body", "Lovelace: started").returncode, 0)
        seen = json.loads(self.repo(folder, "repo.py", "issue-view", "1").stdout)
        self.assertEqual((seen["title"], seen["comments"]), ("A part", ["Lovelace: started"]))
        self.assertIn("Second line", seen["body"])
        self.assertEqual([i["number"] for i in json.loads(self.repo(folder, "repo.py", "issue-list").stdout)], [1])

        opened = self.repo(folder, "repo.py", "pr-create", "--base", "dev", "--title", "A part",
                           "--body-file", str(text), "--closes", "1", "--closes", "2", "3")
        self.assertEqual(opened.stdout.strip(), pr_link, opened.stderr)
        pr = self.box.state()["prs"][pr_link]
        self.assertEqual((pr["base"], pr["head"]), ("dev", "card-1"))
        self.assertIn("Second line", pr["body"])
        self.assertEqual(all(f"Closes #{n}" in pr["body"] for n in (1, 2, 3)), closes_in_body, "a repeated --closes adds")
        self.assertEqual(self.repo(folder, "repo.py", "pr-comment", pr_link, "--body-file", str(text)).returncode, 0)
        self.assertIn("First line", self.box.state()["prs"][pr_link]["comments"][0])
        seen = json.loads(self.repo(folder, "repo.py", "pr-view", pr_link).stdout)
        self.assertEqual((seen["state"], seen["title"]), ("OPEN", "A part"))
        self.assertIn("Second line", seen["body"], "the reviewer reads the author's description in the PR")
        self.assertEqual(len(seen["comments"]), 1, "only what people wrote, not the host's own notes")
        self.assertIn("First line", seen["comments"][0])

        reviewer = next(a["name"] for a in self.team if a.get("merges_dev"))
        self.assertEqual(self.repo(folder, "merge_dev.py", pr_link).returncode, 1, "only the reviewer merges")
        merged = self.repo(folder, "merge_dev.py", pr_link, profile=reviewer)
        self.assertEqual(merged.returncode, 0, merged.stdout + merged.stderr)
        after = self.box.state()["prs"][pr_link]
        self.assertEqual(after["state"], "MERGED")
        self.assertIn("A part", after["commit"], "the commit on the team branch carries the title of the pull request")
        self.issue_life(folder, github=closes_in_body)
        return pr

    def test_one_delivery_on_github(self):
        self.cycle_on(self.project(), "https://github.com/owner/repo/pull/1", closes_in_body=True)

    def test_one_delivery_on_azure_devops(self):
        folder = self.project(origin="https://Org@dev.azure.com/Org/My%20Project/_git/Repo", **self.AZURE)
        link = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/1"
        pr = self.cycle_on(folder, link, closes_in_body=False)
        self.assertEqual(pr["closes"], ["1", "2", "3"], "every work item is linked, with --closes repeated or not")
        item = self.box.state()["items"]["1"]
        self.assertEqual(item["type"], "Issue", "the work item type is the one the project declares")
        self.assertEqual(item["fields"], "System.Tags=agent-team", "the team marks the work items it creates")
        self.assertNotIn("\n", item["body"], "no text with a line break goes on a command line")

    def test_on_azure_devops_a_policy_that_holds_the_pull_request_is_reported(self):
        folder = self.project(origin="https://dev.azure.com/Org/My%20Project/_git/Repo", **self.AZURE)
        to_dev = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/7"
        to_main = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/8"
        state = self.box.state()
        state["prs"] = {to_dev: {"state": "OPEN", "base": "dev", "head": "x", "policy": True, "merge": "queued"},
                        to_main: {"state": "OPEN", "base": "main", "head": "dev"}}
        self.box.save(state)
        reviewer = next(a["name"] for a in self.team if a.get("merges_dev"))
        tools = self.box.clone / "tools" / "merge_dev.py"
        tools.write_text(tools.read_text(encoding="utf-8").replace("(0, 2, 4, 8, 16)", "(0, 0)"), encoding="utf-8")
        held = self.repo(folder, "merge_dev.py", to_dev, profile=reviewer)
        self.assertEqual(held.returncode, 1)
        self.assertIn("a branch policy may be holding", held.stderr)
        refused = self.repo(folder, "merge_dev.py", to_main, profile=reviewer)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("only merges into dev", refused.stderr)
        self.assertEqual(self.box.state()["prs"][to_main]["state"], "OPEN")

    def test_the_door_refuses_a_project_that_does_not_declare_what_is_real(self):
        folder = self.project(**{"Commit identity": "Ana <other@example.com>"})
        result = self.repo(folder, "repo.py", "issue-list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not declare what is real", result.stderr)
        elsewhere = self.repo(self.project(), "repo.py", "pr-view", "https://github.com/another/repo/pull/1")
        self.assertIn("not in the repository this project declares", elsewhere.stderr)

    def test_sync_reads_a_pull_request_on_azure_devops(self):
        link = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/9"
        state = self.box.state()
        state["cards"] = {"project": {"t": {"status": "blocked", "reason": WAITING + link}}}
        state["prs"] = {link: {"state": "MERGED", "base": "main", "head": "dev"}}
        self.box.save(state)
        result = self.box.tool("sync_merged.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.box.state()["cards"]["project"]["t"]["status"], "done")

    def test_sync_closes_the_work_items_of_a_merged_pull_request_on_azure_devops(self):
        merged = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/9"
        still_open = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/10"
        item = {"title": "A part", "type": "Issue", "body": "", "comments": [], "state": "To Do"}
        state = self.box.state()
        state["cards"] = {"project": {"t": {"status": "blocked", "reason": WAITING + merged},
                                      "u": {"status": "blocked", "reason": WAITING + still_open}}}
        state["prs"] = {merged: {"state": "MERGED", "base": "main", "head": "dev", "closes": ["1", "2", "3"]},
                        still_open: {"state": "OPEN", "base": "main", "head": "dev", "closes": ["4"]}}
        state["items"] = {"1": dict(item), "2": dict(item, finished_states=["Closed"]),
                          "3": dict(item, state="Done"), "4": dict(item)}
        self.box.save(state)
        result = self.box.tool("sync_merged.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("closed #1, #2", result.stdout)
        items = self.box.state()["items"]
        self.assertEqual([items[n]["state"] for n in "1234"], ["Done", "Closed", "Done", "To Do"],
                         "each process gets its own finished state; an open PR closes nothing")
        self.assertEqual(self.box.state()["cards"]["project"]["t"]["status"], "done")

    def test_a_work_item_that_will_not_close_is_reported_and_the_card_still_completes(self):
        link = "https://dev.azure.com/Org/My%20Project/_git/Repo/pullrequest/9"
        state = self.box.state()
        state["cards"] = {"project": {"t": {"status": "blocked", "reason": WAITING + link}}}
        state["prs"] = {link: {"state": "MERGED", "base": "main", "head": "dev", "closes": ["1"]}}
        state["items"] = {"1": {"title": "A", "type": "Issue", "body": "", "comments": [], "state": "Active",
                                "finished_states": ["Resolved"]}}
        self.box.save(state)
        result = self.box.tool("sync_merged.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("did not close", result.stdout)
        self.assertIn("Close them by hand", result.stdout)
        self.assertEqual(self.box.state()["cards"]["project"]["t"]["status"], "done")

    def skill_folder(self, agent, skill):
        return self.box.home / "profiles" / agent / "skills" / "agent-team" / skill

    def test_install_lists_the_team_skills_and_installs_them_only_when_asked(self):
        carried = [(a["name"], s.name) for a in self.team
                   for s in sorted((REPO / "agents" / a["name"] / "skills").glob("*")) if (s / "SKILL.md").is_file()]
        self.assertTrue(carried, "the team carries at least one skill")
        agent, skill = carried[0]
        label = f"{agent}/{skill}"

        listed = self.box.tool("install.py")
        self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)
        self.assertIn(f"team skills, not installed (run with --skills to install them): {label}", listed.stdout)
        self.assertFalse(self.skill_folder(agent, skill).exists(), "without --skills nothing is installed")

        first = self.box.tool("install.py", "--skills")
        self.assertIn(f"{label}: installed", first.stdout)
        page = self.skill_folder(agent, skill) / "SKILL.md"
        self.assertEqual(page.read_bytes(), (REPO / "agents" / agent / "skills" / skill / "SKILL.md").read_bytes())
        self.assertIn(f"{label}: up to date", self.box.tool("install.py", "--skills").stdout)

        team_page = self.box.clone / "agents" / agent / "skills" / skill / "SKILL.md"
        team_page.write_text(team_page.read_text(encoding="utf-8") + "\n- A new lesson.\n", encoding="utf-8")
        self.assertIn(f"{label}: updated", self.box.tool("install.py", "--skills").stdout,
                      "a skill the agent did not change follows the team")
        self.assertIn("A new lesson", page.read_text(encoding="utf-8"))

        page.write_text(page.read_text(encoding="utf-8") + "\n- What the agent learned.\n", encoding="utf-8")
        team_page.write_text(team_page.read_text(encoding="utf-8") + "\n- Another lesson.\n", encoding="utf-8")
        kept = self.box.tool("install.py", "--skills")
        self.assertEqual(kept.returncode, 0, kept.stdout + kept.stderr)
        self.assertIn(f"{label}: changed by the agent, left as it is. Choose with --replace {label} "
                      f"or --keep-both {label}", kept.stdout)
        self.assertIn("What the agent learned", page.read_text(encoding="utf-8"))
        self.assertNotIn("Another lesson", page.read_text(encoding="utf-8"))

        both = self.box.tool("install.py", "--skills", "--keep-both", label)
        self.assertIn(f"saved the team's as '{skill}-team'", both.stdout)
        self.assertIn("What the agent learned", page.read_text(encoding="utf-8"))
        copy = (self.skill_folder(agent, f"{skill}-team") / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f"name: {skill}-team\n", copy)
        self.assertIn("Another lesson", copy)

        replaced = self.box.tool("install.py", "--skills", "--replace", label)
        self.assertIn(f"{label}: replaced the agent's version", replaced.stdout)
        self.assertEqual(page.read_bytes(), team_page.read_bytes())

        refused = self.box.tool("install.py", "--skills", "--replace", "nobody/nothing")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("no team skill named nobody/nothing", refused.stderr)
        self.assertEqual(self.box.tool("install.py", "--replace", label).returncode, 1, "a choice needs --skills")

    def test_install_finds_a_team_skill_the_agent_already_holds_elsewhere(self):
        agent, skill = next((a["name"], s.name) for a in self.team
                            for s in sorted((REPO / "agents" / a["name"] / "skills").glob("*")))
        own = self.box.home / "profiles" / agent / "skills" / "its-own-category" / skill
        shutil.copytree(REPO / "agents" / agent / "skills" / skill, own)
        result = self.box.tool("install.py", "--skills")
        self.assertIn(f"{agent}/{skill}: up to date", result.stdout)
        self.assertFalse(self.skill_folder(agent, skill).exists(), "the same skill is not installed twice")

    def test_doctor_checks_the_team_skills(self):
        folder = self.box.clone / "agents" / self.team[0]["name"] / "skills" / "Bad_Name"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: other\n---\n\nText.\n", encoding="utf-8")
        report = self.box.tool("doctor.py").stdout
        for finding in ("the 'name' in SKILL.md must be 'Bad_Name'", "SKILL.md has no 'description'",
                        "a skill name is lowercase words joined by '-'"):
            self.assertIn(finding, report)

    def test_the_cloud_check_refuses_another_account(self):
        state = self.box.state()
        state["cloud"] = {"aws": "111111111111"}
        self.box.save(state)
        declared = self.project(**{"Cloud": "aws", "Cloud account": "111111111111", "Cloud region": "sa-east-1"})
        self.assertEqual(self.box.tool("project.py", "check", "--cloud", declared).returncode, 0)
        other = self.project(**{"Cloud": "aws", "Cloud account": "222222222222", "Cloud region": "sa-east-1"})
        self.assertEqual(self.box.tool("project.py", "check", other).returncode, 0, "without --cloud the account is not read")
        result = self.box.tool("project.py", "check", "--cloud", other)
        self.assertEqual(result.returncode, 1)
        self.assertIn("is logged into another account", result.stdout)
        self.assertNotIn("111111111111", result.stdout, "an account that is not the project's is not printed")
        not_logged = self.project(**{"Cloud": "gcp", "Cloud account": "p", "Cloud region": "r"})
        self.assertIn("could not read the gcp account", self.box.tool("project.py", "check", "--cloud", not_logged).stdout)
        none = self.box.tool("project.py", "check", "--cloud", self.project())
        self.assertEqual(none.returncode, 1)
        self.assertIn("declares no cloud", none.stdout)

    def test_every_project_agent_is_told_to_run_the_check(self):
        for agent in self.team:
            persona = (REPO / "agents" / agent["name"] / "persona.md").read_text(encoding="utf-8")
            if agent["name"] != "hammurabi":
                self.assertIn("/tools/project.py\" check", persona, agent["name"])

    def test_the_guardian_persona_names_the_routes_and_no_model(self):
        guardian = next(a for a in self.team if a.get("delegates"))
        persona = (REPO / "agents" / guardian["name"] / "persona.md").read_text(encoding="utf-8")
        example = json.loads((REPO / "templates" / "models.example.json").read_text(encoding="utf-8"))
        for route in example["delegation"]["options"]:
            self.assertIn(f"`{route['name']}`", persona, f"the persona does not name the route {route['name']}")
            self.assertNotIn(route["model"], persona, "the model of a route is personal: it stays out of the persona")

    def test_the_owner_note_reaches_every_agent_and_stays_out_of_git(self):
        self.assertEqual(self.box.tool("install.py").returncode, 0)
        agent = self.box.home / "profiles" / self.team[0]["name"] / "SOUL.md"
        self.assertNotIn("# The owner of this machine", agent.read_text(encoding="utf-8"))
        (self.box.clone / ".local").mkdir()
        (self.box.clone / ".local" / "owner.md").write_text("- Short answers.\n", encoding="utf-8")
        self.assertEqual(self.box.tool("install.py").returncode, 0)
        for member in self.team:
            soul = (self.box.home / "profiles" / member["name"] / "SOUL.md").read_text(encoding="utf-8")
            self.assertEqual(soul.count("# The owner of this machine"), 1, member["name"])
            self.assertIn("- Short answers.", soul)
            self.assertIn("Never write it", soul)
        self.assertIn(".local/", (REPO / ".gitignore").read_text(encoding="utf-8"))

    def test_doctor_reads_the_message_of_a_commit_not_pushed_yet(self):
        clone, remote = self.box.clone, Path(self.tmp.name) / "remote.git"
        finding = "commit message not pushed yet: private name 'secretword'"

        def git(*args):
            done = subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
                                  cwd=clone, text=True, capture_output=True, encoding="utf-8", errors="replace")
            self.assertEqual(done.returncode, 0, done.stderr)

        self.assertNotIn("commit message", self.box.tool("doctor.py").stdout, "no repository: the check is skipped")
        (clone / ".local").mkdir()
        (clone / ".local" / "names.txt").write_text("secretword\n", encoding="utf-8")
        (clone / ".gitignore").write_text(".local/\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, capture_output=True)
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "first")
        self.assertNotIn("commit message", self.box.tool("doctor.py").stdout, "no upstream: the check is skipped")
        git("remote", "add", "origin", str(remote))
        git("push", "-q", "-u", "origin", "main")

        git("commit", "-q", "--allow-empty", "-m", "fix: answer short\n\nRequest: \"because of SecretWord\"")
        self.assertIn(finding, self.box.tool("doctor.py").stdout)
        git("commit", "-q", "--amend", "--allow-empty", "-m", "fix: answer short")
        self.assertNotIn("commit message", self.box.tool("doctor.py").stdout)

    def test_the_routine_bridge_runs_from_outside_the_clone(self):
        self.assertEqual(self.box.tool("install.py").returncode, 0)
        bridge = self.box.home / "scripts" / self.box.state()["cron"][0]["script"]
        result = subprocess.run([sys.executable, str(bridge)], env=self.box.env, cwd=self.tmp.name,
                                text=True, capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_sync_completes_only_the_card_whose_pr_was_merged(self):
        merged, still_open = "https://github.com/a/b/pull/1", "https://github.com/a/b/pull/2"
        state = self.box.state()
        state["cards"] = {"project": {
            "t_merged": {"status": "blocked", "reason": WAITING + merged},
            "t_open": {"status": "blocked", "reason": WAITING + still_open},
            "t_other": {"status": "blocked", "reason": "An owner decision is missing"},
        }, "empty": {}}
        state["prs"] = {merged: {"state": "MERGED", "base": "main", "head": "dev"},
                        still_open: {"state": "OPEN", "base": "main", "head": "dev"}}
        self.box.save(state)
        result = self.box.tool("sync_merged.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cards = self.box.state()["cards"]["project"]
        self.assertEqual(cards["t_merged"]["status"], "done")
        self.assertEqual(cards["t_open"]["status"], "blocked")
        self.assertEqual(cards["t_other"]["status"], "blocked")

    def test_the_phrase_the_delivery_agent_writes_is_the_one_sync_reads(self):
        persona = (REPO / "agents" / "gutenberg" / "persona.md").read_text(encoding="utf-8")
        self.assertIn(WAITING, persona)

    def test_merge_dev_only_merges_into_dev_and_only_for_the_reviewer(self):
        to_dev, to_main = "https://github.com/a/b/pull/3", "https://github.com/a/b/pull/4"
        state = self.box.state()
        state["prs"] = {to_dev: {"state": "OPEN", "base": "dev", "head": "x"},
                        to_main: {"state": "OPEN", "base": "main", "head": "dev"}}
        self.box.save(state)
        reviewer = next(a["name"] for a in self.team if a.get("merges_dev"))
        other = next(a["name"] for a in self.team if not a.get("merges_dev"))

        self.assertEqual(self.box.tool("merge_dev.py", to_dev, profile=other).returncode, 1)
        self.assertEqual(self.box.tool("merge_dev.py", to_dev).returncode, 1)
        self.assertEqual(self.box.tool("merge_dev.py", to_main, profile=reviewer).returncode, 1)
        self.assertEqual(self.box.state()["prs"][to_dev]["state"], "OPEN")
        self.assertEqual(self.box.state()["prs"][to_main]["state"], "OPEN")

        result = self.box.tool("merge_dev.py", to_dev, profile=reviewer)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.box.state()["prs"][to_dev]["state"], "MERGED")
        self.assertEqual(self.box.state()["prs"][to_main]["state"], "OPEN")


if __name__ == "__main__":
    unittest.main()
