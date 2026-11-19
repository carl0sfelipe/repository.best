# Handoff — repository.best

Data: 2026-11-18. Branch: `feat/painel-maturidade`. Onde: `~/Projects/github/repository.best`.

> **A parte do inglês tem handoff próprio:** [`docs/HANDOFF-i18n.md`](HANDOFF-i18n.md).
> A internacionalização foi especificada, instrumentada e portada (o
> instrumento `bin/extract-i18n.py`, o portão no `bin/oracle.sh` e a
> `docs/specs/SPEC-04-i18n.md`), e o despacho morreu num 429 da conta sem
> escrever código. A seção "O que falta: o inglês" abaixo descreve o
> estado anterior a esse trabalho e foi superada pelo handoff novo.

## Onde a coisa parou

O pedido do dono foi: em partes, focar na independência de tokens, tirar o
vermelho, internacionalizar o site fazendo inglês, melhorar a integração com
o bestmodel, colocar um call to action quando o bestmodel não tem runs, e
testar o fluxo e2e até um usuário rodar o bestmodel e subir dados verificados.

| Parte | Estado |
|---|---|
| Tirar o vermelho da seção de tokens | feita, commit `0200cc1` |
| Integração do bestmodel (fonte como link, CTA, rigs corretos) | feita, commit `1a4408e` |
| Teste e2e do fluxo (página → CTA → run aceito) | feita, commit `65db387` |
| Internacionalizar para inglês | **pela metade** — ver abaixo |

## O que está commitado e verde

`bash bin/oracle.sh all` passa. A suíte está em 122 passed, 1 skipped.

Os dois commits do widget:

- `1a4408e` — a lacuna do pool virou CTA com as duas portas reais do
  bestmodel (`bestmodel.run/cli`, que mede e assina; `bestmodel.run/submit`,
  que guarda a origem de um número declarado), a fonte de cada pick virou
  link (`https://www.bestmodel.run/m/<id>?as=agent`), e as máquinas do
  formulário foram corrigidas contra a lista real do pool.
- `65db387` — `tests/test_widget_flow.py` (8 testes) e
  `tests/test_live_flow.py` (marcado `live`, roda só com `RB_LIVE_E2E=1`).

O teste vivo foi executado contra a produção: run
`adbabec6-6c32-466d-8182-8d6005483c22` aceito (202), badge em 200. Ele
escreve uma linha de verdade no pool do bestmodel, por isso fica atrás do
marcador.

### Defeito real que apareceu no caminho

`rtx-a6000-48gb` estava no formulário do widget, mas a API responde 400
`unknown gpu` para essa chave. O pool conhece a A6000 de 48 GB **como par**
(`rtx-a6000-48gb-x2`, 96 GB). Oferecer a chave errada era uma máquina que
parecia listada e não era. A lista atual está em `src/rb/model_widget.py`,
comentada, e os 11 rigs foram conferidos um a um contra a API (todos 200).
A lista completa do pool tem 175 rigs, em `bestmodel.run/hardware`.

## O que falta: o inglês

`src/rb/i18n.py` existe, **não está commitado**, e **não está ligado a nada**.

O que ele tem:

- `LANGUAGES = ("pt", "en")`, `DEFAULT_LANGUAGE = "pt"`.
- `ContextVar` `_LANGUAGE` com `set_language` / `get_language` / `is_english`.
  A escolha foi essa porque as páginas são funções sem parâmetro de idioma:
  passar o idioma por todos os call sites mudaria a forma do código sem
  ganho.
- `EN: dict[str, str]` — catálogo de ~130 entradas. **A chave é o literal em
  português** (estilo gettext-msgid), e o valor é o inglês. A forma foi
  escolhida porque as páginas são HTML montado por concatenação de string em
  Python: não há arquivo de template para marcar e não há extrator para
  rodar. O fallback é deliberado: frase ausente no catálogo fica em
  português em vez de sumir.
- `t(text, **fields)` e `tp(singular, plural, count)` (o inglês põe o número
  antes da palavra, o português depois).
- `untranslated(html)` e `portuguese_leaks(html)` — helpers de gate.

O que **não** existe ainda:

1. Nenhuma template chama `t()`. `src/rb/templates.py` tem as frases em
   português hardcoded.
2. Não há switch de idioma (nem `?lang=en`, nem cookie, nem
   `Accept-Language`).
3. `<html lang>` não muda. Hoje é fixo.
4. O catálogo cobre só parte das frases.

### O tamanho real do trabalho

Medido com um extractor AST sobre `src/rb/templates.py` (ignorando
docstrings e atributos de SVG): **219 frases da própria site**, mais as
frases com placeholder (que precisam de `t()` com `**fields`).

A lista está em `/tmp/rbexp/i18n/site_copy.json` (219 entradas) e o
extrator que a produziu em `/tmp/rbexp/i18n/extract.py`. Ambos são
temporários e podem sumir: o número do catálogo é a referência.

Uma passagem anterior renderizou as 58 páginas do site e despejou o texto
visível: 7048 strings distintas, das quais 462 templates de prosa depois
de normalizar números para `{n}`. Isso está em
`/tmp/rbexp/i18n/prose.json`.

### O plano que faz sentido

1. **Ligar o idioma antes de traduzir.** Um middleware em `src/rb/site.py`
   lê `?lang=en` (e depois cookie / `Accept-Language`), chama
   `i18n.set_language` e expõe o idioma atual para o `<html lang>` e para
   um link de troca no rodapé ou no topo. Sem isso, o catálogo é letra
   morta.
2. **Traduzir por camadas, não as 219 de uma vez.** Começar pelo frame
   (nav, rodapé, busca, botões), depois a home, depois a página de
   repositório (que é a maior), depois busca/mural/comparação/embed.
   Cada camada com o seu próprio teste.
3. **Números e datas também têm idioma.** `src/rb/numbers.py` é brasileiro
   por nome (`br_number`, `br_decimal`, `br_date`). A página em inglês
   precisa de `1,234` e de `Nov 17, 2026`. Ou o `numbers.py` ganha uma
   variante por idioma, ou o formato passa a depender do idioma ativo. Não
   decidir isso deixa a página em inglês com números em português, o que é
   pior do que não ter inglês.
4. **Gate de tradução.** `portuguese_leaks()` existe para isso: o oráculo
   (`bin/oracle.sh`) deve falhar quando a página em inglês ainda mostra
   fragmento em português. Sem o gate, a tradução vira "quase toda" e ninguém
   sabe o que falta.

### Regras que valem para a tradução

O estilo do dono (memória `blog-acs-serie-estilo`): sem emoji, sem
travessão, sem bullet com hífen. Isso vale para o texto novo em português e
para o inglês.

E a regra que vale mais: **nenhum número inventado**. O catálogo traduz
frases, nunca números. Todo número na página vem de uma fonte que o
declarou — o mesmo princípio que já vale para o widget.

## A regra do repo sobre escrever código de produção

O `README.md` diz: *"Nenhum arquivo de produção foi escrito à mão depois do
dispatch"*, e o despacho é via llms.surf (`bin/dispatch.sh claude-sonnet-5`).
O `bin/dispatch.sh` **não existe neste repo** — ele está em
`~/Projects/github/llms.surf/bin/dispatch.sh`, com o contrato do runner em
`core/runner-contract.md`.

O que foi feito nesta sessão e como:

- O `src/rb/i18n.py` (não commitado) foi escrito à mão, como parte da
  mudança autorizada pelo pedido.
- O resto do i18n (o middleware, as traduções em `templates.py`) deve
  seguir a regra: **spec em `docs/specs/`, despacho pelo llms.surf, oráculo
  fechando**. As specs existentes são `SPEC-01-motor.md`,
  `SPEC-01R-refinamento-motor.md`, `SPEC-02-api-mcp.md`, `SPEC-02R-mcp-host.md`,
  `SPEC-03-site.md`. Uma `SPEC-04-i18n.md` é o formato a seguir.
- Exceção jáPrevista pelo repo: defeito real caracterizado, corrigido à mão
  e remedido (memória `patch-a-mao-defeito-real`). O bug do
  `rtx-a6000-48gb` cai nessa exceção.

## Onde as coisas estão no disco

- `src/rb/i18n.py` — o catálogo, **untracked**.
- `src/rb/bestmodel.py` — `source_url()`, `SOURCE_SITE`, `CLI_URL`,
  `CAPTURE_URL`, `HARDWARE_URL`.
- `src/rb/model_widget.py` — `RIGS`, os 11 rigs conferidos.
- `src/rb/templates.py` — `_source_link()`, `_measure_cta()`, `.measure-cta`
  no CSS, `.measure-cta-cmd`.
- `tests/test_widget_flow.py`, `tests/test_live_flow.py`.
- `pyproject.toml` — o marcador `live` registrado.

## Como continuar

```bash
cd ~/Projects/github/repository.best
.venv/bin/python -m pytest -q          # 122 passed, 1 skipped
bash bin/oracle.sh all                  # tudo verde
```

Depois:

1. Escrever `docs/specs/SPEC-04-i18n.md` com o contrato do `model-pick-v1`
   já usado e a lista das 219 frases como escopo.
2. Despachar pelo llms.surf.
3. No branch de dev: `?lang=en`, `<html lang>`, o `t()` ligado, o gate de
   português vazando, e o `numbers.py` com o formato do idioma ativo.
4. `bash bin/oracle.sh all` + o teste vivo, que só roda com `RB_LIVE_E2E=1`.

## Pendências fora do escopo deste pedido

- O mural e o RSS ainda não têm versão em inglês.
- `llms.txt` e o servidor MCP não têm versão em inglês.
- `data/model-widget.json` tem os textos curados em português ("title" e
  "reason" de cada repo). A tradução deles pode ser uma tabela no catálogo
  ou uma segunda chave no JSON; ainda não foi decidido.
