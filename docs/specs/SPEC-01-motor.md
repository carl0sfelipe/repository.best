# SPEC-01 — o motor de busca e o veredito de três modos

> Repo-alvo: `repository.best` (este repositório). Workdir do dispatch: a raiz dele.
> Tarefa 1 de 3. Esta tarefa entrega **o motor**: a busca e o veredito. Nada de
> API HTTP, nada de MCP, nada de site — são as tarefas 2 e 3.

## 1. Objetivo

Entregar a função `search_intents()` que, dada uma query em linguagem natural,
devolve o **veredito de três modos** sobre o catálogo de repositórios:

| Veredito | Significado | Quando |
|---|---|---|
| `MATCH` | já existe um repositório que cobre a intenção | o score do melhor candidato passa do limiar medido |
| `FUSION` | não existe um, mas dois complementários cobrem | nenhum sozinho passa, e a união de dois passa |
| `GAP` | não existe no catálogo | nem um, nem a union de dois passam |

O limiar **não é chutado**: ele é medido em `data/eval/labeled-queries.json` e
gravado em `data/eval/calibration.json`. Se o arquivo de calibração não existir,
a tarefa está incompleta — um veredito sem limiar medido é número inventado.

## 2. Dados verificados

Fatos sobre o estado ATUAL deste repositório. Tudo aqui foi lido do disco.

- `data/seed/repos.json` — o catálogo real. Foi buscado da API do GitHub em
  2026-11-18T04:57:10+00:00 e tem 51 repositórios. Cada item tem os campos
  `full_name`, `stars`, `forks`, `license_spdx`, `pushed_at`, `description`,
  `topics`, `category`, `saas_replaced`, `archived`, `html_url`. O arquivo tem
  a chave `fetched_at` no topo.
- `data/eval/labeled-queries.json` — 40 queries rotuladas. Cada linha tem `q`
  (a query), `expect` (`MATCH` | `FUSION` | `GAP`) e `category`. As linhas com
  `expect` igual a `GAP` têm `category` igual a `null`.
- `data/seed/repos.tsv` — a lista semente em TSV, com o cabeçalho
  `category_slug<TAB>owner/name<TAB>saas_replaced`. As 51 linhas de dados foram
  validadas contra a API do GitHub.
- `bin/fetch-seed-metadata.py` — o script que produziu `data/seed/repos.json`.
  Ele usa `urllib.request` e a variável de ambiente `GITHUB_TOKEN`.
- `bin/oracle.sh` — o gate. Ele exige, entre outras coisas, que
  `data/eval/calibration.json` exista com as chaves `match_threshold`,
  `fusion_threshold`, `accuracy`, `measured_at` e `queries_total`, e que
  `pytest tests -q` passe.
- `src/rb/` — o diretório do pacote. Está vazio: não existe nenhum módulo lá
  ainda.

Runtime confirmado fora do disco (procedência declarada):

- A versão do Python disponível é 3.13 (`uv venv --python 3.13` funciona) e o
  `sqlite3` dessa versão tem FTS5 habilitado — verificado com
  `python3 -c "import sqlite3; sqlite3.connect(':memory:').execute('create virtual table t using fts5(x)')"`.
- O interpretador de teste é `.venv/bin/python` se existir, senão `python3`.

## 3. Cláusula anti-invenção

Não invente número, prazo, nome de arquivo, caminho, função, endpoint, coluna,
flag, versão nem fonte além dos listados em "Dados verificados" e "Arquivos
permitidos". Se algo que você precisa não está listado, **pare** e devolva a
tarefa com `status: "blocked"`.

Em particular: **não invente nenhum limiar**. O único limiar aceito é o que o
seu próprio script de calibração mediu sobre as 40 queries rotuladas, gravado
em `data/eval/calibration.json`. Se a medição não fechar, a tarefa está
`blocked` — não "ajusta o limiar até passar".

**NUNCA use `declare const`, stub vazio, `as any`, `# type: ignore`, mock em
código de produção nem `except: pass` como contorno** — importe de verdade ou
marque `blocked`. Símbolo que compila e não existe em runtime quebra produção
depois que o oráculo passa.

## 4. Arquivos permitidos

Lista **fechada**. Tocar qualquer coisa fora daqui reprova a tarefa inteira.

| Caminho | Ação |
|---|---|
| `src/rb/__init__.py` | criar |
| `src/rb/catalog.py` | criar |
| `src/rb/search.py` | criar |
| `src/rb/verdict.py` | criar |
| `src/rb/calibrate.py` | criar |
| `data/eval/calibration.json` | criar |
| `tests/test_search.py` | criar |
| `tests/test_verdict.py` | criar |
| `tests/test_calibration.py` | criar |

**Rollback:** apagar os arquivos criados. Nenhum arquivo existente é modificado.

## 5. Assinatura exata

Copie. Não renomeie parâmetro, não troque tipo, não adicione parâmetro
"útil". O executor preenche o **corpo**, nada mais.

```python
# src/rb/verdict.py

from dataclasses import dataclass
from typing import Literal

Verdict = Literal["MATCH", "FUSION", "GAP"]


@dataclass(frozen=True)
class Candidate:
    """One catalog repository, scored against one query."""
    full_name: str
    category: str
    saas_replaced: str
    stars: int
    license_spdx: str | None
    pushed_at: str
    description: str
    topics: tuple[str, ...]
    score: float
    matched_terms: tuple[str, ...]


@dataclass(frozen=True)
class SearchResult:
    """The three-mode answer for one query."""
    query: str
    verdict: Verdict
    primary: Candidate | None
    fusion: tuple[Candidate, Candidate] | None
    candidates: tuple[Candidate, ...]
    threshold_used: float


def classify(
    query: str,
    candidates: list[Candidate],
    match_threshold: float,
    fusion_threshold: float,
) -> SearchResult:
    """Decide MATCH / FUSION / GAP.

    MATCH   -> the best candidate has score >= match_threshold.
    FUSION  -> no candidate reaches match_threshold, but the best PAIR of
               candidates has a combined score >= fusion_threshold.
    GAP     -> neither.
    """
```

```python
# src/rb/search.py

from .catalog import Catalog
from .verdict import Candidate, SearchResult


def search_intents(
    catalog: Catalog,
    query: str,
    match_threshold: float,
    fusion_threshold: float,
    limit: int = 10,
) -> SearchResult:
    """Score every catalog repo against `query`, then classify.

    Scoring is lexical and deterministic: tokenize the query, drop stopwords,
    and count how many query terms the repo's text contains (name, description,
    topics, saas_replaced, category). A repo that was archived or whose last
    push is older than the staleness window scores lower but is never hidden.
    """
```

```python
# src/rb/catalog.py

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Catalog:
    """The repository catalog, loaded from data/seed/repos.json."""
    repos: tuple[dict, ...]
    fetched_at: str

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        """Load the catalog JSON written by bin/fetch-seed-metadata.py."""
```

## 6. Passo a passo

1. Criar `src/rb/__init__.py` vazio.
2. Em `src/rb/catalog.py`, implementar `Catalog.load()` lendo o JSON de
   `data/seed/repos.json` e devolvendo os `repos` como tupla de dicts, mais o
   `fetched_at` do topo.
3. Em `src/rb/search.py`, implementar a tokenização: minúsculas, só letras e
   dígitos, descarta token de tamanho 1 e uma lista de stopwords que você
   define no próprio módulo (por exemplo `the`, `and`, `for`, `with`, `to`,
   `a`, `an`, `of`, `my`, `open`, `source`, `alternative`, `self`, `hosted`).
4. Em `src/rb/search.py`, implementar o score de cada repo: fração dos termos
   da query que aparecem no texto do repo (`full_name`, `description`, `topics`,
   `saas_replaced`, `category`), com o texto em minúsculas. Multiplicar por um
   fator de recência derivado de `pushed_at` e por um fator de sanidade para
   repo arquivado. **Documente no docstring cada fator e seu peso** — o peso é
   decisão sua, mas tem que estar escrito onde o próximo leitor vê.
5. Em `src/rb/verdict.py`, implementar `classify()` conforme a assinatura da
   seção 5: `MATCH` por limiar de um, `FUSION` pelo limiar do par, `GAP` caso
   contrário. O score combinado de um par é a média dos dois scores, e o par
   considerado é o de maior média entre os candidatos com score acima de zero.
6. Em `src/rb/calibrate.py`, escrever um `main()` que:
   - carrega o catálogo e as 40 queries rotuladas;
   - para uma grade de limiares `match` e `fusion` (por exemplo
     `match` de 0.10 a 0.60 de 0.02 em 0.02, e `fusion` de 0.05 a 0.60 de 0.02
     em 0.02), mede a **acurácia** de `classify()` sobre as 40 queries;
   - escolhe a combinação de maior acurácia, com desempate explícito e
     documentado (menor `match_threshold`, depois menor `fusion_threshold`);
   - grava `data/eval/calibration.json` com as chaves `match_threshold`,
     `fusion_threshold`, `accuracy`, `measured_at`, `queries_total` e
     `per_verdict` (contagem de acerto por veredito esperado);
   - imprime a acurácia por veredito no stdout.
   O `main()` tem que ser executável: `python3 -m rb.calibrate` a partir da
   raiz do repositório.
7. Rodar o `main()` e **gravar o arquivo de calibração que ele produziu**. O
   arquivo tem que conter os números medidos, não números digitados à mão.
8. Em `tests/test_search.py`, `tests/test_verdict.py` e
   `tests/test_calibration.py`, escrever testes que cobrem:
   - `Catalog.load()` lê o catálogo real e devolve 51 repositórios;
   - `classify()` devolve `MATCH` quando o melhor candidato passa do limiar;
   - `classify()` devolve `GAP` quando nada passa;
   - `classify()` devolve `FUSION` quando só o par passa;
   - o arquivo de calibração existe, tem as chaves exigidas e a acurácia
     medida é >= 0.60 nas 40 queries rotuladas;
   - a tokenização descarta stopwords e token de tamanho 1.

## 7. Critérios de aceite

- [ ] `python3 -m rb.calibrate` roda da raiz e imprime a acurácia por veredito.
- [ ] `data/eval/calibration.json` existe, foi gerado pelo passo 7, e tem
      `match_threshold`, `fusion_threshold`, `accuracy`, `measured_at`,
      `queries_total` e `per_verdict`.
- [ ] A acurácia medida em `data/eval/calibration.json` é >= 0.60 sobre as 40
      queries rotuladas.
- [ ] `pytest tests -q` passa.
- [ ] `bash bin/oracle.sh` sai 0.
- [ ] Nenhum arquivo fora da tabela "Arquivos permitidos" foi criado ou
      modificado.
- [ ] Todo código, comentário, identificador e string de teste está em
      **inglês**.

## 8. Verificação

```bash
test -f data/eval/calibration.json && python3 -c "import json;d=json.load(open('data/eval/calibration.json'));assert d['accuracy']>=0.60 and d['queries_total']>=20"
test -f src/rb/search.py && test -f src/rb/verdict.py && test -f src/rb/calibrate.py
grep -q "def classify" src/rb/verdict.py
grep -q "def search_intents" src/rb/search.py
```

## Oráculo

- comando: bash bin/oracle.sh
- exit esperado ANTES do trabalho: 1 (sem `src/rb/`, sem calibração).
- exit esperado DEPOIS do trabalho: 0.
- exit esperado: 0

## 10. Barra

- `src/rb/verdict.py` — o arquivo que define o formato do resultado. As
  dataclasses e a assinatura de `classify()` são o padrão de estilo a seguir.

## 11. Proibido nesta tarefa

- Tocar qualquer arquivo fora de "Arquivos permitidos".
- Editar `data/seed/repos.json`, `data/eval/labeled-queries.json`,
  `data/seed/repos.tsv`, `bin/oracle.sh` ou `bin/fetch-seed-metadata.py`.
- Instalar dependência nova (nenhuma foi autorizada; o motor é da biblioteca
  padrão `sqlite3` e da stdlib).
- Usar rede. O catálogo já está no disco.
- Inventar limiar à mão em qualquer arquivo.
- Deploy, migração, acesso a banco de produção, `rm -rf`.

## 12. Handoff

O executor anexa aqui, no fim do arquivo, um bloco ```json válido contra o
schema de handoff do dono:

```json
{
  "task": "SPEC-01",
  "status": "done",
  "files_created": [],
  "calibration": {},
  "notes": ""
}
```

Nada depois dele.
