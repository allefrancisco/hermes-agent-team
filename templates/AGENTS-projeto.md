## Como o trabalho anda

- Este projeto segue o modelo de operação instalado no Hermes da máquina. As regras ficam no `rules.md` dele, e cada agente sabe o caminho pela própria persona. Leia antes de agir.
- O plano do produto está em `docs/plano.md`.
- As tarefas rodam no quadro kanban deste projeto no Hermes. A issue no GitHub é o registro que vale em qualquer máquina: toda mudança de estado do cartão vira comentário na issue.
- **`dev` é a branch do time.** Todo trabalho sai em branch própria, a partir de `dev`, e chega por PR contra `dev`. Quem faz o merge em `dev` é o agente revisor, depois de aprovar.
- **`main` é do owner.** Ela só muda pela PR de `dev` para `main`, aberta com a entrega validada, e o merge é do owner.
- Ninguém envia direto para `main` nem para `dev`.
- Faltou ferramenta, acesso ou decisão: bloqueie o cartão dizendo o que falta. Não contorne.
