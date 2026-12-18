# Handoff — a internacionalização do repository.best

> **Feito em 2026-12-18.** O site inteiro, com o painel de maturidade, está em
> inglês. O texto abaixo é o registro de antes desse trabalho.

Data: 2026-11-18. Repo: `~/Projects/github/repository.best`. Branch:
`feat/painel-maturidade`. Commit base: `3e89022`.

## Onde a coisa parou

**Nenhum código de produção foi escrito.** A tarefa foi especificada,
instrumentada, portada e despachada — e o despacho morreu no fim, num
limite de uso da conta. O repositório está no commit `3e89022`, com o
instrumento, o portão e a spec prontos, e com a suíte e o oráculo de antes
intactos.

| Parte | Estado |
|---|---|
| O instrumento de medida (`bin/extract-i18n.py`) | pronto, commitado |
| O portão (`bin/oracle.sh`, estágio `i18n`) | pronto, commitado, **falha hoje** |
| A spec da tarefa (`docs/specs/SPEC-04-i18n.md`) | pronta, commitada, passa nos três portões do llms.surf |
| A linha de base da leitura em português (`data/i18n/pt-baseline.json` + `bin/check-i18n-pt.py`) | pronta, commitada |
| O código (o mecanismo do idioma, a tradução) | **não existe** |

## O que aconteceu com o despacho

Despacho de `claude-sonnet-5` pelo llms.surf, com a spec da SPEC-04. O
modelo rodou **27 turnos** (58.016 tokens de saída, US$ 1,39) e morreu no
turno 27 com **429**: `Request rejected (429) · Voce atingiu o limite de
uso do seu plano (janela de 5h)`. A janela reseta **1h23min** depois do
erro (por volta de 23:32 de 18/11).

Duas consequências que valem para a próxima tentativa:

1. **A cadeia de fallback não salvou.** O próximo da cadeia
   (`openrouter-free-router`) é recusado pelo adapter do `claude` (só roda
   modelo com `cli_hints.claude`), e o `opencode` é o adapter dos modelos
   livres. Um 429 não tem para onde cair dentro do adapter do `claude`.
2. **O modelo não escreveu arquivo nenhum.** 27 turnos de leitura e
   pensamento, e a primeira edição veio depois do 429. Um despacho que
   morre não entrega nem rascunho: o que vale é a spec, não o meio
   caminho.

O `ANTHROPIC_API_KEY` (ou outra fonte de auth) está setado no ambiente, e
por isso os conectores do `claude.ai` ficam desligados — isso é um aviso,
não o erro.

## Como continuar

```bash
cd ~/Projects/github/repository.best
.venv/bin/python -m pytest -q          # 122 passed, 1 skipped
bash bin/oracle.sh all                  # falha no estágio i18n (é o certo)
```

Quando a janela de 5h resetar, despachar de novo:

```bash
cd ~/Projects/github/repository.best
source ~/Projects/github/llms.surf/adapters/claude-code/env.sh
export DISPATCH_ALLOWED_TOOLS="Read Write Edit Grep Glob Bash(bash:*) Bash(python3:*) Bash(.venv/bin/python:*) Bash(ls:*) Bash(cat:*) Bash(git:*) Bash(grep:*) Bash(find:*) Bash(head:*) Bash(tail:*) Bash(wc:*)"
export DISPATCH_TIMEOUT=5400
bash ~/Projects/github/llms.surf/bin/dispatch.sh claude-sonnet-5 docs/specs/SPEC-04-i18n.md spec-04-i18n
```

A allowlist acima serviu, com uma ressalva: o modelo tentou um pipeline
com `sed` e `awk` e **recusou** (`permission_denials` no JSON de saída).
Quem continuar pode somar `Bash(sed:*)` e `Bash(awk:*)`, ou aceitar a
recusa.

Depois da entrega, a revisão:

```bash
bash bin/oracle.sh all                              # tem que dar 0
.venv/bin/python bin/extract-i18n.py --literals     # tem que vir vazia
.venv/bin/python bin/extract-i18n.py --leaks        # tem que vir vazia
.venv/bin/python bin/check-i18n-pt.py               # o português não mudou
```

E a leitura a olho: o portão mede a **integridade** da tradução, não a
**qualidade** do inglês. A página em inglês precisa ser lida por alguém.

## A tarefa seguinte: o painel de maturidade

O painel continua em português, por escolha (a SPEC-04 é grande demais
para uma entrega). Ele é a maior parte da página de repositório. A SPEC-05
está esboçada em `/tmp/rbexp/i18n/SPEC-05-draft.md` (o `/tmp` é
temporário: reescrever no repo).

## O padrão que dá para levar para outro domínio

O que generalize para qualquer "site em duas línguas":

1. **O instrumento compara as duas leituras.** `bin/extract-i18n.py`
   renderiza as páginas com **dados controlados** (um repositório falso,
   uma entrada falsa) e compara a leitura em português com a leitura em
   inglês: uma frase vaza quando as duas leituras têm as mesmas palavras.
   O dado controlado é o que impede o falso positivo — o nome de um
   contribuidor aparece nas duas leituras e não é fuga.
2. **O portão falha antes do trabalho.** O estágio `i18n` do `bin/oracle.sh`
   já falha hoje, pelo motivo certo ("the English page still shows
   Portuguese"). É o que o preflight do llms.surf exige antes de gastar
   token.
3. **O catálogo tem a frase de origem como chave.** Não há arquivo de
   template para marcar: o literal em português é a chave e o inglês é o
   valor. O fallback é deliberado — frase ausente fica em português, e o
   módulo **registra** o fallback (`fallbacks()`), para o portão ver a
   página pela metade.
4. **A spec fecha o escopo.** Lista fechada de arquivos, contrato com as
   assinaturas exatas, cláusula anti-invenção e o **oráculo** como
   comando que falha antes e passa depois.
5. **A baseline é a defesa do que já funciona.** `data/i18n/pt-baseline.json`
   guarda a leitura em português antes da tradução; `bin/check-i18n-pt.py`
   diz que ela não mudou. A suíte de testes afirma as frases que ela
   conhece; a baseline afirma a página inteira.

## As armadilhas desta sessão

- **O `cd` do shell não persiste entre as chamadas.** Uma chamada sem `cd`
  explícito roda no diretório de trabalho do harness — e um `git commit`
  sem `cd` commita no repositório errado. Aconteceu: um commit com a
  mensagem errada entrou no `llms.surf` (que tem outro agente trabalhando
  ao mesmo tempo) e foi desfeito com `git reset --soft HEAD~1`.
- **Um despacho que morre não entrega rascunho.** Conferir o repositório,
  não só o log.
- **A janela de 5h da conta é um limite real do dono.** Despachar em cima
  dela queima o trabalho.

## O prompt de handoff

Para passar esta tarefa a outra sessão:

```text
Repositório: ~/Projects/github/repository.best, branch feat/painel-maturidade,
commit 3e89022. Tarefa: dar um segundo idioma ao site do repository.best
(hoje só em português). Nada foi implementado ainda.

O trabalho de orquestração está pronto e commitado:
- bin/extract-i18n.py: o instrumento. Renderiza as 12 páginas com dados
  controlados nas duas línguas e diz o que ainda vaza em português.
- bin/oracle.sh: estágio novo "i18n", o portão. Ele falha hoje pelo motivo
  certo e fecha a tarefa quando a página em inglês estiver inteira.
- docs/specs/SPEC-04-i18n.md: a spec, com escopo fechado de arquivos,
  contrato com assinaturas exatas e oráculo. Passa nos três portões do
  llms.surf (formato, fatos, oráculo).
- data/i18n/pt-baseline.json + bin/check-i18n-pt.py: a defesa de que a
  página em português não muda.

O despacho anterior morreu num 429 (janela de 5h da conta) depois de 27
turnos, sem escrever arquivo nenhum. Despachar de novo só depois do reset,
com a spec acima.

Primeiro passo: ler docs/HANDOFF-i18n.md (o estado completo e as
armadilhas) e docs/specs/SPEC-04-i18n.md (o contrato). Depois conferir
que "bash bin/oracle.sh all" falha só no estágio i18n, e despachar.

Depois da entrega: oracle all tem que dar 0, o --literals e o --leaks têm
que vir vazios, o check-i18n-pt tem que passar, e o inglês precisa ser
lido por alguém — o portão mede a integridade, não a qualidade.

A mesma estratégia serve para o outro domínio: instrumento que compara as
duas leituras, portão que falha antes do trabalho, spec de escopo fechado,
e baseline do que já funciona para provar que não mudou.
```
