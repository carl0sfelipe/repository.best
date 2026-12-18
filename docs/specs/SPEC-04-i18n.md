# SPEC-04 — o idioma do site: o mecanismo, o frame e as páginas

> Repo-alvo: `repository.best` (este repositório). Workdir do dispatch: a raiz dele.
> Tarefa 4. Depende da SPEC-03: as páginas do site já existem.

## 1. Objetivo

Entregar o **segundo idioma do site**: a mesma página, lida em inglês.

A forma escolhida já está no código: o site é montado por concatenação de
string em Python, não há arquivo de template para marcar e não há extrator
para rodar. Por isso o catálogo tem a **frase em português como chave** e o
inglês como valor, e a frase chega ao catálogo por uma chamada `t()`.

O que esta tarefa entrega:

1. **O mecanismo do idioma** — a escolha do leitor (query, cookie, cabeçalho)
   chega às páginas por uma variável de contexto, e o `<html lang>` da página
   acompanha a escolha.
2. **O link que troca o idioma** — no topo de cada página, levando o leitor
   para a mesma página no outro idioma.
3. **As frases do site em inglês** — todo o texto de `src/rb/templates.py`
   passa pelo catálogo, e o catálogo ganha a entrada de cada frase.
4. **Os números e as datas no idioma do leitor** — `1.234` em português,
   `1,234` em inglês; `17/11/2026` em português, `Nov 17, 2026` em inglês.
5. **O portão que mede a metade** — a página em inglês não pode deixar
   português escaping, e o oráculo falha quando isso acontece.

**O que fica fora desta tarefa, por escolha:** o painel de maturidade
(`src/rb/maturity.py`) fala português nesta tarefa; ele é a SPEC-05. O RSS
(`/unanswered.xml`), o `llms.txt` e o servidor MCP continuam em português. Os
textos curados de `data/model-widget.json` continuam em português. Nada
disso é traduzido aqui, e nada disso é medido aqui.

## 2. Dados verificados

Fatos lidos do disco, nesta máquina, nesta data.

- `src/rb/i18n.py` existe e está commitado (265 linhas). Ele já tem:
  `LANGUAGES = ("pt", "en")`, `DEFAULT_LANGUAGE = "pt"`, uma `ContextVar`
  `_LANGUAGE`, as funções `set_language`, `get_language`, `is_english`, as
  funções `t(text, **fields)` e `tp(singular, plural, count)`, o dicionário
  `EN` com **101 entradas** e as funções de portão `untranslated(html)` e
  `portuguese_leaks(html)`.
- **Duas entradas de `EN` são iguais em português e em inglês:** `Widget`,
  `llms.txt`, `stars`, `VRAM: {vram} GiB`, `Runtime`, `pull requests`,
  `Releases`, `Commits`, `Forks`. São 9 no total. A função `untranslated` as
  acusa como "não traduzidas" quando a página em inglês mostra a mesma
  palavra — o que é um defeito do portão, não da tradução.
- `src/rb/numbers.py` tem 5 funções, todas em português: `br_number`,
  `br_decimal`, `br_date`, `br_date_time`, `br_month`. `src/rb/maturity.py`
  importa essas 5 e é o **único** módulo que importa `numbers` (39 linhas de
  importação e ~30 chamadas de formatação).
- `src/rb/templates.py` tem 3136 linhas. O `<html lang="pt-BR">` aparece em
  **duas** lugares: a linha 780 (o frame de todas as páginas) e a linha 3094
  (o widget embarcável, que é um HTML próprio).
- `src/rb/templates.py` tem os seus próprios formatadores de número
  (`_thousands`, `_decimal`, `_date_br`, linhas 697 a 721) e um pluralizador
  (`_plural`, linha 2159) que escreve `f"{_thousands(number)} {word}"`.
- `src/rb/site.py` registra as rotas com `register_site(app)` e tem as
  funções de página: `home`, `search_page`, `repository_page`, e as demais.
  Cada rota devolve `HTMLResponse(render_*(...))`.
- `bin/extract-i18n.py` é o instrumento de medida desta tarefa. Ele renderiza
  as páginas com **dados controlados** (um repositório falso, uma entrada
  falsa do mural, uma busca neutra) e compara a leitura em português com a
  leitura em inglês.
- **Medidas com o instrumento, nesta data:**
  - **375 frases** da leitura em português ainda aparecem na leitura em
    inglês (nada foi traduzido ainda).
  - **183 literais de prosa** de `src/rb/templates.py` ainda estão fora de
    uma chamada `t()` ou `tp()` — é a lista de trabalho da tradução.
  - O instrumento renderiza **12 páginas** (home, 4 buscas, repositório,
    comparação, comparação sem pares, mural, página de embed, widget de
    embed, página de erro).
- A suíte tem **122 testes passando e 1 pulado**; `tests/test_site.py` tem 33
  testes que affirms as frases em português das páginas.
- `bash bin/oracle.sh all` passa hoje. O **estágio novo** `i18n` falha
  hoje, com a mensagem "the English page still shows Portuguese" — é o
  portão desta tarefa, e ele já está no lugar antes do trabalho existir.

## 3. Cláusula anti-invenção

Não invente número, prazo, nome de arquivo, caminho, função, endpoint, coluna,
flag, versão nem fonte além dos listados em "Dados verificados" e "Arquivos
permitidos". Se algo que você precisa não está listado, **pare** e devolva a
tarefa com `status: "blocked"`.

O catálogo traduz **frases**, nunca números. Todo número da página vem de uma
fonte que o declarou.

**NUNCA use `declare const`, stub vazio, `as any`, `# type: ignore`, mock em
código de produção nem `except: pass` como contorno** — importe de verdade ou
marque `blocked`. Símbolo que compila e não existe em runtime quebra produção
depois que o oráculo passa.

## 4. Arquivos permitidos

Lista **fechada**. Tocar qualquer coisa fora daqui reprova a tarefa inteira.

| Caminho | Ação |
|---|---|
| `src/rb/i18n.py` | modificar |
| `src/rb/numbers.py` | modificar |
| `src/rb/site.py` | modificar |
| `src/rb/templates.py` | modificar |
| `tests/test_i18n.py` | criar |

**Não tocar** (são de outra tarefa ou são o instrumento e o portão):
`bin/extract-i18n.py`, `bin/oracle.sh`, `src/rb/maturity.py`,
`src/rb/api.py`, `src/rb/mcp_server.py`, `src/rb/search.py`,
`src/rb/verdict.py`, `src/rb/wall.py`, `src/rb/catalog.py`,
`src/rb/bestmodel.py`, `src/rb/model_widget.py`, `src/rb/github.py`,
`src/rb/governance.py`, `src/rb/calibrate.py`, `data/`, `llms.txt`.

**Rollback:** `git checkout -- src/rb/i18n.py src/rb/numbers.py src/rb/site.py
src/rb/templates.py` e apagar `tests/test_i18n.py`.

## 5. Contrato

Copie as assinaturas. Não renomeie parâmetro, não troque tipo, não adicione
parâmetro "útil". O executor preenche o **corpo**, nada mais.

```python
# src/rb/i18n.py — o que a tarefa acrescenta

COOKIE_NAME: str = "rb_lang"

def set_language(language: str) -> None:
    """The language of the page being rendered."""

def get_language() -> str:
    """The language of the page being rendered."""

def is_english() -> bool:
    """Whether the page being rendered is in English."""

def t(text: str, **fields: Any) -> str:
    """The phrase in the language of the reader."""

def tp(singular: str, plural: str, count: int) -> str:
    """The phrase in the language of the reader, in the right number."""

def fallbacks() -> list[str]:
    """The phrases the catalog did not know, served in Portuguese."""

def reset_fallbacks() -> None:
    """Forget the phrases the catalog did not know."""

def untranslated(html: str) -> list[str]:
    """The Portuguese phrases that the English page still shows."""

def portuguese_leaks(html: str) -> list[str]:
    """The Portuguese fragments the English page still shows."""
```

```python
# src/rb/numbers.py — o que a tarefa acrescenta

def en_number(value: object) -> str:
    """A number the English way: 66200 becomes 66,200."""

def en_decimal(value: float, places: int = 1) -> str:
    """A decimal the English way: 1.25 becomes 1.3 and 14771.3 becomes 14,771.3."""

def en_date(value: object) -> str:
    """An ISO instant as an English date: 2026-11-17T21:33:06Z becomes Nov 17, 2026."""

def en_date_time(value: object) -> str:
    """An ISO instant as an English date and time: Nov 17, 2026 21:33."""

def en_month(value: object) -> str:
    """A month as `Nov 2026`: 2026-10 becomes Nov 2026."""

def number(value: object, language: str | None = None) -> str:
    """A number in the language of the reader."""

def decimal(value: float, places: int = 1, language: str | None = None) -> str:
    """A decimal in the language of the reader."""

def date(value: object, language: str | None = None) -> str:
    """A date in the language of the reader."""

def date_time(value: object, language: str | None = None) -> str:
    """A date and a time in the language of the reader."""

def month(value: object, language: str | None = None) -> str:
    """A month in the language of the reader."""
```

As funções `number`, `decimal`, `date`, `date_time` e `month` usam o idioma
de `i18n.get_language()` quando `language` fica `None`. As funções `br_*` que
já existem **continuam como estão** e continuam devolvendo o formato
português: o `src/rb/maturity.py` as usa e não pode ser tocado nesta tarefa.

`src/rb/numbers.py` importa `rb.i18n` no topo. `src/rb/i18n.py` **não**
importa `rb.numbers` no topo: a função `tp` importa o formatador **dentro do
corpo**, para o módulo não importar a si mesmo em círculo.

```python
# src/rb/site.py — o que a tarefa acrescenta

def resolve_language(request: Any) -> str:
    """The language of the reader: the query, then the cookie, then the header."""

def language_switch_url(request: Any, language: str) -> str:
    """The address of this same page in the other language."""

def render_page(request: Any, render: Callable[[], str], status_code: int = 200) -> Any:
    """The page in the language of the reader, with the cookie of the choice."""
```

`resolve_language` devolve `en` ou `pt`. A precedência é: o parâmetro
`lang` da query, depois o cookie `rb_lang`, depois o cabeçalho
`Accept-Language`, e o português quando nada decide. Um idioma que não existe
não é erro: o português é o padrão. O cabeçalho `Accept-Language` só escolhe
o inglês quando a primeira língua da lista é o inglês (ou uma variante dele,
como `en-US`).

`language_switch_url` devolve o endereço da **mesma página** no outro
idioma: o mesmo caminho, a mesma query (com `lang` trocado) e o mesmo
origem. `render_page` chama `i18n.set_language` **antes** de renderizar,
devolve a `HTMLResponse` e grava o cookie `rb_lang` com o idioma escolhido.

A assinatura de cada função pública de `src/rb/templates.py` ganha um
parâmetro novo, no fim e com valor padrão, para o endereço da troca:

```python
def render_home(categories, wall_preview, base_url="", switch_url="") -> str: ...
def render_search(query, result, base_url="", summaries=None, switch_url="") -> str: ...
def render_repo(repo, panel=None, widget=None, base_url="", switch_url="") -> str: ...
def render_compare_start(name_a="", name_b="", catalog=(), base_url="", switch_url="") -> str: ...
def render_compare(repo_a, repo_b, rows, panel_a, panel_b, base_url="", catalog=(), switch_url="") -> str: ...
def render_error(title, message, base_url="", switch_url="") -> str: ...
def render_wall(entries, base_url="", switch_url="") -> str: ...
def render_embed_page(base_url="", switch_url="") -> str: ...
def render_embed_widget(entries, base_url="") -> str: ...
```

O widget embarcável (`render_embed_widget`) é um HTML que vai para dentro do
site de outro: ele **não** ganha o link de troca. As demais funções recebem
`switch_url` e o mostram.

## 6. O que fazer

### 6.0 A ordem do trabalho (leia isto antes de começar)

O arquivo `src/rb/templates.py` tem 3136 linhas e a lista de frases a traduzir
tem 183 entradas. Um despacho anterior desta mesma tarefa gastou 27 turnos
lendo e pensando e **não escreveu arquivo nenhum** antes de a janela de uso da
conta estourar. A lição é operacional, não de conteúdo:

1. **Escreva o arquivo antes de ter tudo lido.** Comece pela seção 6.1
   (o catálogo em `src/rb/i18n.py`), que é um dicionário: dá para escrever
   entrada por entrada, sem precisar do resto da página na cabeça.
2. **A lista de trabalho já está medida.** A instrumentação existe e não
   precisa ser reinventada: rode `.venv/bin/python bin/extract-i18n.py --literals`
   para a lista de frases a traduzir e `--leaks` para o que ainda escapa em
   português. As duas saídas são o painel do trabalho.
3. **Um arquivo por vez, e o oráculo depois de cada.** `bash bin/oracle.sh all`
   é lento (roda a suíte inteira). Para o passo a passo, use os dois comandos
   do ponto 2 e a suíte; o oráculo completo roda no fim.
4. **Se o orçamento apertar, deixe o trabalho escrito.** Um arquivo meio
   terminado no disco vale mais do que um plano na cabeça: o próximo despacho
   encontra o arquivo e termina. Nada de segurar a edição para o fim.

### 6.1 O catálogo (`src/rb/i18n.py`)

1. **Toda frase de prosa da página entra no catálogo.** A chave é o literal
   em português, caractere por caractere; o valor é o inglês.
2. **A entrada de uma frase com placeholder usa os mesmos nomes de
   placeholder nos dois idiomas.** O português `"substitui {saas}"` vira
   `"replaces {saas}"`.
3. **`tp` precisa das duas entradas**: a do singular e a do plural. A palavra
   do singular e a do plural são **palavras diferentes** em inglês ("1
   evaluation", "9 evaluations"), e as duas precisam de entrada.
4. **O inglês é inglês.** A tradução não é uma palavra trocada: a frase
   escrita em inglês por quem trabalha com software. O sentido é o mesmo, e
   sobretudo a **honestidade** é a mesma: "no data" continua sendo "no data",
   e uma frase que avisa que a medida veio de uma amostra continua avisando.
5. **Sem emoji.** Sem travessão novo. Sem bullet com hífen.
6. **O catálogo não traduz dado.** Nome de repositório, tópico, nome de
   modelo, métrica e caminho ficam como estão.

### 6.2 A memória do que faltou (`src/rb/i18n.py`)

A função `t` hoje devolve o português quando o catálogo não conhece a frase,
e o módulo promete saber que isso aconteceu ("`rb.i18n` also knows how to
tell that this happened, so the gate can fail instead of shipping a
half-translated page").

Implemente essa promessa:

- `fallbacks()` devolve a lista das frases servidas em português por falta
  de catálogo, **na última renderização**.
- `reset_fallbacks()` limpa a lista.
- A lista vive em uma `ContextVar`, como a do idioma: cada requisição tem a
  sua, e uma renderização de teste não contamina a outra.
- `t` registra a frase quando o catálogo não a conhece. `tp` também, para o
  singular e para o plural que o catálogo não conhece.

### 6.3 O portão (`src/rb/i18n.py`)

As duas funções de portão que já existem acusam a página em inglês quando
acham **fragmento de português** nela. Ajuste-as para o que elas prometem:

- `untranslated(html)` devolve as frases do catálogo que a página em inglês
  ainda mostra **em português**. Uma entrada cujo valor em inglês é igual à
  chave (`Widget`, `Commits`, `Releases`, `Forks`, `llms.txt`, `stars`,
  `Runtime`, `pull requests`, `VRAM: {vram} GiB`) **não** é tradução
  faltando: é a mesma palavra nos dois idiomas, e ela não pode ser contada
  como fuga.
- `portuguese_leaks(html)` devolve os fragmentos de português que a página em
  inglês mostra. Os marcadores que ele procura são de **cromo da página** (o
  cabeçalho, o rodapé, os botões, os títulos das seções) e não de dado.

O portão que **fecha a tarefa** não é esse: é o estágio `i18n` do
`bin/oracle.sh`, que mede a página renderizada nas duas línguas. Faça o
`untranslated` e o `portuguese_leaks` ficarem coerentes com ele, mas não
tente substituir a medição.

### 6.4 Os números e as datas (`src/rb/numbers.py`, `src/rb/templates.py`)

1. `src/rb/numbers.py` ganha as funções `en_*` e as funções que seguem o
   idioma, conforme as assinaturas da seção 5.
2. O formato do inglês é: número com vírgula de milhar (`66,200`), decimal
   com ponto (`1.3`), data com o mês abreviado em inglês (`Nov 17, 2026`),
   mês com o nome abreviado (`Nov 2026`).
3. `src/rb/templates.py` **deixa de ter formatador próprio**: `_thousands`,
   `_decimal` e `_date_br` passam a chamar as funções de `rb.numbers` que
   seguem o idioma, e o pluralizador `_plural` passa a contar com o número
   no formato do idioma.
4. `src/rb/maturity.py` **não é tocado** nesta tarefa: o painel de
   maturidade continua em português, com os números no formato português.
   Isso é o que a SPEC-05 conserta.

### 6.5 As páginas (`src/rb/templates.py`)

1. **Toda frase de prosa passa pelo catálogo.** Uma frase que fica fora de
   uma chamada `t()` ou `tp()` é uma frase que o leitor em inglês vai ler em
   português.
2. A forma da chamada é `t("a frase")` para uma frase sem valor e
   `t("a frase {campo}", campo=valor)` para uma frase com valor. O nome do
   placeholder é o do código, não o do texto: o português e o inglês
   compartilham o nome.
3. O `<html lang>` acompanha o idioma: `pt-BR` em português, `en` em inglês.
   São **dois** lugares: o frame (linha 780) e o widget embarcável (linha
   3094).
4. O `<title>`, a descrição da página e as do `og:title` e `og:description`
   são frases do catálogo também.
5. O link de troca vai no topo da página, ao lado da navegação, e leva o
   leitor para a mesma página no outro idioma. O rótulo do link é o nome do
   outro idioma: "English" na página em português, "Português" na página em
   inglês.
6. A busca, os botões, os títulos das seções, os rótulos dos gráficos, os
   textos do widget do bestmodel e as mensagens de erro são frases do
   catálogo.

### 6.6 A requisição (`src/rb/site.py`)

1. Cada rota de página HTML passa por `render_page`, que resolve o idioma,
   chama `i18n.set_language` **antes** de renderizar e grava o cookie.
2. Cada rota calcula o endereço da troca e o passa ao renderizador.
3. O cookie `rb_lang` vale um ano, vale para o caminho `/`, é `HttpOnly` e
   `SameSite=Lax`.
4. O idioma escolhido **não** vaza de uma requisição para a outra: a
   variável de contexto é reiniciada em cada requisição.

## 7. Verificação

```bash
.venv/bin/python bin/extract-i18n.py --literals   # a lista de trabalho: tem que encolher
.venv/bin/python bin/extract-i18n.py --leaks      # as frases que ainda vazam em português
.venv/bin/python -m pytest tests -q               # a suíte inteira
```

Depois da tarefa, a primeira lista tem que estar vazia (toda a prosa passa
pelo catálogo) e a segunda tem que estar vazia.

## Oráculo

- comando: bash bin/oracle.sh all
- exit esperado ANTES do trabalho: 1 (o estágio `i18n` falha: "the English page still shows Portuguese").
- exit esperado DEPOIS do trabalho: 0.
- exit esperado: 0

O portão mede a página renderizada nas duas línguas com dados controlados,
verifica que nenhuma frase em português sobrevive na leitura em inglês,
que os números e as datas seguem o idioma, que o `<html lang>` acompanha a
escolha, que o cookie carrega a escolha para a página seguinte e que um
idioma desconhecido não quebra a página.

**Limite declarado do portão:** ele mede as 12 páginas que ele renderiza. A
página de repositório é medida **sem** o painel de maturidade, porque o
painel fala português nesta tarefa. O RSS, o `llms.txt` e o servidor MCP
continuam em português e não são medidos.

## 9. Barra

- `src/rb/site.py` — o padrão do projeto: rota curta, o dado entra no
  renderizador, a resposta sai.
- `src/rb/templates.py` — o padrão das frases: o texto visível é literal em
  português e o código é em inglês.
- `bin/oracle.sh` — o padrão do portão: toda checagem prova uma
  **propriedade**, não a existência de um arquivo.

## 10. Proibido nesta tarefa

- Tocar qualquer arquivo fora de "Arquivos permitidos".
- Traduzir `src/rb/maturity.py`, `data/model-widget.json`, `llms.txt`, o RSS
  ou o servidor MCP.
- Inventar número, benchmark, modelo, VRAM, licença ou fonte.
- Instalar dependência nova (nenhuma foi autorizada).
- Deploy, migração, acesso a banco de produção, `rm -rf`.
- Fazer commit, push ou branch: quem versiona é o orquestrador, depois de
  revisar a entrega.
- Mudar o formato da página em português: a página em português fica
  **exatamente** como está. Os 122 testes que passam hoje continuam
  passando.

## 11. Handoff

O executor anexa aqui, no fim do arquivo, um bloco ```json válido contra o
schema de handoff do dono:

```json
{
  "task": "SPEC-04",
  "status": "done",
  "files_created": [],
  "notes": ""
}
```

Nada depois dele.

```json
{
  "task": "SPEC-04",
  "status": "done",
  "files_created": [
    "tests/test_i18n.py"
  ],
  "notes": "Entregue: o idioma do site. O leitor escolhe por ?lang=en, por cookie (rb_lang) ou pelo cabecalho Accept-Language; o <html lang> acompanha a escolha (pt-BR ou en) e o link de troca leva para a mesma pagina no outro idioma. Toda a prosa de src/rb/templates.py passa por t()/tp() e o catalogo de src/rb/i18n.py ganhou a entrada de cada frase. Os numeros e as datas seguem o idioma (1.234 em portugues, 1,234 em ingles; 17/11/2026 em portugues, Nov 17, 2026 em ingles). O modulo agora registra as frases que o catalogo nao conhece (fallbacks/reset_fallbacks), para o portao ver a pagina pela metade. O painel de maturidade (src/rb/maturity.py), o RSS, o llms.txt e o MCP continuam em portugues: sao da SPEC-05. `bash bin/oracle.sh all` sai 0 e a suite passa."
}
```
