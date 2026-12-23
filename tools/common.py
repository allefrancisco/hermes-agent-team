"""Funcoes comuns dos scripts: achar os programas e ler o time. Sem dependencia externa."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Saida sempre em UTF-8, para o acento nao quebrar em console de outro idioma.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

# O agendador do Hermes roda com um PATH curto: acrescenta os lugares usuais.
# Eles entram no FIM: o que ja esta no PATH de quem chamou tem a preferencia.
_EXTRA = [Path.home() / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
os.environ["PATH"] = os.pathsep.join(
    [os.environ.get("PATH", "")] + [str(p) for p in _EXTRA if p.is_dir()])


def team():
    return json.loads((ROOT / "agents" / "team.json").read_text(encoding="utf-8"))


def run(program, *args, cwd=None):
    """Roda um programa do PATH e devolve o resultado, sem levantar erro."""
    exe = shutil.which(program)
    if exe is None:
        return subprocess.CompletedProcess([program, *args], 127, "", f"{program} nao encontrado no PATH")
    return subprocess.run([exe, *args], text=True, capture_output=True,
                          encoding="utf-8", errors="replace", cwd=cwd)


def hermes(*args):
    return run("hermes", *args)


def gh(*args):
    # Fora de qualquer repositorio: o gh nao mexe em branch local nem em worktree.
    return run("gh", *args, cwd=str(Path.home()))
