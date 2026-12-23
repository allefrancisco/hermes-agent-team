#!/usr/bin/env python3
"""Instala ou atualiza o time de agentes no Hermes desta maquina.

Uso:
  python tools/install.py            instala ou atualiza
  python tools/install.py --help     mostra este texto

Para cada agente de agents/team.json: cria o agente se nao existe e grava a
persona, o nome exibido, a descricao, o modelo, o icone e as travas de comando.
Depois desliga a decomposicao automatica do quadro e cria a rotina que conclui
o cartao da entrega quando o owner faz o merge.

Roda em Windows, Linux e macOS, so com a biblioteca padrao do Python.
Rodar de novo e seguro: reaplica o que esta nesta pasta.
Saida 0: tudo aplicado. Saida 1: algum passo falhou, listado na tela.
"""

import shutil
import sys
from pathlib import Path

from common import ROOT, hermes, team

ROUTINE = "Sincronizar merges com o quadro"
BRIDGE = "sync_merges.py"

# Barrados em todo agente: merge, aprovacao, envio forcado e envio a main.
# O merge em dev passa pelo merge_dev.py, que recusa outro destino.
DENY = ('["gh pr merge*", "gh pr review*", "gh api*pulls*merge*", "git push*--force*", '
        '"git push* -f*", "git push*:main*", "git push*:master*", "git push origin main*", '
        '"git push origin master*", "gh repo delete*"]')

failures = []


def step(label, result):
    if result.returncode != 0:
        failures.append(f"{label}: {(result.stderr or result.stdout).strip()[:200]}")
    return result.returncode == 0


def profile_dir(name):
    """Pasta do agente, lida do proprio Hermes (muda de lugar conforme o sistema)."""
    shown = hermes("profile", "show", name)
    for line in shown.stdout.splitlines():
        if line.strip().startswith("Path:"):
            return Path(line.split(":", 1)[1].strip())
    return None


def render(text):
    return (text.replace("{{OPERACAO}}", ROOT.as_posix())
                .replace("{{PYTHON}}", Path(sys.executable).as_posix()))


def set_display_name(folder, shown):
    """Nome exibido no app. O identificador do agente continua em minusculas."""
    meta = folder / "profile.yaml"
    lines = meta.read_text(encoding="utf-8").splitlines() if meta.exists() else []
    lines = [line for line in lines if not line.startswith("display_name:")]
    if not any("hermes-bots" in line for line in lines):
        lines += ["ui_meta:", "  hermes-bots: {}"]
    lines.append(f"display_name: {shown}")
    meta.write_text("\n".join(lines) + "\n", encoding="utf-8")


def install_agent(agent):
    name = agent["name"]
    source = ROOT / "agents" / name
    folder = profile_dir(name)
    if folder is None:
        if not step(f"{name}: criar", hermes("profile", "create", name, "--clone", "--no-alias")):
            return
        folder = profile_dir(name)
        print(f"{name}: criado")
    if folder is None or not folder.is_dir():
        failures.append(f"{name}: nao achei a pasta do agente")
        return

    soul = folder / "SOUL.md"
    if soul.is_symlink():
        soul.unlink()
    soul.write_text(render((source / "persona.md").read_text(encoding="utf-8")), encoding="utf-8")

    step(f"{name}: modelo", hermes("-p", name, "config", "set", "model.default", agent["model"]))
    step(f"{name}: travas", hermes("-p", name, "config", "set", "approvals.deny", DENY))
    step(f"{name}: descricao", hermes("profile", "describe", name, "--text", agent["description"]))
    step(f"{name}: ferramentas do quadro", hermes("-p", name, "tools", "enable", "kanban"))
    set_display_name(folder, agent["display"])

    avatar = source / "avatar.png"
    if avatar.is_file():
        assets = folder / "assets"
        assets.mkdir(exist_ok=True)
        for old in assets.glob("avatar.*"):
            old.unlink()
        shutil.copyfile(avatar, assets / "avatar.png")
    print(f"{name}: {agent['display']} | {agent['model']}")


def install_routine():
    home = profile_dir("default")
    if home is None:
        failures.append("rotina: nao achei a pasta do Hermes")
        return
    scripts = home / "scripts"
    scripts.mkdir(exist_ok=True)
    target = (ROOT / "tools" / "sync_merged.py").as_posix()
    (scripts / BRIDGE).write_text(
        "# Ponte para o script do modelo de operacao. Gerado por tools/install.py.\n"
        "import subprocess\n"
        "import sys\n"
        f'sys.exit(subprocess.call([sys.executable, r"{target}"]))\n', encoding="utf-8")
    if ROUTINE in hermes("cron", "list").stdout:
        print("rotina: ja existe")
    elif step("rotina: criar", hermes("cron", "create", "every 2m", "--name", ROUTINE,
                                      "--script", BRIDGE, "--no-agent", "--deliver", "local")):
        print("rotina: criada")


def main():
    if len(sys.argv) > 1:
        print(__doc__)
        sys.exit(0 if sys.argv[1] in ("-h", "--help") else 1)
    if hermes("--version").returncode != 0:
        print("o comando hermes nao foi encontrado: instale o Hermes antes", file=sys.stderr)
        sys.exit(1)
    for agent in team():
        install_agent(agent)
    # Quem monta o mapa e o orquestrador: o quadro nao decompoe cartao sozinho.
    step("quadro: decomposicao automatica", hermes("config", "set", "kanban.auto_decompose", "false"))
    install_routine()
    if failures:
        print("\nfalhou:")
        for failure in failures:
            print(f"  {failure}")
        sys.exit(1)
    print("\ninstalado. Feche e abra o app do Hermes para ver os agentes.")


if __name__ == "__main__":
    main()
