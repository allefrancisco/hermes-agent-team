#!/usr/bin/env python3
"""Conclui os cartoes de entrega cuja PR o owner ja fez merge.

Uso:
  python tools/sync_merged.py                confere todos os quadros
  python tools/sync_merged.py QUADRO         confere um quadro
  python tools/sync_merged.py --dry-run      so mostra o que faria

O agente de entrega deixa o cartao bloqueado com o motivo
"Entrega validada. Aguarda o merge do owner: <link da PR>". O merge e o ato do
owner, feito onde ele quiser. Este script le os cartoes bloqueados, pergunta ao
GitHub o estado da PR de cada um e conclui o cartao quando o merge esta feito.
Ele nunca faz merge.

A rotina criada pelo install.py roda este script a cada 2 minutos. Ele so
imprime quando algo aconteceu, para a rotina ficar em silencio no resto do tempo.
Saida 0: conferido. Saida 1: algum passo falhou.
"""

import json
import re
import sys

from common import gh, hermes

WAITING = re.compile(r"Aguarda o merge do owner", re.IGNORECASE)
PR_URL = re.compile(r"https://github\.com/[^\s/]+/[^\s/]+/pull/\d+")


def boards():
    """Slugs dos quadros, lidos da listagem do Hermes."""
    listed = hermes("kanban", "boards", "list", "--json")
    if listed.returncode != 0:
        return []
    return [board["slug"] for board in json.loads(listed.stdout or "[]")]


def kanban(board, *args):
    return hermes("kanban", "--board", board, *args)


def block_reason(board, task_id):
    """Motivo do bloqueio mais recente do cartao, ou texto vazio."""
    shown = kanban(board, "show", task_id, "--json")
    if shown.returncode != 0:
        return ""
    blocked = [e for e in json.loads(shown.stdout).get("events", []) if e.get("kind") == "blocked"]
    if not blocked:
        return ""
    payload = blocked[-1].get("payload") or {}
    return str(payload.get("reason", "")) if isinstance(payload, dict) else str(payload)


def sync(board, dry_run):
    listed = kanban(board, "list", "--status", "blocked", "--json")
    if listed.returncode != 0:
        print(f"[{board}] falhou ao ler o quadro: {listed.stderr.strip()}")
        return False
    tasks = json.loads(listed.stdout or "[]")
    tasks = tasks.get("tasks", tasks) if isinstance(tasks, dict) else tasks
    ok = True
    for task in tasks:
        task_id = task["id"]
        reason = block_reason(board, task_id)
        if not WAITING.search(reason):
            continue
        found = PR_URL.search(reason)
        if not found:
            print(f"[{board}] {task_id}: aguarda o merge, mas o motivo nao traz o link da PR")
            ok = False
            continue
        url = found.group(0)
        state = gh("pr", "view", url, "--json", "state", "--jq", ".state")
        if state.returncode != 0:
            print(f"[{board}] {task_id}: nao consegui ler {url}: {state.stderr.strip()}")
            ok = False
            continue
        if state.stdout.strip() != "MERGED":
            if dry_run:
                print(f"[{board}] {task_id}: aguarda o merge do owner ({url})")
            continue
        if dry_run:
            print(f"[{board}] {task_id}: merge feito em {url}; concluiria o cartao")
            continue
        done = kanban(board, "complete", task_id, "--summary", f"Merge feito pelo owner: {url}")
        if done.returncode != 0:
            print(f"[{board}] {task_id}: merge feito, mas o cartao nao concluiu: "
                  f"{(done.stderr or done.stdout).strip()}")
            ok = False
            continue
        print(f"[{board}] {task_id}: merge feito em {url}; cartao concluido")
    return ok


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry_run = "--dry-run" in sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if len(args) > 1:
        print(__doc__)
        sys.exit(1)
    results = [sync(board, dry_run) for board in (args or boards())]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
