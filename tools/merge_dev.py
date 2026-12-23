#!/usr/bin/env python3
"""Faz o merge em dev de uma PR aprovada na revisao. So o agente revisor usa.

Uso:
  python tools/merge_dev.py URL_DA_PR

Confere que a PR esta aberta e que o destino dela e a branch dev, faz o merge
(squash), apaga a branch da PR no remoto e confirma no GitHub que o merge
entrou. Recusa qualquer PR com outro destino: a main e do owner.
Saida 0: merge feito e confirmado. Saida 1: recusado, com o motivo.
"""

import json
import os
import re
import sys

from common import gh, team

TEAM_BRANCH = "dev"
PR_URL = re.compile(r"^https://github\.com/[^\s/]+/[^\s/]+/pull/\d+$")


def refuse(reason):
    print(f"recusado: {reason}", file=sys.stderr)
    sys.exit(1)


def pr_info(url):
    out = gh("pr", "view", url, "--json", "state,baseRefName,headRefName")
    if out.returncode != 0:
        refuse(f"nao consegui ler a PR: {(out.stderr or out.stdout).strip()}")
    return json.loads(out.stdout)


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if sys.argv[1:] in (["-h"], ["--help"]) else 1)
    url = sys.argv[1]
    if not PR_URL.match(url):
        refuse("passe a URL completa da PR")
    reviewers = [a["name"] for a in team() if a.get("merges_dev")]
    profile = os.environ.get("HERMES_PROFILE", "")
    if profile not in reviewers:
        refuse(f"so o agente revisor ({', '.join(reviewers)}) faz merge em {TEAM_BRANCH}; "
               f"este agente e '{profile or 'desconhecido'}'")

    info = pr_info(url)
    if info["baseRefName"] != TEAM_BRANCH:
        refuse(f"o destino da PR e '{info['baseRefName']}': este script so faz merge em {TEAM_BRANCH}")
    if info["state"] != "OPEN":
        refuse(f"a PR nao esta aberta: {info['state']}")

    merged = gh("pr", "merge", url, "--squash", "--delete-branch")
    if merged.returncode != 0:
        refuse(f"o merge falhou: {(merged.stderr or merged.stdout).strip()}")
    if pr_info(url)["state"] != "MERGED":
        refuse("o GitHub nao confirma o merge")
    print(f"merge em {TEAM_BRANCH} feito e confirmado: {url} (branch {info['headRefName']} apagada no remoto)")


if __name__ == "__main__":
    main()
