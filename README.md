# Operação: um time de agentes para o Hermes

Um modelo de operação para trabalhar com um time de agentes de IA no [Hermes Agent](https://hermes-agent.nousresearch.com/docs): dez agentes com função definida, um ciclo de trabalho do pedido até a entrega, e as poucas regras que faltam ao Hermes para isso andar sozinho.

Você conversa com dois agentes. Os outros trabalham pelo quadro kanban, e você só é chamado quando a decisão é sua.

## O time

| agente | função |
|---|---|
| **Paula** | Produto: entrevista você, escreve o plano e prepara o projeto |
| **Otávio** | Orquestração: monta o mapa, acompanha o time e fala com você |
| **Caio** | Contraditório: ataca o mapa antes de o trabalho começar |
| **Alice** | Arquitetura: decide a estrutura antes da implementação |
| **Igor** | Implementação: resolve um cartão e abre a PR |
| **Rita** | Revisão: confere a PR, faz o merge em `dev` e valida a entrega |
| **Diana** | Design: valida o que a pessoa vê na tela |
| **Sofia** | Segurança: valida dados, permissões, dependências e rede |
| **Enzo** | Entrega: abre a PR para a `main` e cuida de publicação |
| **Gabriel** | Guardião: cuida deste modelo de operação |

## O ciclo

1. **Nascimento.** Você cria o projeto no app e conta a ideia à Paula. Ela escreve o plano com critérios de aceite e cria o repositório, com `main` e `dev`, e o quadro.
2. **Mapa.** Você pede o mapa ao Otávio. Ele cria as issues, e o Caio critica o mapa.
3. **Seu ok.** O Otávio traz a crítica. Você aprova ou pede ajuste, na conversa.
4. **Execução.** O Igor implementa cada parte e abre a PR contra `dev`. A Rita revisa e faz o merge em `dev`.
5. **Validação.** Com tudo em `dev`, Rita, Diana e Sofia conferem a entrega inteira.
6. **Entrega.** O Enzo abre a PR de `dev` para `main`, e o Otávio chama você para testar e fazer o merge.

A `main` é sua: nenhum agente faz merge nela. A `dev` é do time. As regras completas estão em [`rules.md`](rules.md).

## Instalar

Funciona em Windows, Linux e macOS.

**Você precisa ter:**

- O [Hermes Agent](https://hermes-agent.nousresearch.com/docs) instalado, com o app desktop, e a sua conta de modelos configurada no agente padrão.
- [Git](https://git-scm.com) e a [CLI do GitHub](https://cli.github.com), com `gh auth login` feito.
- Python 3.9 ou mais novo.

**Passos:**

1. Clone este repositório numa pasta que vai ficar no lugar: os agentes guardam o caminho dela.
2. Na pasta, rode `python tools/install.py`. No macOS e no Linux o comando costuma ser `python3`.
3. No app do Hermes, ligue o plugin **Kanban** para o Desktop, se ele ainda não aparece no menu.
4. Feche e abra o app. Os dez agentes aparecem na lista, com nome, ícone e descrição.

Rodar o `install.py` de novo é seguro: ele reaplica as personas, os nomes, os ícones, os modelos e as travas que estão nesta pasta. Rode de novo depois de um `git pull` ou se mudar a pasta de lugar.

## Usar: o primeiro projeto

1. No app, crie um projeto: dê o nome, anexe uma pasta nova e, em "Share with agents", marque **Paula** e **Otávio**.
2. Abra uma conversa da Paula dentro do projeto e conte a ideia.
3. Quando ela terminar, mande ao Otávio a frase que ela indicar.
4. Acompanhe pela conversa do Otávio e pela página Kanban. Ele chama você quando for a sua vez.

## Adaptar

- **Modelos, nomes e descrições:** [`agents/team.json`](agents/team.json). Os modelos de fábrica são da Anthropic; troque pelos que a sua conta oferece.
- **Como cada agente trabalha:** `agents/<nome>/persona.md`.
- **Ícones:** `agents/<nome>/avatar.png`, PNG quadrado.
- **Regras do ciclo:** [`rules.md`](rules.md).

Depois de mudar, rode `python tools/doctor.py` e `python tools/install.py`.

## O que não viaja entre máquinas

| o que | onde fica | como recuperar |
|---|---|---|
| Quadros e cartões | No Hermes de cada máquina | As issues do GitHub espelham cada mudança de estado |
| Conversas com os agentes | No Hermes de cada máquina | Não se recuperam |
| Lista de projetos do app | No Hermes de cada máquina | Recrie o projeto pela tela, apontando para o clone |
| Skills e plugins dos agentes | Copiados do agente padrão da máquina | Vêm do padrão de cada máquina |

## Limites conhecidos

- **A trava de merge é de comando.** Os comandos de merge e de envio à `main` estão barrados em cada agente, mas um merge escondido dentro de um script escapa. A trava completa é a proteção de branch do GitHub.
- **Só GitHub.** O espelho nas issues e os scripts usam a CLI do GitHub.
- **Dois recursos usam arquivos internos do Hermes,** sem comando oficial: o nome exibido e o ícone do agente. Uma atualização do Hermes pode pedir ajuste no `install.py`.
- **Estado dos testes:** veja [`AGENTS.md`](AGENTS.md), seção "O que está provado".

## Para quem mantém

O contrato de quem muda esta pasta está em [`AGENTS.md`](AGENTS.md).
