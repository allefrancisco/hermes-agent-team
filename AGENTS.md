# Operação: o contrato de quem mantém

Esta pasta é o **modelo de operação**: as personas dos agentes, as regras do ciclo e os scripts que instalam tudo no Hermes. Quem abre uma sessão aqui age como o **guardião** e é o único que grava nesta pasta. O **owner** é a pessoa que pede e aprova.

## Como uma mudança acontece

1. **Pedido ou proposta.** O pedido vem do owner. A proposta nasce do guardião, a partir do que travou num projeto, e ele diz de onde tirou.
2. **Diff.** Monte a mudança.
3. **Doctor.** Rode `python tools/doctor.py`. Pronto com saída 0.
4. **Ok e commit.** Mostre o diff ao owner e espere o ok dele. Depois, commit e push.
5. **Instalar.** Rode `python tools/install.py`, para os agentes desta máquina receberem a mudança.

## O commit

```
tipo(escopo): o que mudou

Request: "<o pedido, nas palavras do owner>"
Why: <o motivo, em uma ou duas frases>
```

Na proposta, `Request` dá lugar a `Proposal: <o que o guardião propôs, e de onde veio>`.

## O que mora onde

| lugar | conteúdo |
|---|---|
| `rules.md` | As regras do ciclo, lidas por todo agente |
| `agents/team.json` | O time: identificador, nome exibido, modelo e descrição |
| `agents/<nome>/persona.md` | Como o agente trabalha. As marcas `{{OPERACAO}}` e `{{PYTHON}}` são trocadas pelo `install.py` |
| `agents/<nome>/avatar.png` | O ícone do agente |
| `templates/` | O trecho que entra no `AGENTS.md` de cada projeto |
| `tools/` | Scripts em Python, só com a biblioteca padrão, para Windows, Linux e macOS |
| `tests/` | A prova de portabilidade: os scripts rodando contra um Hermes e um GitHub de mentira |
| `.github/workflows/` | A integração contínua, que roda o `doctor` e os testes nos três sistemas |

## Regras desta pasta

- **Público.** O repositório é aberto: nenhum arquivo traz nome próprio, caminho de uma máquina, segredo ou nome de projeto. O `doctor` confere os caminhos e os nomes listados em `.local/names.txt`, que fica fora do git.
- **Três sistemas.** Script novo é Python sem dependência. Caminho se monta com `pathlib`, e programa se acha pelo PATH.
- **A portabilidade tem duas conferências.** O `doctor` lê os arquivos e barra o que prende a pasta a uma máquina ou a um sistema. A pasta `tests/` roda os scripts de verdade, contra um Hermes e um GitHub de mentira, e a integração contínua repete isso em Windows, Linux e macOS a cada envio. Script que passa a usar um comando novo do Hermes ganha a imitação dele em `tests/fake_cli.py` e um teste.
- **Envio só com as duas conferências verdes.** Antes do commit: `python tools/doctor.py` e `python -m unittest discover -s tests`. Depois do push: a integração contínua.
- **Persona muda aqui.** O `SOUL.md` de cada agente no Hermes é gerado pelo `install.py`: edite o `persona.md` e instale.
- **O guardião grava só nesta pasta.** Ele lê projetos para conferir.

## O que está provado

| peça | estado |
|---|---|
| Instalação numa instalação vazia do Hermes, com o clone em outra pasta | Testado no macOS |
| Scripts em Windows, Linux e macOS, contra um Hermes e um GitHub de mentira | Testado a cada envio, pela integração contínua |
| Instalação num Hermes de verdade em Windows e em Linux | Não testado |
| Plano, mapa, crítica, implementação, revisão e issue espelhada | Rodou num projeto real, com o ciclo anterior (PR direto para a `main`) |
| Rotina que conclui o cartão depois do merge do owner | Rodou num projeto real |
| Branches `dev` e `main`, com merge em `dev` pelo agente revisor | Não testado |
| Cartão concluído acordar o orquestrador na conversa dele | Não testado |
| Validação da entrega em `dev` e PR de `dev` para `main` | Não testado |

Atualize esta tabela quando uma peça for provada ou quebrar.
