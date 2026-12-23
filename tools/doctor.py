#!/usr/bin/env python3
"""Confere esta pasta antes de um commit ou depois de um clone.

Uso:
  python tools/doctor.py

Confere o time (agents/team.json, persona e icone de cada agente) e as regras
de portabilidade, que valem para Windows, Linux e macOS:
  - nenhum arquivo traz caminho de uma maquina, nome proprio ou "~/";
  - nenhum script de shell: script e Python, so com a biblioteca padrao;
  - nenhum script chama o shell nem monta comando com o nome do Python fixo;
  - nome de arquivo sem espaco, sem acento e sem duplicata que so muda a caixa;
  - todo texto em UTF-8.
A prova de que os scripts rodam nos tres sistemas e a pasta tests/, que a
integracao continua roda a cada envio. Aqui ficam so as regras que da para
conferir lendo os arquivos.
Saida 0: tudo certo. Saida 1: ha achado, listado na tela.
"""

import ast
import py_compile
import re
import sys

from common import ROOT, run, team

KNOWN_MARKS = {"{{OPERACAO}}", "{{PYTHON}}"}
MACHINE_PATH = re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\", re.IGNORECASE)
HOME_SHORTHAND = re.compile(r"(^|[\s`\"'(])~/")
FIXED_PYTHON = re.compile(r"(^|[\s`\"'(])python3? +[\w./{-]+\.py")
SHELL_SCRIPT = {".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9._/-]+$")
TEXT = {".md", ".py", ".json", ".txt", ".yml", ".yaml", ""}
LOCAL_MODULES = {"common", "fake_cli"}
# Documentos que ensinam o comando a uma pessoa podem escrever "python tools/x.py".
HUMAN_DOCS = {"README.md", "AGENTS.md"}
findings = []


def repo_files():
    listed = run("git", "ls-files", "--cached", "--others", "--exclude-standard", cwd=str(ROOT))
    names = listed.stdout.splitlines() if listed.returncode == 0 else []
    return [ROOT / n for n in names if (ROOT / n).is_file()]


def private_names():
    """Nomes proprios desta maquina, um por linha, em .local/names.txt (fora do git)."""
    path = ROOT / ".local" / "names.txt"
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def check_team():
    for agent in team():
        folder = ROOT / "agents" / agent["name"]
        for key in ("name", "display", "model", "description"):
            if not agent.get(key):
                findings.append(f"team.json: {agent.get('name', '?')} sem '{key}'")
        if not re.match(r"^[a-z][a-z0-9]*$", agent["name"]):
            findings.append(f"team.json: '{agent['name']}' deve ter so minusculas e numeros")
        if not (folder / "persona.md").is_file():
            findings.append(f"{agent['name']}: falta persona.md")
            continue
        if not (folder / "avatar.png").is_file():
            findings.append(f"{agent['name']}: falta avatar.png")
        marks = set(re.findall(r"\{\{[A-Z_]+\}\}", (folder / "persona.md").read_text(encoding="utf-8")))
        for mark in sorted(marks - KNOWN_MARKS):
            findings.append(f"{agent['name']}: marca desconhecida {mark} na persona")
    if sum(1 for a in team() if a.get("merges_dev")) != 1:
        findings.append("team.json: exatamente um agente deve ter merges_dev")


def check_python(rel, path):
    try:
        py_compile.compile(str(path), doraise=True)
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (py_compile.PyCompileError, SyntaxError) as error:
        findings.append(f"{rel}: erro de sintaxe: {error}")
        return
    stdlib = getattr(sys, "stdlib_module_names", None)
    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules = [node.module or ""]
        for module in modules:
            top = module.split(".")[0]
            if stdlib is not None and top not in stdlib and top not in LOCAL_MODULES:
                findings.append(f"{rel}:{node.lineno}: importa '{top}', que nao e da biblioteca padrao")
        if isinstance(node, ast.keyword) and node.arg == "shell" and getattr(node.value, "value", None) is True:
            findings.append(f"{rel}:{node.value.lineno}: chama o shell (shell=True)")
        if isinstance(node, ast.Attribute) and node.attr in ("system", "popen") \
                and getattr(node.value, "id", "") == "os":
            findings.append(f"{rel}:{node.lineno}: chama o shell (os.{node.attr})")


def check_files():
    names = private_names()
    files = repo_files()
    seen = {}
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        if not SAFE_NAME.match(rel):
            findings.append(f"{rel}: nome com espaco, acento ou simbolo")
        if rel.lower() in seen:
            findings.append(f"{rel}: so muda a caixa em relacao a {seen[rel.lower()]}")
        seen[rel.lower()] = rel
        if path.suffix.lower() in SHELL_SCRIPT:
            findings.append(f"{rel}: script de shell; escreva em Python")
        if path.suffix == ".py":
            check_python(rel, path)
        if path.suffix not in TEXT:
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            findings.append(f"{rel}: nao esta em UTF-8")
            continue
        if rel == "tools/doctor.py":
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if MACHINE_PATH.search(line):
                findings.append(f"{rel}:{number}: caminho de uma maquina")
            if HOME_SHORTHAND.search(line):
                findings.append(f"{rel}:{number}: usa '~/', que nao vale em todo sistema")
            if rel not in HUMAN_DOCS and path.suffix == ".md" and FIXED_PYTHON.search(line):
                findings.append(f"{rel}:{number}: comando com o nome do Python fixo; use a marca {{{{PYTHON}}}}")
            for name in names:
                if name.lower() in line.lower():
                    findings.append(f"{rel}:{number}: nome proprio '{name}'")
    if not any(f.relative_to(ROOT).as_posix().startswith(".github/workflows/") for f in files):
        findings.append("falta a integracao continua em .github/workflows/")


def main():
    if len(sys.argv) > 1:
        print(__doc__)
        sys.exit(0 if sys.argv[1] in ("-h", "--help") else 1)
    check_team()
    check_files()
    for program in ("hermes", "gh", "git"):
        if run(program, "--version").returncode != 0:
            print(f"aviso: o programa '{program}' nao foi encontrado nesta maquina")
    if findings:
        for finding in findings:
            print(finding)
        print("doctor: ha achados")
        sys.exit(1)
    print("doctor: ok")


if __name__ == "__main__":
    main()
