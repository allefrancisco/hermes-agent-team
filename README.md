# Hermes Agent Team

An operating model for working with a team of AI agents in [Hermes Agent](https://hermes-agent.nousresearch.com/docs): ten agents with defined roles, a work cycle from the request to the delivery, and the few rules Hermes leaves out for that to run on its own.

You talk to one agent, Bernstein. The others work through the kanban board and through messages between them, and you are called only when the decision is yours.

## The team

| agent | role |
|---|---|
| **Jobs** | Product: writes the plan and prepares the project |
| **Bernstein** | Orchestration: builds the map, follows the team and talks to you |
| **Socrates** | Contrarian: attacks the map before work starts |
| **Wright** | Architecture: decides the structure, and where the product runs, before implementation |
| **Lovelace** | Implementation: solves one card and opens the PR |
| **Deming** | Review: checks the PR, merges into `dev` and validates the delivery |
| **Eames** | Design: decides the screen before it is built and validates it on `dev` |
| **Turing** | Security: validates data, permissions, dependencies and network |
| **Gutenberg** | Delivery: opens the PR to `main`, and previews and changes the environments |
| **Hammurabi** | Guardian: maintains this operating model |

## The cycle

1. **Birth.** You create the project in the app and tell Bernstein the idea. He brings you Jobs's questions and the plan with acceptance criteria. With your ok, Jobs creates the repository, with `main` and `dev`, and the board.
2. **Map.** Wright decides the structure and, when there is a screen, Eames decides the layout. Bernstein builds the map and creates the issues, and Socrates critiques the map.
3. **Your ok.** Bernstein brings you the critique and the sketch of the screen. You approve or ask for changes, in the chat.
4. **Execution.** Lovelace implements each part and opens the PR against `dev`. The first part saves the project's documents (`docs/architecture.md` and `docs/interface.md`) together with the code. Deming reviews and merges into `dev`.
5. **Validation.** With everything on `dev`, Deming, Eames and Turing check the whole delivery, at the same time.
6. **Delivery.** Gutenberg opens the PR from `dev` to `main`, and Bernstein calls you to test and merge. When the delivery changes an environment, the PR says what will change, and Gutenberg changes it only after you authorize it.

`main` is yours: no agent merges into it. `dev` belongs to the team. The full rules are in [`rules.md`](rules.md).

Every card starts from a clean context: Hermes opens a new session each time an agent picks up a card. Only Bernstein keeps a long-running chat, because he is the one you talk to.

## Install

Works on Windows, Linux and macOS.

**You need:**

- [Hermes Agent](https://hermes-agent.nousresearch.com/docs) installed, with the desktop app, and your model account configured on the default agent.
- [Git](https://git-scm.com), able to push to your repositories without asking for a password.
- For projects on GitHub: the [GitHub CLI](https://cli.github.com), with `gh auth login` done.
- For projects on Azure DevOps: the [Azure CLI](https://learn.microsoft.com/cli/azure/) with the `azure-devops` extension (`az extension add --name azure-devops`), with `az login` done.
- Python 3.9 or newer.

**Steps:**

1. Clone this repository into a folder that will stay where it is: the agents store its path.
2. Choose the models: copy `templates/models.example.json` to `.local/models.json` and set the provider and model of each level (see "Adapt"). Without the file, `install.py` leaves the agents' models as they are, and a new agent has none.
3. In the folder, run `python tools/install.py`. On macOS and Linux the command is usually `python3`.
4. In the Hermes app, turn on the **Kanban** plugin for Desktop, if it is not in the menu yet.
5. Close and reopen the app. The ten agents show up in the list, with name, icon and description.

Running `install.py` again is safe: it reapplies the personas, names, icons, models, command blocks and context compression from this folder and from `.local/models.json`. Run it again after a `git pull` or after moving the folder.

**The team's skills.** Some agents carry skills learned on earlier projects, in `agents/<name>/skills/`. `install.py` only lists them. To install them, run `python tools/install.py --skills`: a skill the agent does not have is installed, and one the team delivered before and the agent left unchanged is updated. A skill the agent changed by itself is left alone, and the run says so: choose with `--replace <agent>/<skill>` to take the team's version, or `--keep-both <agent>/<skill>` to keep the agent's and add the team's as `<skill>-team`.

## Day to day

Everything you say goes to Bernstein, in the chat the app calls **"Bot Chat"** under his name. Use that chat and not a new one: only there can he reach the other agents.

### Where each thing happens

| I want to... | where |
|---|---|
| Start a project, follow it, decide, ask for a change | Bernstein's "Bot Chat" |
| See who is doing what | The app's Kanban page, on the board named after the project |
| Pick up the work on another machine | The project's open issues (work items on Azure DevOps), with their comments |
| Change a rule, a persona or a script of the team | A session in this folder. Only the guardian writes here |

### A project, from idea to delivery

1. **New project.** In the app, create a project: give it a name, attach a new folder and, under "Share with agents", check **Jobs** and **Bernstein**. Then tell Bernstein the project name, the folder and the idea. He brings you Jobs's questions and then the plan. With your ok, Jobs creates the repository, the `main` and `dev` branches and the board.
2. **Map.** Bernstein builds the map, Socrates critiques it, and Bernstein brings you both. Approve or ask for changes.
3. **Execution.** The team works on `dev` by itself: it implements, reviews and merges. You do nothing until Bernstein calls you.
4. **A decision is needed.** When a card stops waiting for you, Bernstein asks in his chat. Answer there; he writes it on the card and on the issue.
5. **Delivery.** Bernstein calls you with the link to the PR from `dev` to `main`, how to test it and the validation summary. Test it and merge on the repository host. The card completes by itself within 2 minutes.

The agents talk to you in the language you write in.

### When something does not move

- **A card in Blocked:** ask Bernstein what is missing. Blocked almost always means waiting for someone, not an error.
- **`Operating model gap:`** Bernstein tells you what stopped and why. Open a session in this folder and bring it to the guardian; when the fix is installed, tell Bernstein to unblock the card.
- **Merged, and the card did not complete within 5 minutes:** check that the routine "Sync merges with the board" exists, with `hermes cron list`.
- **After a `git pull` of this folder:** check that the clone is on `main`, then run `python tools/install.py` again.

## Adapt

- **Models:** each agent in [`agents/team.json`](agents/team.json) has a level. `deep` is for judgement: Jobs, Bernstein, Socrates, Wright, Deming, Turing and Hammurabi. `standard` is for execution: Lovelace, Eames and Gutenberg. Which model each level runs on is yours, in `.local/models.json` (outside git), copied from [`templates/models.example.json`](templates/models.example.json):
  - `levels`: the `provider`, `model` and, optionally, `reasoning_effort` of `deep` and `standard`. Give `deep` a model with good judgement, at medium effort: it does not have to be your strongest. A stronger model or a higher effort costs time on every card, and tends to test and elaborate more than the work asks for. Raise one of them only for the agent whose work came out wrong.
  - `agents` (optional): an agent that runs on something other than its level, with only the keys that differ.
  - `delegation` (optional): the routes Hammurabi can give a subagent, `simple` and `deep`, each with its provider and model. With it, `install.py` installs the official `advanced-delegation` plugin in his profile; without it, his subagents run on his own model. If you do not want routes, delete the `delegation` block.
  - Replace every value in `<...>` with your own: `install.py` and `doctor` refuse a file that still has one.
- **Names and descriptions:** [`agents/team.json`](agents/team.json).
- **How each agent works:** `agents/<name>/persona.md`.
- **Icons:** `agents/<name>/avatar.png`, a square PNG.
- **Rules of the cycle:** [`rules.md`](rules.md).

- **How the agents answer you:** write it in `.local/owner.md` (create the file; it stays outside git) and install. Every agent reads it with its persona. Write only how to answer you, never the reason or any personal data.
- **What an update overwrites:** `install.py` rewrites, in every agent, the persona, the command blocks, compression, the protection of instruction files, the board tool, the description, the name, the icon and the memory settings; and, when `.local/models.json` exists, the provider, the model, the reasoning effort and, in the guardian, the delegation plugin and its routes. It also removes from an agent a skill that has the same name as one of your own, and sets the board in your own agent: no automatic decomposition, no default assignee, at most three cards at a time and one per agent. With `--skills`, it also delivers the team's skills, never over one an agent changed. Anything else you change in the app stays. Your models survive an update only in `.local/models.json`, and how the agents answer you only in `.local/owner.md`.

After a change, run `python tools/doctor.py`. Install with `python tools/install.py` once the change is on `main`, with the clone on `main`.

## What does not travel between machines

| what | where it lives | how to recover |
|---|---|---|
| Boards and cards | In the Hermes of each machine | The GitHub issues mirror every state change |
| Chats with the agents | In the Hermes of each machine | They cannot be recovered |
| The app's project list | In the Hermes of each machine | Recreate the project in the app, pointing to the clone |
| The agents' skills | The ones Hermes ships, plus what each agent saved by itself. Nothing is copied from your own agent | `install.py --skills` on the new machine delivers the team's skills; what an agent saved by itself does not travel |

## Known limits

- **The merge block is a command block.** The commands that merge and that push to `main` are blocked in every agent, but a merge hidden inside a script gets through. The complete block is GitHub branch protection.
- **Jobs and Lovelace write instruction files without asking.** Hermes asks a person before any write to `AGENTS.md`, `CLAUDE.md`, `SOUL.md` or `.cursorrules`. A card has nobody to answer, and at the birth of a project the question stops the work. That protection is off for these two alone: Jobs writes a project's `AGENTS.md` when he prepares it, and Lovelace updates it on a card. You still see every change, because it arrives through a pull request. The switch is all or nothing: it also covers their own personas and this folder's `AGENTS.md`, which only the rules keep them away from.
- **GitHub and Azure DevOps.** Each project declares its repository host, task system, commit identity and cloud account in its own `AGENTS.md`, and `tools/project.py` checks them against the machine. The agents reach issues and pull requests through `tools/repo.py`, the same on both hosts. Any other host stops at the check.
- **On Azure DevOps a branch policy can stop the team.** The review agent completes the pull request into the team branch with your account. A policy on that branch that asks for another person's approval holds the pull request, and the script reports it. Protect the owner branch with a policy; leave the team branch without a required reviewer.
- **On Azure DevOps the team does not create the repository.** You create it empty and give its address at the birth of the project.
- **On Azure DevOps the team marks its work items** with the tag `agent-team`, and lists only those: a project that already exists keeps its own work items apart.
- **Work item texts on Azure DevOps are plain.** The team writes them as one block of text with line breaks, without formatting.
- **The guardian's delegation routes need a plugin from the Hermes catalog.** When `.local/models.json` has routes, `install.py` installs `advanced-delegation` into Hammurabi's profile, which needs network and Hermes 0.22.5 or newer. Away from the catalog the plugin is missing, the routes do nothing and his subagents run on his own model.
- **The agents keep your `.env`.** Hermes copies the default agent's `.env` into every agent it creates. The skills, the memory file and the shared memory service are kept out by `install.py`.
- **Two features use Hermes internal files,** with no official command: the agent's display name and icon. A Hermes update may require a change in `install.py`.
- **Test status:** see [`AGENTS.md`](AGENTS.md), section "What is proven".

## Contributing

| branch | what it holds | how it changes |
|---|---|---|
| `dev` | The work in progress | A direct push, after the owner's ok on the diff |
| `main` | What is approved and installed | Only a PR from `dev`. A direct push is refused |

- **Checks.** `secrets` (Gitleaks) runs on every push and every PR. On the PR to `main`, `portability` runs `doctor` and the tests on Linux, Windows and macOS. Linux and Windows must pass; macOS runs but does not hold the merge, because GitHub often has no macOS machine for it.
- **Proof in the PR.** The description of the PR to `main` says which commands ran, what they returned, and what is still not proven.
- **Install from `main` only, and keep the clone there.** The agents read `rules.md` and run `tools/` straight from your clone, so `install.py` refuses a clone on another branch, and the clone goes back to `main` right after a push to `dev`. A clone left on `dev` hands the agents work nobody approved yet.
- **Who changes this folder.** A session in this folder, the guardian, under the contract in [`AGENTS.md`](AGENTS.md).

## For maintainers

The contract for whoever changes this folder is in [`AGENTS.md`](AGENTS.md).

## License

[MIT](LICENSE).
