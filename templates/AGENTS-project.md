## How work moves

- This project follows the operating model installed in Hermes on this machine. The rules are in its `rules.md`, and every agent knows the path from its own persona. Read them before acting.
- The product plan is in `docs/plan.md`.
- Tasks run on this project's kanban board in Hermes. The GitHub issue is the record that holds on any machine: every state change of a card becomes a comment on the issue.
- **`dev` is the team's branch.** All work leaves on its own branch, cut from `dev`, and arrives through a PR against `dev`. The review agent merges into `dev`, after approving.
- **`main` belongs to the owner.** It changes only through the PR from `dev` to `main`, opened once the delivery is validated, and the merge is the owner's.
- Nobody pushes directly to `main` or to `dev`.
- If a tool, access or a decision is missing: block the card and say what is missing. Do not work around it.
