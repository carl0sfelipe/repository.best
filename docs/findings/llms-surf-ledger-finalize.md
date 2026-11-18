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

### Correção

O finalizador precisa rodar o oráculo no workdir do dispatch. O dado já
existe: o `.meta` do dispatch (`$PID_DIR/dispatch-<task>.meta`) guarda o
workdir, e o `ORACFIT_WORKDIR` está no ambiente do `dispatch.sh`. A correção é
rodar o oráculo com `cd` para o workdir registrado:

```bash
  ( cd "$WORKDIR" && bash "$BIN_DIR/run-check.sh" --quiet bash -c "$ORACULO_CMD" )
```

A checagem de sanidade do `check-oracle.py` (que roda o oráculo num diretório
**vazio**, de propósito, para medir que ele falha pelo motivo certo) continua
correta: ela mede o comando, não o diretório de produção.

---

## Por que os dois só apareceram agora

Os dois são **silenciosos**: o dispatch termina com "✅ Despachado", o log
mostra o modelo trabalhando, o código aparece no repo, e o único sinal é o
ledger vazio — que só se nota quando alguém vai procurar a entrada depois.
Nenhum dos dois imprime erro no console do `dispatch.sh`.

A noite do `repository.best` pegou os dois porque o oráculo do `repository.best`
é **relativo ao repo-alvo** (`bash bin/oracle.sh core`, com o script dentro do
repo). Uma spec cujo oráculo é absoluto — `/caminho/absoluto/oracle.sh` — não
sofperia o achado 2. O achado 1 não tem contorno.

**Não apliquei nada no `llms.surf`** — o repo está em produção e a regra do
dono é deploy é ato humano. As correções acima estão descritas, não aplicadas.
