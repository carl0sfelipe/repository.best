# Dois achados no `llms.surf` achados durante a noite do `repository.best`

> 2026-11-18, madrugada. Descobertos ao despachar três specs do `repository.best`
> pelo `bin/dispatch.sh` com o adapter `claude-code` (`claude-sonnet-5`).
> Nenhum dos dois é do `repository.best` — os dois são do mecanismo do dono.

---

## Achado 1 — o finalizador do ledger morre quando a spec não tem a linha `- exit esperado:`

### O que acontece

`bin/ledger-finalize.sh` extrai o exit esperado do oráculo com:

```bash
  LINHA_EXPECT=$(grep -iE '^[-*][[:space:]]*exit esperado:' "$SPEC_FILE" | head -1)
```

O script roda com `set -euo pipefail`. Quando **nenhuma** linha casa o padrão, o
`grep` sai com 1; dentro de uma atribuição, sob `pipefail`, isso torna a
atribuição um comando que falhou — e o `set -e` mata o script **naquela linha**.

Reproduto isolado:

```bash
$ printf 'set -euo pipefail\nX=$(grep -iE "exit esperado:" naoexiste.md | head -1)\necho "chegou aqui"\n' > t.sh
$ bash t.sh
grep: naoexiste.md: No such file or directory
rc=2          # "chegou aqui" nunca é impresso
```

Com `|| true` no fim da atribuição, o script passa da linha.

### Consequência

**O dispatch termina, o código fica pronto, o oráculo passa quando você roda na
mão — e o ledger não tem entrada nenhuma.** O registro permanente do dono fica
buraco, sem sinal de que houve trabalho, sem custo, sem duração.

A noite do `repository.best` perdeu **três** entradas assim (`spec-01-motor`,
`spec-01r-refinamento`, `spec-02-api-mcp`). Só apareceram quando o finalizador
foi rodado à mão, depois de a spec ganhar a linha canônica.

### Quem NÃO cai nele

As specs do `semantype` (`specs/sprint-*.md`) também não têm a linha
`exit esperado:` — nenhuma das oito tem. Elas entraram no ledger porque
vieram por outro caminho (`dispatch-mode.sh`, que grava o ledger por conta
própria), não por `bin/dispatch.sh` → `ledger-finalize.sh`. **O buraco é do
caminho `bin/dispatch.sh`**, que é o caminho que o `CLAUDE.md` do adapter
documenta como "Rodando Claude Code como executor".

### Correção

Duas opções, ambas de uma linha:

1. **No `ledger-finalize.sh`** — tolerar o grep sem match:

   ```bash
     LINHA_EXPECT=$(grep -iE '^[-*][[:space:]]*exit esperado:' "$SPEC_FILE" | head -1 || true)
   ```

   O `|| true` é a correção mínima, e o `ORACULO_EXPECT` já tem o default
   `"0"` logo abaixo (linha 54) — o script **já foi escrito** para funcionar
   sem essa linha. O `set -e` é que impede o default de ser alcançado.

2. **Nas specs** — escrever a linha no formato que o finalizador greppa:
   `- exit esperado: 0`. Foi o que fiz no `repository.best` para as specs
   seguintes.

A opção 1 é a melhor: o default `"0"` no código mostra que a intenção era
**não** quebrar quando a linha falta. O `set -e` contradiz essa intenção.

---

## Achado 2 — o oráculo do ledger roda no diretório errado

### O que acontece

`bin/ledger-finalize.sh` roda o comando do oráculo assim:

```bash
  bash "$BIN_DIR/run-check.sh" --quiet bash -c "$ORACULO_CMD"
```

O `run-check.sh` roda no diretório de quem chamou — que é a raiz do
`llms.surf`, porque é de lá que `bin/dispatch.sh` foi chamado. Mas o comando do
oráculo é relativo ao **repo-alvo**:

```
- comando: bash bin/oracle.sh api
```

No `llms.surf` não existe `bin/oracle.sh`. Resultado: **exit 127** — o
código de "comando inexistente", que o próprio `check-oracle.py` classifica
como invocação quebrada, não como falta de trabalho.

O ledger registra então:

```json
"oracle_exit": "127",
"oracle_status": "falhou"
```

para um dispatch cujo oráculo **passa** quando rodado no lugar certo.

### Consequência

O ledger diz que o oráculo falhou, quando o trabalho está pronto e o oráculo
passa. Quem lê o ledger à distância (o painel, a escada) vê vermelho num
dispatch que deu certo — e, pior, não distingue "o trabalho falhou" de "o
ledger olhou no diretório errado".

### Prova (mesmo comando, mesmo spec, só o cwd muda)

Orquestrador de teste, `.meta` apontando para a SPEC-03, `LEDGER_DIR` de teste,
e o finalizador chamado de dois diretórios diferentes:

```
cwd = repository.best   ->  oracle_exit: 0   | status: passou
cwd = llms.surf         ->  oracle_exit: 127 | status: falhou
```

O comando era o mesmo nas duas vezes: `bash bin/oracle.sh all`.

### Reconciliação — por que a `spec-03` passou e as outras duas não

A `spec-03` foi despachada **de dentro do repo-alvo**:

```bash
cd ~/Projects/github/repository.best && ... bin/dispatch.sh claude-sonnet-5 ...
```

O finalizador é lançado como processo **irmão** do runner, e herda o diretório
de quem chamou o `dispatch.sh`. Portanto, na `spec-03` o oráculo rodou no cwd
certo e deu 0. As `spec-01r` e `spec-02` também foram despachadas do repo-alvo,
mas eu as **finalizei à mão** depois, de dentro do `llms.surf` — e aí o oráculo
rodou no lugar errado e deu 127.

Isso explica também o `result: failed` nos incidentes automáticos:

| Dispatch | `exit_code` | `oracle_exit` | incidente |
|---|---|---|---|
| `spec-01r-refinamento` | 0 | 127 | `failed` |
| `spec-02-api-mcp` | 0 | 127 | `failed` |
| `spec-03-site` | 0 | **0** | **`success`** |

O `spec-03` é o único que saiu `success` — e é o único cujo oráculo rodou no
diretório certo. **O mecanismo decide se o trabalho da noite foi registrado
como sucesso ou fracasso, e a decisão depende do diretório de onde alguém
chamou o finalizador.** Nenhum humano vê essa dependência em lugar nenhum.

### Correção

O finalizador precisa rodar o oráculo no workdir do dispatch, e o workdir
precisa ser **persistido** no momento do dispatch — hoje ele não é: o
`.meta` guarda `TASK_NAME`, `SPEC_FILE`, `MODEL` e `STARTED_AT`, e nada
sobre onde o dispatch rodou.

Duas correções, e as duas são necessárias:

1. **No `dispatch.sh`**, gravar o workdir no `.meta`:

   ```bash
   echo "WORKDIR='$PWD'" >> "$META_FILE"
   ```

2. **No `ledger-finalize.sh`**, rodar o oráculo com `cd` para ele:

   ```bash
   ( cd "$WORKDIR" && bash "$BIN_DIR/run-check.sh" --quiet bash -c "$ORACULO_CMD" )
   ```

A checagem de sanidade do `check-oracle.py` (que roda o oráculo num diretório
**vazio**, de propósito, para medir que ele falha pelo motivo certo) continua
correta: ela mede o comando, não o diretório de produção.

---

## Achado 3 — o ledger registra `cost_usd: 0.0` para uma execução que custou US$ 5,67

### O que acontece

A entrada do `spec-02-api-mcp` no ledger tem:

```json
 "duration_seconds": 1507,
 "cost_usd": 0.0,
```

O dispatch consumiu **US$ 5,67** — a cifra está no `cost-state` da sessão do
Claude Code (`~/.claude/projects/<projeto>/<session>.jsonl`), que o adapter
`claude-code` grava. O `ledger-finalize.sh` não lê esse arquivo: ele lê o
`DB_PATH` do CLI ativo, que para o adapter `claude-code` é
`$HOME/.claude/projects` — **um diretório de JSONL, não um banco SQLite**.

O próprio adapter avisa disso:

```
# TODO-VERIFICAR: claude CLI não expõe um DB sqlite de sessões (diferente de
# opencode) — `find $HOME/.claude -iname '*.db'` não encontrou nada; sessões
# ficam em `$HOME/.claude/projects/*.jsonl`. DB_PATH abaixo aponta para esse
# diretório só para não deixar a env vazia; scripts em bin/ que fazem query
# sqlite (bin/new-session.sh, bin/attach.sh) degradam para "?" nas métricas
# quando o arquivo não é um DB válido — comportamento já previsto nesses scripts,
# não uma nova degradação silenciosa deste adapter.
```

Ou seja: a degradação para `"?"` está **prevista** nos scripts que consultam
sessões. O `cost_usd: 0.0` é a mesma degradação chegando ao ledger como
**zero** — que é pior que `"?"`, porque zero parece um número medido.

### Consequência

Quem lê o ledger para saber quanto custa um dispatch vê `0.0` e conclui que
o Anthropic foi de graça. A noite do `repository.best` custou **US$ 10,65**
(SPEC-01R US$ 2,13 + SPEC-02 US$ 5,67 + SPEC-03 US$ 2,85), e o ledger
registrou `0.0` nas três.

### Correção

Duas, complementares:

1. **No `ledger-finalize.sh`**: quando `DB_PATH` apontar para um diretório de
   JSONL (adapter claude-code), ler o `cost-state` da sessão mais recente
   daquele `task_name` e usar o `totalCostUSD`. O `claude` grava o
   `session_id` no log do runner, então o cruzamento é possível.
2. **No ledger**: quando o custo não puder ser lido, gravar `null` (ou `"?"`),
   **nunca `0.0`**. Um `0.0` é uma afirmação; um `null` é a ausência dela.

A opção 2 é a mais importante e a mais barata: ela troca um número falso por
uma ausência verdadeira. A regra do dono é exatamente essa — número sem
comando é invenção.

---

## Por que os três só apareceram agora

Os dois são **silenciosos**: o dispatch termina com "✅ Despachado", o log
mostra o modelo trabalhando, o código aparece no repo, e o único sinal é o
ledger vazio — que só se nota quando alguém vai procurar a entrada depois.
Nenhum dos dois imprime erro no console do `dispatch.sh`.

A noite do `repository.best` pegou os três. Os dois primeiros porque o oráculo do `repository.best`
é **relativo ao repo-alvo** (`bash bin/oracle.sh core`, com o script dentro do
repo). Uma spec cujo oráculo é absoluto — `/caminho/absoluto/oracle.sh` — não
sofperia o achado 2. O achado 1 não tem contorno.

**Não apliquei nada no `llms.surf`** — o repo está em produção e a regra do
dono é deploy é ato humano. As correções acima estão descritas, não aplicadas.
