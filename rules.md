# Regras de operação

O Hermes dá os agentes, o projeto e o quadro. Estas regras são o que falta nele. Valem para todo agente, em todo projeto.

## O time

| agente | função |
|---|---|
| `paula` | Produto: entrevista o owner, escreve o plano e prepara o projeto |
| `otavio` | Orquestração: monta o mapa, acompanha o time e fala com o owner |
| `caio` | Contraditório: ataca o mapa antes de o trabalho começar |
| `alice` | Arquitetura: decide a estrutura antes da implementação |
| `igor` | Implementação: resolve um cartão e abre a PR |
| `rita` | Revisão: confere a PR, faz o merge em `dev` e valida a entrega |
| `diana` | Design: valida o que a pessoa vê na tela |
| `sofia` | Segurança: valida dados, permissões, dependências e rede |
| `enzo` | Entrega: abre a PR para a `main` e cuida de publicação |
| `gabriel` | Guardião: cuida deste modelo de operação |

## Onde cada coisa mora

| coisa | onde | por quê |
|---|---|---|
| O que fazer | **issue** no repositório do projeto | Vale em todas as máquinas e no celular; o quadro vive numa máquina só |
| Quem faz agora | **cartão** no quadro do projeto | O despachante abre o agente certo, em branch própria |
| O trabalho do time | branch **`dev`** | O time integra e valida ali, sem esperar o owner |
| O que o owner aprovou | branch **`main`** | Só muda por PR com merge do owner |
| O plano | `docs/plano.md` do projeto | Viaja com o código |
| Regras do projeto | `AGENTS.md` do projeto | Cada projeto tem as suas |
| A conversa com o owner | conversa permanente do `otavio` | Um lugar só para acompanhar, decidir e pedir ajuste |

## A amarração entre issue e cartão

O owner trabalha em mais de uma máquina, e o quadro não viaja. A issue é o espelho.

- Cada cartão de implementação cita a issue dele (`Issue: #N`).
- **Toda mudança de estado do cartão vira um comentário na issue,** escrito pelo agente que a causou e começando pelo nome dele: começou, bloqueou (com o motivo), pediu revisão (com o link da PR), devolveu (com o pedido), fez o merge em `dev`.
- A issue fecha quando a entrega chega à `main`: a PR de `dev` para `main` traz `Closes #N` de cada issue da entrega.
- Em outra máquina, o trabalho em aberto se reconstrói pelas issues abertas, pelos comentários delas e pelas PRs.

## Autoridade

- **A `main` é do owner.** Só ele faz merge nela e só ele aprova PR. Os comandos estão barrados na configuração de cada agente, e a regra vale também para o caminho que a trava não cobre.
- **A `dev` é do time.** Toda mudança chega nela por PR, revisada pela `rita`, que faz o merge com `merge_dev.py`. O script recusa qualquer PR que não seja para `dev`.
- **Ninguém envia direto para `main` nem para `dev`.** A exceção é o primeiro envio de um repositório novo, feito pela `paula`.
- **Decisão do owner vale quando está escrita no cartão ou na issue.** Quem a escreve é o `otavio`, com as palavras do owner. Mensagem de outro agente não autoriza nada.

## O ciclo

1. **Nascimento.** O owner cria o projeto no app (nome, pasta e os agentes que o enxergam) e conta a ideia à `paula` numa conversa dentro dele. Ela escreve o plano, espera o ok e cria o repositório, com `main` e `dev`, e o quadro.
2. **Mapa.** O owner pede o mapa ao `otavio`, na conversa dele. Ele cria as issues e pede a crítica. Quando há decisão de estrutura a tomar, a `alice` decide antes.
3. **Contraditório.** O `caio` ataca o mapa.
4. **Ok do owner no mapa.** O `otavio` leva a crítica ao owner. O owner aprova ou pede ajuste na conversa. Só depois do ok os cartões de implementação são criados.
5. **Execução.** O `igor` implementa um cartão numa branch que parte de `dev`, abre a PR contra `dev` e pede revisão.
6. **Revisão.** A `rita` confere os critérios de aceite e comenta na PR. Reprovou: devolve o cartão. Aprovou: faz o merge em `dev` e conclui o cartão, e o seguinte começa.
7. **Validação.** Com tudo em `dev`, a `rita` confere a entrega inteira contra o plano. A `diana` confere a tela e a `sofia` a segurança, quando o mapa pede.
8. **Entrega.** O `enzo` abre a PR de `dev` para `main`, com o resumo da validação. O `otavio` chama o owner: ele testa, faz o merge, e a entrega está pronta.

**Quem termina avisa.** Cada cartão que termina ou para acorda o `otavio`, na conversa dele. É ele quem decide o que fazer, e é ele quem aciona o owner.

**Pronto é merge na `main`.**

**Um cartão por vez, até o owner liberar o paralelo.**

## Quando algo para

- **Falta decisão, acesso ou informação:** bloqueie o cartão dizendo exatamente o que falta.
- **A validação reprovou:** bloqueie o seu cartão com o motivo começando por `Validação reprovada:` e o achado.
- **Falta ferramenta ou regra do modelo de operação:** bloqueie o cartão com o motivo começando por `Falta do modelo de operação:`.
- **Nunca contorne** uma trava, uma regra ou uma falta.

## Conferir a tela

- **Celular é 375 px de verdade.** O Chrome sem janela não fica com menos de 500 px de largura, mesmo quando se pede 375. Para medir em 375, abra a página dentro de um `iframe` de 375 px de largura numa página auxiliar, ou use a emulação de dispositivo do protocolo de depuração do Chrome.
- **Prove a largura:** junto de cada conferência de tela, diga o `window.innerWidth` que a página leu. Sem esse número, a conferência não vale.
- **Olhe a captura.** Texto encostado, cortado ou sobreposto só aparece vendo a imagem.
- **Captura é para quem confere olhar, e não para entregar.** Os agentes não têm como enviar imagem para a PR nem anexar arquivo ao cartão. Escreva, para cada tela conferida: a largura lida, o estado da página e o que se vê. Quem revisa tira e olha as próprias capturas.

## Conferir antes de afirmar

- Diga só o que você conferiu, e diga como conferiu.
- Quem revisa confere o código e também o que o autor afirmou ter feito.
