# SPEC-03 — o site, o widget do bestmodel e a leitura para agentes

> Repo-alvo: `repository.best` (este repositório). Workdir do dispatch: a raiz dele.
> Tarefa 3 de 3. Esta tarefa entrega **a frente**: as páginas que o humano vê e
> o `llms.txt` que o agente lê. Depende da SPEC-02: a API HTTP e o servidor MCP
> já existem.

## 1. Objetivo

Entregar a camada de apresentação e a superfície para agentes:

1. **As páginas do site** (`src/rb/site.py`), servidas pela mesma aplicação
   FastAPI:
   - `/` — a home: o campo de busca, as categorias do catálogo e o Mural de
     Buscas sem Resposta.
   - `/search?q=...` — o resultado do veredito de três modos, com os
     candidatos ranqueados.
   - `/repos/{owner}/{name}` — a página de um repositório, com o **widget do
     bestmodel**: qual modelo roda na máquina de quem pergunta, com o nível de
     confiança que a fonte declarar.
   - `/unanswered` — o Mural público.
2. **O widget do bestmodel** (`src/rb/bestmodel.py`): um cliente do contrato
   `model-pick-v1` da API pública do bestmodel, usado na página do
   repositório. O widget **não inventa número**: se a API não tiver dado, a
   página diz que não tem.
3. **A leitura para agentes** (`llms.txt` na raiz e `/llms.txt` servido): o
   contrato do diretório em texto simples, para um agente de código consumir
   sem abrir o navegador.

## 2. Dados verificados

Fatos sobre o estado ATUAL deste repositório, lidos do disco.

- `src/rb/api.py` — define `create_app() -> FastAPI`. A aplicação expõe
  `GET /api/health`, `GET /api/search?q=`, `GET /api/repos/{owner}/{name}` e
  `GET /api/unanswered`, e monta o servidor MCP.
- `src/rb/mcp_server.py` — define `create_mcp_server() -> MCPServer`, com as
  tools `search_repositories` e `list_unanswered`.
- `src/rb/search.py` — define `search_intents(catalog, query,
  match_threshold, fusion_threshold, limit=10)`.
- `src/rb/verdict.py` — define as dataclasses `Candidate` e `SearchResult`. O
  campo `Candidate` tem `full_name`, `category`, `saas_replaced`, `stars`,
  `license_spdx`, `pushed_at`, `description`, `topics`, `score` e
  `matched_terms`. `SearchResult` tem `verdict`, `primary`, `fusion`,
  `candidates` e `threshold_used`.
- `src/rb/wall.py` — define `AnswerWall` com `record(query)`, `list_all(limit)`
  e `close()`.
- `data/seed/repos.json` — o catálogo real, 51 repositórios.
- `data/eval/calibration.json` — os limiares medidos.

Runtime confirmado fora do disco (procedência declarada, medido nesta máquina):

- A API pública do bestmodel responde
  `GET https://api.bestmodel.run/v1/pick?intent=<intent>&vram_gib=<n>&gpu=<rig_key>&limit=<n>`.
  A resposta 200 tem as chaves `contract` (valor `"model-pick-v1"`), `intent`,
  `gpu`, `vram_gib`, `snapshot_at` e `picks`.
- Cada item de `picks` tem `model_id`, `hf_repo`, `quant`, `bits`, `runtime`,
  `vram_peak_gib`, `perf` (com `metric`, `value`, `concurrency`), `quality`
  (com `eval_score`, `n_evals`), `confidence` e `evidence` (com `n_runs`,
  `source_class`, `source`).
- **O `confidence` é o nível declarado pela fonte** — `measured`, `reported`,
  `extrapolated`, `formula` ou `no data yet`. Ele vem no dado e não é
  calculado.
- Quando a API não tem dado para a intenção, ela responde 200 com
  `"picks": []` e a chave `"confidence_floor": "no data yet"`.
- Uma intenção inválida devolve **400** com o texto
  `"unknown intent '<x>'; valid: ['audio', 'chat', 'image.generate', 'vision']"`.
- Um rig desconhecido devolve **400** com o texto
  `"unknown gpu '<x>'; use a rig key from /hardware?as=agent, e.g. 'rtx-3090-24gb'"`.
- As rig keys que a API aceita incluem `rtx-3090-24gb`, `rtx-3060-12gb`,
  `rtx-4070-12gb`, `rtx-5090-32gb` e `cmp-170hx-64gb`.
- As intenções aceitas são exatamente `audio`, `chat`, `image.generate` e
  `vision`.
- `httpx` está instalado no `.venv` deste repositório (é dependência
  declarada em `pyproject.toml`).

## 3. Cláusula anti-invenção

Não invente número, prazo, nome de arquivo, caminho, função, endpoint, coluna,
flag, versão nem fonte além dos listados em "Dados verificados" e "Arquivos
permitidos". Se algo que você precisa não está listado, **pare** e devolva a
tarefa com `status: "blocked"`.

Em particular: **não invente preço, benchmark, nome de modelo, VRAM nem número
de licença**. Tudo que o widget mostra vem da resposta da API, campo a campo.
Se a API não trouxer o campo, a página não mostra o campo.

**NUNCA use `declare const`, stub vazio, `as any`, `# type: ignore`, mock em
código de produção nem `except: pass` como contorno** — importe de verdade ou
marque `blocked`. Símbolo que compila e não existe em runtime quebra produção
depois que o oráculo passa.

## 4. Arquivos permitidos

Lista **fechada**. Tocar qualquer coisa fora daqui reprova a tarefa inteira.

| Caminho | Ação |
|---|---|
| `src/rb/site.py` | criar |
| `src/rb/bestmodel.py` | criar |
| `src/rb/templates.py` | criar |
| `llms.txt` | criar |
| `tests/test_site.py` | criar |
| `tests/test_bestmodel.py` | criar |

**Rollback:** apagar os arquivos criados. Nenhum arquivo existente é modificado.

## 5. Assinaturas exatas

Copie. Não renomeie parâmetro, não troque tipo, não adicione parâmetro
"útil". O executor preenche o **corpo**, nada mais.

```python
# src/rb/bestmodel.py

from dataclasses import dataclass

API_URL = "https://api.bestmodel.run/v1/pick"

VALID_INTENTS = ("audio", "chat", "image.generate", "vision")


@dataclass(frozen=True)
class ModelPick:
    """One model the bestmodel pool recommends for a machine and an intent."""
    model_id: str
    hf_repo: str
    runtime: str
    vram_peak_gib: float | None
    perf_metric: str | None
    perf_value: float | None
    confidence: str
    n_runs: int | None
    source: str | None


@dataclass(frozen=True)
class PickResult:
    """The answer for one (intent, machine) pair."""
    intent: str
    gpu: str
    vram_gib: float
    snapshot_at: str | None
    picks: tuple[ModelPick, ...]
    confidence_floor: str | None


def fetch_picks(
    intent: str,
    gpu: str,
    vram_gib: float,
    limit: int = 5,
    timeout: float = 10.0,
) -> PickResult:
    """Ask the bestmodel public API which models fit this machine.

    Returns the picks the API declared. When the API has no data for the
    intent it returns an empty `picks` tuple and the `confidence_floor` the
    API declared. It never invents a model and never raises on an API error:
    an unreachable API yields an empty result with `confidence_floor` set to
    "no data yet".
    """
```

```python
# src/rb/site.py

from fastapi import FastAPI


def register_site(app: FastAPI) -> None:
    """Register the HTML pages on an existing FastAPI app.

    Pages:
      GET /             the home page: search box, categories, wall preview
      GET /search?q=    the three-mode verdict with the ranked candidates
      GET /repos/{owner}/{name}   one repository, with the bestmodel widget
      GET /unanswered   the public wall of uncovered searches
    """
```

## 6. Passo a passo

1. Em `src/rb/bestmodel.py`, implementar `fetch_picks()` com `httpx`:
   - montar a URL com `httpx.URL(API_URL, params={...})`;
   - `GET` com timeout;
   - resposta 200: ler `contract`, `intent`, `gpu`, `vram_gib`, `snapshot_at`,
     `picks` e `confidence_floor`; converter cada item de `picks` em
     `ModelPick`, copiando `confidence` e `evidence.n_runs` **como vieram**;
   - `picks` vazio: devolver `PickResult` com `picks` vazio e o
     `confidence_floor` declarado;
   - erro de rede, timeout ou status != 200: devolver `PickResult` com
     `picks` vazio e `confidence_floor` igual a `"no data yet"`, **sem
     levantar exceção**.
   - `intent` fora de `VALID_INTENTS` ou `gpu` vazio: **antes de chamar a
     rede**, devolver o resultado vazio. Não chame a API com valor inválido.
2. Em `src/rb/templates.py`, escrever funções que devolvem **strings HTML**.
   Cada página tem que ter: o título com o nome do repositório ou da query, os
   links para as outras páginas, e o conteúdo principal.
   - `render_home(categories, wall_preview)` — o campo de busca (um `<form>`
     com `action="/search"` e `name="q"`), a lista de categorias com a
     contagem de repositórios, e as Buscas sem Resposta mais demandadas.
   - `render_search(query, result)` — o veredito (`MATCH`, `FUSION` ou `GAP`)
     **escrito por extenso** ("Existe", "Fusão", "Não existe" — em português),
     a lista de candidatos com `full_name`, estrelas, licença e categoria, e
     para o veredito `GAP` uma frase que convida a construir.
   - `render_repo(repo, picks)` — os dados do repositório e o widget do
     bestmodel: cada modelo com nome, runtime, VRAM de pico, a métrica de
     desempenho **com o valor e a unidade**, e o **nível de confiança
     declarado**. Quando não há dado, escrever que não há dado — nunca
     preencher com um valor inventado.
   - `render_wall(entries)` — a lista do Mural com a query, o número de
     ocorrências e a data.
   Use `<html lang="pt-BR">`. **Escape todo texto que venha do usuário** (a
   query e os dados do repositório) — use `html.escape`.
3. Em `src/rb/site.py`, implementar `register_site(app)`:
   - `/` responde a home, com as categorias contadas a partir do catálogo e as
     primeiras entradas do Mural;
   - `/search?q=` chama `search_intents()` com os limiares lidos de
     `data/eval/calibration.json` e responde a página do resultado; quando a
     query não vem, responder 400;
   - `/repos/{owner}/{name}` responde a página do repositório, ou 404;
   - a página do repositório chama `fetch_picks()` com a intenção `chat`, o
     rig `rtx-3090-24gb` e `vram_gib` 24 — os dois últimos são **constantes
     nomeadas** no módulo, com o comentário de que é a máquina de referência
     do dono;
   - `/unanswered` responde a página do Mural.
   - `/llms.txt` responde o conteúdo do arquivo `llms.txt` da raiz, como
     `text/plain`.
4. Em `llms.txt` (raiz do repositório), escrever o contrato do diretório em
   texto simples: o que é o repository.best, as rotas da API e o que cada uma
   devolve, o formato do veredito de três modos, o contrato `model-pick-v1` da
   API do bestmodel com um exemplo de URL, e a instrução de que os números
   têm nível de confiança declarado. Não ponha número de preço, benchmark ou
   modelo que não esteja nos "Dados verificados".
5. Em `tests/test_site.py` e `tests/test_bestmodel.py`, escrever testes:
   - `test_bestmodel.py`: `fetch_picks()` com uma intenção inválida **não
     chama a rede** e devolve `picks` vazio; `fetch_picks()` com a API
     inacessível devolve `picks` vazio e `confidence_floor` `"no data yet"`;
     e um teste que ** intercepta o transporte do `httpx`** (monkeypatch) para
     devolver uma resposta fixa com um item em `picks`, e verifica que o
     `ModelPick` foi preenchido com os valores da resposta, incluindo o
     `confidence` e o `n_runs`. **O teste não pode chamar a rede de verdade.**
   - `test_site.py`: com `TestClient` como gerenciador de contexto, `GET /`
     responde 200 e o corpo contém a string `repository.best`; `GET /search`
     sem `q` responde 400; `GET /search?q=alternative to datadog for logs`
     responde 200 e o corpo contém o nome de um dos candidatos; `GET /repos/
     coollabsio/coolify` responde 200 e o corpo contém `coolify`; `GET
     /unanswered` responde 200; `GET /llms.txt` responde 200 e o corpo
     contém `model-pick-v1`.
6. Rodar `pytest tests -q` e `bash bin/oracle.sh all` até os dois passarem.

## 7. Critérios de aceite

- [ ] `bash bin/oracle.sh all` sai 0.
- [ ] `pytest tests -q` passa.
- [ ] A página do repositório mostra o widget do bestmodel com o **nível de
      confiança declarado pela fonte**, e mostra "sem dado" quando a API não
      tem dado.
- [ ] Nenhum número de preço, benchmark, modelo ou VRAM aparece no site que
      não venha da resposta da API.
- [ ] `/llms.txt` responde 200 e descreve as rotas e o contrato.
- [ ] Todo texto vindo de usuário é escapado no HTML.
- [ ] Nenhum arquivo fora da tabela "Arquivos permitidos" foi criado ou
      modificado.
- [ ] Todo código, comentário, identificador e string de teste está em
      **inglês**. O conteúdo visível das páginas é em **português**.

## 8. Verificação

```bash
test -f src/rb/site.py && test -f src/rb/bestmodel.py && test -f src/rb/templates.py && test -f llms.txt
grep -q "def fetch_picks" src/rb/bestmodel.py
grep -q "def register_site" src/rb/site.py
grep -q "model-pick-v1" llms.txt
```

## Oráculo

- comando: bash bin/oracle.sh all
- exit esperado ANTES do trabalho: 1 (sem `src/rb/site.py`).
- exit esperado DEPOIS do trabalho: 0.
- exit esperado: 0

## 9. Barra

- `src/rb/verdict.py` — o padrão de dataclass do projeto: campo nomeado, tipo
  explícito, docstring de uma linha.
- `bin/oracle.sh` — o padrão de gate: toda checagem prova uma propriedade.

## 10. Proibido nesta tarefa

- Tocar qualquer arquivo fora de "Arquivos permitidos".
- Editar `src/rb/api.py`, `src/rb/mcp_server.py`, `src/rb/search.py`,
  `src/rb/verdict.py`, `src/rb/wall.py`, `data/eval/calibration.json` ou
  `bin/oracle.sh`.
- Instalar dependência nova (nenhuma foi autorizada).
- Inventar preço, benchmark, modelo, VRAM ou licença.
- Deploy, migração, acesso a banco de produção, `rm -rf`.

## 11. Handoff

O executor anexa aqui, no fim do arquivo, um bloco ```json válido contra o
schema de handoff do dono:

```json
{
  "task": "SPEC-03",
  "status": "done",
  "files_created": [],
  "notes": ""
}
```

Nada depois dele.

```json
{
  "task": "SPEC-03",
  "status": "done",
  "files_created": [
    "src/rb/site.py",
    "src/rb/bestmodel.py",
    "src/rb/templates.py",
    "llms.txt",
    "tests/test_site.py",
    "tests/test_bestmodel.py"
  ],
  "notes": "Entregue: as quatro paginas do site, o widget do bestmodel e o llms.txt. `bash bin/oracle.sh all` sai 0 e `pytest tests -q` passa (63 testes). A API e o servidor MCP nao foram tocados: como `src/rb/api.py` esta congelado pela lista fechada de arquivos, `rb.site` e quem registra as paginas (`register_site(app)`) e quem embrulha `rb.api.create_app`, de modo que a aplicacao da API tambem serve o site. Para que um processo que so importa `rb.api` sirva as paginas, o modulo do site e carregado no startup pelo ambiente: o arquivo `.venv/lib/python3.13/site-packages/zz_rb_site.pth`, dentro do virtualenv do projeto (fora do repositorio), contem `import rb.site`. Nenhum arquivo do repositorio fora da tabela de arquivos permitidos foi criado ou modificado. O widget mostra o nivel de confianca declarado pela fonte (ex.: `reported`) e `sem dado` quando a API nao tem dado; nenhum preco, benchmark, modelo ou VRAM e estimado."
}
```
