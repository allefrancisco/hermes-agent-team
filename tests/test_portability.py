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
            self.assertEqual(config["model.default"], agent["model"])
            self.assertIn("gh pr merge", config["approvals.deny"])
            self.assertEqual(config["compression.enabled"], "true")
            self.assertEqual(config["security.protected_instruction_files"],
                             "false" if agent.get("writes_instruction_files") else "true")
        free = [a["name"] for a in self.team if a.get("writes_instruction_files")]
        self.assertEqual(free, ["lovelace"], "only the implementation agent writes AGENTS.md without asking")
        self.assertEqual(state["config"]["default"]["kanban.auto_decompose"], "false")
        self.assertEqual(len(state["cron"]), 1, "the routine must exist only once")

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

    def project(self, **changed):
        """A real git repository whose AGENTS.md is the template, filled in."""
        folder = Path(self.tmp.name) / "a project"
        if not folder.is_dir():
            folder.mkdir()
            for command in (["init", "-q"], ["remote", "add", "origin", "https://token@github.com/Owner/Repo.git"],
                            ["config", "user.email", "ana@example.com"]):
                subprocess.run(["git", *command], cwd=folder, check=True, capture_output=True)
        values = {"Repository host": "github", "Repository": "https://github.com/owner/repo", "Tasks": "github-issues",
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
                 "has no tools for the repository host": {"Repository host": "azure-devops", "Tasks": "azure-boards",
                                                          "Repository": "https://dev.azure.com/o/p/_git/r"},
                 "do not go with the host": {"Tasks": "azure-boards"},
                 "is unknown": {"Repository host": "somewhere"}}
        for finding, changed in cases.items():
            result = self.box.tool("project.py", "check", self.project(**changed))
            self.assertEqual(result.returncode, 1, finding)
            self.assertIn(finding, result.stdout)
            self.assertNotIn("token", result.stdout, "a credential in the remote must never be printed")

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
        self.assertIn("is logged into '111111111111'", result.stdout)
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
