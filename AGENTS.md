# Hermes Agent Team: the maintainer's contract

This folder is the **operating model**: the agents' personas, the rules of the cycle and the scripts that install everything in Hermes. Whoever opens a session here acts as the **guardian** and is the only one who writes in this folder. The **owner** is the person who asks and approves. This repository has two owners, with the same authority: wherever this file says the owner, either one counts.

## How a change happens

1. **Request or proposal.** A request comes from an owner. A proposal comes from the guardian, out of what got stuck in a project, and the guardian says where it came from.
2. **Diff.** Build the change on a copy of `dev`, outside this clone: the agents read `rules.md` and run `tools/` straight from this folder, and it stays on `main`.
3. **Checks.** Run `python tools/doctor.py` and `python -m unittest discover -s tests`. Ready when both exit 0.
4. **Ok and commit.** Show the diff to the owner who asked, on the machine where it was built, and wait for that owner's ok. Then switch this clone to `dev`, commit, run `python tools/doctor.py` again, which reads the message you just wrote, push `dev`, and switch back to `main` at once.
5. **PR from `dev` to `main`.** The description carries the proof: the commands run and what they returned, and what is still not proven. The checks run on this PR; it merges when the required ones pass. `main` accepts nothing but a PR.
6. **Install from `main`.** After the merge, update the clone on `main` and run `python tools/install.py`, which refuses a clone on any other branch. Then bring `dev` up to `main` without leaving `main`: `git push origin main:dev`.

## The commit

```
type(scope): what changed

Request (@<GitHub handle of the owner who asked>): "<the request, in that owner's words>"
Why: <the reason, in one or two sentences>
```

For a proposal, `Request` gives way to `Proposal: <what the guardian proposed, and where it came from>`.

The message is public. `Request` quotes the owner's words without anything personal: leave out the part that is about the owner, and keep it out of this repository. `doctor` reads the message of every commit not pushed yet and reports a private name or a machine path in it.

## What lives where

| place | content |
|---|---|
| `rules.md` | The rules of the cycle, read by every agent |
| `agents/team.json` | The team: identifier, display name, level (`deep` or `standard`) and description; who delegates. No model: that is personal |
| `.local/models.json` | Outside git, one per machine: the provider, model and reasoning effort of each level, the agents that run on another model, and the guardian's delegation routes. `install.py` reads it; without it the models are left as they are |
| `agents/<name>/persona.md` | How the agent works. `install.py` replaces the marks `{{OPERATING_MODEL}}` and `{{PYTHON}}`, and removes the comment at the top, which tells people where the agent's name comes from |
| `agents/<name>/avatar.png` | The agent's icon |
| `agents/<name>/skills/<skill>/` | A skill the team carries for that agent, harvested from a project. `install.py --skills` delivers it |
| `templates/` | The section that goes into each project's `AGENTS.md`, and `models.example.json`, the format of `.local/models.json` |
| `tools/` | Python scripts, standard library only, for Windows, Linux and macOS |
| `tools/host.py` | The one file that knows each repository host's program. A new host is added there, with its imitation in `tests/fake_cli.py` |
| `tools/repo.py` | The agents' one door to issues and pull requests, the same on every host |
| `tools/project.py` | Reads the section each project declares and compares it with the machine |
| `tests/` | The portability proof: the scripts running against a fake Hermes and a fake GitHub |
| `.github/workflows/` | Continuous integration: `secrets` runs Gitleaks over the whole history on every push and every PR; `portability` runs `doctor` and the tests on Windows, Linux and macOS on every PR to `main` and on demand. Linux and Windows are required on `main`; macOS runs and does not hold the merge |

## Rules of this folder

- **Hermes first.** Use what Hermes already provides: the app, projects, the board, the agents' chats and messages. Add a script, a rule or a step only to cover a gap Hermes leaves, and name the gap. Propose the smallest change that solves the request.
- **English.** Every file in this folder is written in English: documents, personas, comments and script messages. The owner may write in another language; the repository does not. The agents answer each owner in the owner's language, as `rules.md` says.
- **The team and the projects stay apart.** No file here names a project, and no tool here depends on anything outside this folder: not on a skill, a memory or a server of the owner's own Hermes. What is specific to a project lives in the section "Hermes Agent Team" of that project's `AGENTS.md`, read by `tools/project.py`. `install.py` keeps the owner's skills and memory out of the agents, and `doctor` checks it.
- **Public.** The repository is open: no file carries a private name, a machine path, a secret or a project name. `doctor` checks the paths and the names listed in `.local/names.txt`, which stays outside git.
- **Three systems.** A new script is Python with no dependency. Build paths with `pathlib`, and find programs through the PATH.
- **Portability has two checks.** `doctor` reads the files and blocks whatever ties the folder to one machine or one system. The `tests/` folder runs the scripts for real, against a fake Hermes and a fake GitHub, and continuous integration repeats that on Windows, Linux and macOS on every PR to `main`. A script that starts using a new Hermes command gets its imitation in `tests/fake_cli.py` and a test.
- **Fixed phrases are a contract.** The scripts read some phrases the agents write, such as `Waiting for the owner's merge`. Change one only together with the persona, the script and the test that use it.
- **What the agents must know about the owner lives in `.local/owner.md`,** outside git: only how the owner wants to be answered, never the reason or any personal data. `install.py` adds it to every agent's persona on this machine. It is about the owner, never about a project. Nothing personal goes into a file of this repository.
- **Personas change here.** Each agent's `SOUL.md` in Hermes is generated by `install.py`: edit `persona.md` and install.
- **The team says the level, the machine says the model.** `agents/team.json` gives each agent `deep` or `standard`, and nothing here names a model or a provider. Each owner sets them in `.local/models.json`, from `templates/models.example.json`. `doctor` checks the format of both.
- **The guardian writes only in this folder.** The guardian reads projects to check.
- **What the agents learn comes through here.** Hermes saves skills in each agent's profile, outside git and on one machine. At the end of each project the guardian reads them. A skill that serves any project, with no machine path, resource identifier, project detail or owner preference, goes by diff to `agents/<name>/skills/<skill>/`, and travels to every owner with `install.py --skills`. A lesson that changes how the team works becomes a rule or a persona line instead. A skill that is personal, belongs to one project or works around a rule stays on the machine. Archiving or changing a skill in a profile needs the owner's ok.
- **Merging two versions of a skill is the guardian's work.** `install.py` never merges: when an agent changed a skill the team delivered, it keeps the agent's version and the owner chooses `--replace` or `--keep-both`. What the agent learned reaches the team's version by a diff here.

## What is proven

| piece | status |
|---|---|
| Install into an empty Hermes, with the clone in another folder | Tested on macOS |
| Scripts on Windows, Linux and macOS, against a fake Hermes and a fake GitHub | Tested by continuous integration on every PR to `main` |
| Install into a real Hermes on Windows and on Linux | Not tested |
| Plan, map, critique, implementation, review and mirrored issue | Ran on a real project, with the previous cycle (PR straight to `main`) and the personas in Portuguese |
| Routine that completes the card after the owner's merge | Ran on a real project, with the phrase in Portuguese |
| Each run of a card opens a new session, with no earlier context | Observed on real projects |
| Automatic context compression turned on by `install.py` | Setting applied on macOS; no card has run long enough to trigger it |
| The personas in English | Not tested |
| `dev` and `main` branches, with the review agent merging into `dev` | Not tested |
| A finished card waking the orchestrator in his chat | Not tested |
| A message from the orchestrator to another agent, with the reply waking him | Ran once, read-only, between Bernstein and Jobs |
| The birth of a project with the owner talking only to the orchestrator | Not tested |
| Validation of the delivery on `dev` and PR from `dev` to `main` | Not tested |
| The project's documents: decided on the cards of `wright` and `eames`, saved with the first issue | Not tested |
| The owner seeing the sketch of the screen before implementation | Not tested |
| `jobs` stopping at birth when the host or the task system is not GitHub | Not tested |
| Agents without the owner's skills, memory file and shared memory service | Applied on macOS to the ten agents and checked by `doctor`; no card has run since |
| `tools/project.py` comparing the project's section with the remote and the commit e-mail | Tested on every PR to `main`, against a real git repository |
| `tools/repo.py`, `merge_dev.py` and `sync_merged.py` on GitHub and on Azure DevOps | Tested on every PR to `main`, against a fake `gh` and a fake `az` |
| The same scripts against a real Azure DevOps project: creating work items, comments and pull requests, completing into the team branch | Not tested |
| The agents using `repo.py` instead of the host's own program | Not tested |
| The birth of an existing project: `jobs` adding to a repository that already has files and branches | Not tested |
| `tools/project.py --cloud` comparing the declared account with the one logged in | Tested against fake cloud tools only |
| The agents running the check before acting, and `jobs` filling the section at birth | Not tested |
| `doctor` reading the message of a commit not pushed yet | Tested on every PR to `main`, against a real git repository with a local remote |
| The agents answering the owner as `.local/owner.md` asks, without knowing the reason | Not tested |
| The blocks on the commands that change an environment: destroying in every agent, changing in all but the delivery agent | The installation is tested against a fake Hermes on every PR to `main`. The patterns were tried once against Hermes' own matcher, with the command alone, after `cd`, with a variable in front, in a subshell and by its full path; no agent has been stopped by them yet |
| A delivery that creates or changes an environment: `infra/` written and reviewed without touching a cloud, the preview in the PR to `main`, the card "Publish" | Not tested |
| The delivery agent changing an environment only with the owner's authorization on the card, and only what was previewed | Not tested |
| The orchestrator deciding what "Who decides" leaves to the team, and holding the questions that stop nothing for the next ok | Not tested with the agents; a read-only rehearsal of the text classified 14 situations as expected |
| `install.py` setting each agent's provider, model and effort from its level in `.local/models.json`, leaving them alone without the file, and the guardian's routes only when the file has them | Tested on every PR to `main`, against a fake Hermes |
| The reasoning effort set per profile reaching an agent opened by the board | Not tested |
| A subagent on each of the guardian's two routes, `simple` and `deep` | Ran on a real Hermes, in a scratch profile: one task per route, each result naming its route |
| This folder on `dev` and `main`: `main` refusing a direct push, the required checks holding the PR, macOS not holding the merge | Not tested |
| `sync_merged.py` closing the work items of a merged PR on Azure DevOps | Tested on every PR to `main`, against a fake `az`. The real output of `az repos pr work-item list` was checked on a real PR and carries `id` and `fields.System.State`, as the code expects. The closing itself has not run against a real Azure DevOps project |
| `repo.py pr-view` giving the description and the comments of a PR | Tested on every PR to `main`, against a fake `gh` and a fake `az` |
| An unassigned card holding the cards under it, without running and without an alarm | Read in the Hermes code and checked once on a scratch board: the card stayed `ready` and unclaimed, the dispatcher listed it as unassigned, no diagnostic, and completing it by hand worked. The orchestrator doing it on a project: not tested |
| A card blocking with what it measured instead of waiting; the orchestrator naming every invented wait at the map's ok; scripts run from a file | Not tested |
| `install.py --skills`: installing, updating and leaving alone a skill the agent changed | Tested on every PR to `main`, against a fake Hermes |
| Cards running in parallel: independent cards together, three at a time and one per agent, a conflict sent back to its author | Not tested. The limits are set by `install.py`; the proof is the next project |

Update this table when a piece is proven or breaks.
