# <Project name>

## Product

<What it is and who it is for, in three lines at most. What goes in, what stays out and the acceptance criteria are in `docs/plan.md`, and only there.>

## Hermes Agent Team

What the team needs to know about this project, one value per line. The team's scripts read these lines: keep each name as it is and change only the value. Never write a secret or a path of one machine here. This section changes only by a decision of the owner.

- Repository host: <github or azure-devops>
- Repository: <the address of the repository, as the `origin` remote has it>
- Tasks: <github-issues with github, azure-boards with azure-devops>
- Work item type: <on azure-devops, the type the team creates, such as Task or Issue; remove the line on github>
- Team branch: <dev, or the branch the team integrates on>
- Owner branch: <main, or the branch only the owner merges into>
- Commit identity: <who signs the commits and the integrations of this project, written as: Name <e-mail>>
- Cloud: <none, aws, azure or gcp>
- Cloud account: <the account, subscription or project number the team may act in; remove the line when there is no cloud>
- Cloud region: <the region; remove the line when there is no cloud>
- Secrets: <where the secrets live, never their value; "none" when there are none>

## Limits

What the team does not do without the owner's decision written on the card. This section changes only by a decision of the owner, in the owner's words.

- <"Nothing beyond the list in the rules", or what the owner said: the account or subscription and the resource group the team may act in, the spending ceiling, the personal data involved, where secrets live.>

## Documents

| document | what it holds | it exists when |
|---|---|---|
| `docs/plan.md` | The product: the goal, what is in, what is out, the acceptance criteria | Always |
| `docs/architecture.md` | The structural decisions, each with its reason and the alternative discarded, and how to run and test | From the first delivery |
| `docs/interface.md` | The screen decisions, with a sketch for each width | The product has a screen |
| `docs/operations.md` | The environments, how to publish, where the logs are, what to do when it fails | Something is published |
| `docs/deliveries/<delivery>.md` | What one delivery does that is not the product: a migration, a cleanup, a check | That delivery needs it |
| `infra/` | The environments as code | A card creates one |

These documents describe the product, except `docs/deliveries/`. A document that is not there yet has nothing to say. Do not create it empty.

## How work moves

- This project follows the operating model installed in Hermes on this machine. The rules are in its `rules.md`, and every agent knows the path from its own persona. Read them before acting.
- The product plan is in `docs/plan.md`.
- Tasks run on this project's kanban board in Hermes. The issue in the task system named above is the record that holds on any machine: every state change of a card becomes a comment on the issue.
- **`dev` is the team's branch.** All work leaves on its own branch, cut from `dev`, and arrives through a PR against `dev`. The review agent merges into `dev`, after approving.
- **`main` belongs to the owner.** It changes only through the PR from `dev` to `main`, opened once the delivery is validated, and the merge is the owner's.
- Nobody pushes directly to `main` or to `dev`.
- If a tool, access or a decision is missing: block the card and say what is missing. Do not work around it.
