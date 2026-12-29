---
name: secret-leak-scan-without-printing
description: Use when checking secret leaks. Count hits, never print.
---

# Scan for leaked secret values without ever printing them

## Rules
- Never echo a secret value. Read it inside a script and print only field names, lengths and hit counts.
- Always include a **control** source where the value is known to exist (e.g. the secrets file's own git history). A scan with 0 hits everywhere and no positive control proves nothing.
- Search variants: raw, URL-encoded, HTML-escaped, base64. Unescape HTML of issue/work-item bodies before matching (Azure Boards stores HTML).

## Steps
1. Dump issues/PRs to a scratch dir with the team's repo tool (issue-view / pr-view) — one file each.
2. Write the scanner as a .py file in scratch and run it with python3 (heredoc scripts may be blocked in headless runs).
3. Sources: `git show <ref>:<file>` for docs; `git log --all -p -- . ':(exclude)<secrets file>'` for history; commit messages; issue files (raw + html.unescape).
4. Add generic patterns (AccountKey=, DefaultEndpointsProtocol, SAS sig=, PEM, Bearer, URL userinfo, long base64, IPv4, e-mail, absolute home paths). Then classify long tokens: hex 40/64 = git/sha hashes, ignore.
5. For each generic hit, print a masked context (replace user name / local part) to decide.
6. Before publishing the summary, re-run the value scan on the summary file itself.

## Git credential check without printing tokens
- `git remote get-url origin | cut -d/ -f3 | cut -d@ -f1 | grep -c ':'` → 0 means no password in URL.
- `git config --local/--global/--system --name-only --get-regexp credential` to see scope; inspect helper only by length/first word and `grep -o 'password=.{0,2}'` to tell `$(` (runtime token) from a literal.

## Dependencies
- requirements.txt may be UTF-16 (BOM `fffe`): `iconv -f UTF-16 -t UTF-8 | tr -d '\r'`.
- `uvx pip-audit -r req.txt --no-deps --disable-pip` refuses unpinned lines: drop them and report as unpinned. Use `-f json --desc on` for descriptions.
