# SPEC-02 — a API HTTP e o servidor MCP

> Repo-alvo: `repository.best` (este repositório). Workdir do dispatch: a raiz dele.
> Tarefa 2 de 3. Esta tarefa constrói **a superfície**: a API HTTP que o site e o
> Mural de Buscas sem Resposta consomem, e o servidor MCP para agentes.
> Depende da SPEC-01: o motor (`src/rb/search.py`, `src/rb/verdict.py`,
> `src/rb/catalog.py`) e a calibração já existem.

## 1. Objetivo

Entregar três peças que transformam o motor em serviço:

1. **A API HTTP** (`src/rb/api.py`) com quatro rotas:
   - `GET /api/search?q=<texto>` — devolve o veredito de três modos, os
     candidatos ranqueados e, quando o veredito é `GAP`, registra a intenção no
     Mural de Buscas sem Resposta.
   - `GET /api/repos/{owner}/{name}` — o detalhe de um repositório do catálogo.
   - `GET /api/unanswered` — o Mural: as Buscas sem Resposta registradas.
   - `GET /api/health` — o estado do serviço.
2. **A persistência do Mural** (`src/rb/wall.py`) em SQLite, com deduplicação
   por similaridade: uma intenção nova que seja equivalente a uma já registrada
   incrementa a contagem dela em vez de criar uma linha nova.
3. **O servidor MCP** (`src/rb/mcp_server.py`) expondo a busca para agentes de
   código, montado na mesma aplicação FastAPI.

## 2. Dados verificados

Fatos sobre o estado ATUAL deste repositório, lidos do disco.

- `src/rb/catalog.py` — define a dataclass `Catalog` com `repos` e
  `fetched_at`, e oclassmethod `load(path)`. O motor da tarefa anterior.
- `src/rb/search.py` — define `search_intents(catalog, query,
  match_threshold, fusion_threshold, limit=10)`, que devolve um
  `SearchResult`.
- `src/rb/verdict.py` — define as dataclasses `Candidate` e `SearchResult`, o
  tipo `Verdict` (`Literal["MATCH", "FUSION", "GAP"]`) e a função
  `classify(query, candidates, match_threshold, fusion_threshold)`. O campo
  `SearchResult.verdict` é o veredito de três modos.
- `data/eval/calibration.json` — os limiares medidos. Tem as chaves
  `match_threshold` e `fusion_threshold`, que a API tem que LER do arquivo.
- `data/seed/repos.json` — o catálogo real, 51 repositórios.
- `bin/oracle.sh` — o gate. Ele aceita um argumento de estágio: `core`
  (padrão), `api` ou `all`. No estágio `api` ele exige que `src/rb/api.py`
  exista e que quatro chamadas HTTP respondam com 200 e com o formato certo.
- `pyproject.toml` — declara as dependências `fastapi`, `uvicorn`, `httpx` e
  `mcp`, e a configuração do pytest com `pythonpath = ["src"]` e
  `testpaths = ["tests"]`.
- `conftest.py` — na raiz, acrescenta `src/` ao `sys.path`.

Runtime confirmado fora do disco (procedência declarada, medido nesta máquina):

- A versão do pacote `mcp` instalada é **2.3.0**. Nela, `FastMCP` **não
  existe** — foi renomeado. A classe correta é `MCPServer`, importada de
  `mcp.server.mcpserver`.
- `MCPServer.streamable_http_app()` aceita os argumentos `streamable_http_path`
  (padrão `"/mcp"`) e `host` (padrão `"127.0.0.1"`). O app devolvido é um
  Starlette cujas rotas são `['/mcp']`.
- **O transporte valida o header `Host`.** Com o `host` padrão, um request de
  teste com `Host: testserver` recebe **421 Invalid Host header**. Passando
  `host="testserver"` o mesmo request recebe **200**.
- **A sessão precisa do lifespan rodando.** Sem `async with
  mcp.session_manager.run():` no lifespan da aplicação, o request levanta
  `RuntimeError: Task group is not initialized`.
- Montado com o lifespan correto e o `host` correto, `POST /mcp` com corpo
  JSON-RPC `initialize` responde **200** e devolve o header `mcp-session-id`; o
  `POST /mcp` seguinte com `tools/list` e o header `mcp-session-id` responde
  **200** com a lista de tools.
- O `TestClient` do FastAPI precisa ser usado como gerenciador de contexto
  (`with TestClient(app) as client:`) para que o lifespan suba e desça.

## 3. Cláusula anti-invenção

Não invente número, prazo, nome de arquivo, caminho, função, endpoint, coluna,
flag, versão nem fonte além dos listados em "Dados verificados" e "Arquivos
permitidos". Se algo que você precisa não está listado, **pare** e devolva a
tarefa com `status: "blocked"`.

Em particular: **não invente limiar**. Os limiares da API são lidos de
`data/eval/calibration.json`. Não chame `classify()` com um número digitado no
código.

**NUNCA use `declare const`, stub vazio, `as any`, `# type: ignore`, mock em
código de produção nem `except: pass` como contorno** — importe de verdade ou
marque `blocked`. Símbolo que compila e não existe em runtime quebra produção
depois que o oráculo passa.

## 4. Arquivos permitidos

Lista **fechada**. Tocar qualquer coisa fora daqui reprova a tarefa inteira.

| Caminho | Ação |
|---|---|
| `src/rb/api.py` | criar |
| `src/rb/wall.py` | criar |
| `src/rb/mcp_server.py` | criar |
| `tests/test_api.py` | criar |
| `tests/test_wall.py` | criar |
| `tests/test_mcp.py` | criar |

**Rollback:** apagar os arquivos criados. Nenhum arquivo existente é modificado.

## 5. Assinaturas exatas

Copie. Não renomeie parâmetro, não troque tipo, não adicione parâmetro
"útil". O executor preenche o **corpo**, nada mais.

```python
# src/rb/wall.py

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UnansweredQuery:
    """One recorded search that the catalog did not cover."""
    id: int
    query: str
    occurrences: int
    first_seen: str
    last_seen: str


class AnswerWall:
    """The public wall of searches the catalog did not cover.

    Deduplication is lexical: two queries are the same demand when their
    normalized token sets overlap at least as much as the threshold passed to
    record(). The threshold is a constant of this module, named and documented.
    """

    def __init__(self, path: Path) -> None:
        """Open (or create) the SQLite database at `path`."""

    def record(self, query: str) -> UnansweredQuery:
        """Record a gap, or bump the occurrence count of an equivalent one."""

    def list_all(self, limit: int = 50) -> list[UnansweredQuery]:
        """The wall, most demanded first."""

    def close(self) -> None:
        """Close the database."""
```

```python
# src/rb/api.py

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Build the FastAPI application.

    The app exposes:
      GET /api/health
      GET /api/search?q=...
      GET /api/repos/{owner}/{name}
      GET /api/unanswered

    It also mounts the MCP server at /mcp.
    """
```

```python
# src/rb/mcp_server.py

from mcp.server.mcpserver import MCPServer


def create_mcp_server() -> MCPServer:
    """Build the MCP server exposing the catalog search to coding agents.

    Tools:
      search_repositories(query) -> the three-mode verdict and candidates.
      list_unanswered(limit)     -> the wall of uncovered searches.
    """
```

## 6. Passo a passo

1. Em `src/rb/wall.py`, implementar `AnswerWall` com SQLite (stdlib
   `sqlite3`). Criar a tabela no `__init__` se ela não existir. Guardar `id`,
   `query`, `occurrences`, `first_seen`, `last_seen`.
2. Em `src/rb/wall.py`, implementar a deduplicação lexical: normalizar a query
   (minúsculas, só letras e dígitos, sem token de tamanho 1), comparar com as
   queries já registradas e considerar equivalente quando a fração de tokens em
   comum for >= o limiar do módulo. O limiar é uma constante **com nome** e
   **documentada no docstring**. Quando equivalente: `occurrences += 1`,
   `last_seen` atualizado. Quando não: nova linha com `occurrences = 1`.
   `first_seen`/`last_seen` são timestamps ISO-8601 em UTC.
3. Em `src/rb/api.py`, implementar `create_app()`:
   - carregar o catálogo de `data/seed/repos.json` e os limiares de
     `data/eval/calibration.json` **na criação da aplicação** (uma vez, não a
     cada request);
   - criar a `AnswerWall` num arquivo de banco dentro de `data/`, e fechá-la no
     shutdown;
   - `GET /api/health` responde `{"status": "ok", "repos": <n>, "fetched_at":
     <string>}`, com `n` e `fetched_at` vindos do catálogo;
   - `GET /api/search?q=` chama `search_intents()` com os limiares lidos do
     arquivo de calibração e responde o veredito, os candidatos e, **quando o
     veredito for `GAP`**, registra a query no Mural;
   - `GET /api/repos/{owner}/{name}` responde o repositório do catálogo, ou 404
     se ele não existir;
   - `GET /api/unanswered` responde a lista do Mural, do mais demandado para o
     menos.
4. Em `src/rb/mcp_server.py`, implementar `create_mcp_server()` com
   `MCPServer(name="repository.best")` e as tools `search_repositories` e
   `list_unanswered`. As tools **reusam** o motor e o Mural — elas não
   reimplementam a busca.
5. Em `src/rb/api.py`, montar o servidor MCP na aplicação com o lifespan que
   roda `mcp.session_manager.run()`, e passar o `host` que o transporte exige
   para o seu ambiente de teste. **Não monte em `/mcp`** — o app MCP já serve
   a rota `/mcp`, e montar por cima faz a rota ficar `/mcp/mcp`.
6. Escrever `tests/test_api.py`, `tests/test_wall.py` e `tests/test_mcp.py`:
   - `test_wall.py`: registrar uma query devolve `occurrences == 1`; registrar
     de novo uma query equivalente devolve `occurrences == 2` e **não** cria
     uma segunda linha; uma query muito diferente cria a segunda linha.
   - `test_api.py`: com `TestClient` usado como gerenciador de contexto,
     `GET /api/health` responde 200; `GET /api/search?q=alternative to datadog
     for logs` responde 200 e o corpo tem `verdict` valendo um de `MATCH`,
     `FUSION`, `GAP`; `GET /api/unanswered` responde 200 com uma lista;
     `GET /api/repos/coollabsio/coolify` responde 200; `GET /api/repos/nao/existe`
     responde 404.
   - `test_mcp.py`: `POST /mcp` com corpo `initialize` responde 200 e devolve o
     header `mcp-session-id`; o `POST /mcp` seguinte com `tools/list` e esse
     header responde 200 e a lista contém `search_repositories`.
7. Rodar `pytest tests -q` e `bash bin/oracle.sh api` até os dois passarem.

## 7. Critérios de aceite

- [ ] `bash bin/oracle.sh api` sai 0.
- [ ] `pytest tests -q` passa.
- [ ] `GET /api/search?q=alternative to datadog for logs` responde 200 com um
      veredito válido, e o veredito não é inventado: ele vem de
      `classify()` com os limiares de `data/eval/calibration.json`.
- [ ] `GET /api/unanswered` responde 200 com uma lista JSON.
- [ ] O Mural deduplica: duas queries equivalentes contam como uma só.
- [ ] `POST /mcp` com `initialize` responde 200 e `tools/list` responde 200.
- [ ] Nenhum arquivo fora da tabela "Arquivos permitidos" foi criado ou
      modificado.
- [ ] Todo código, comentário, identificador e string de teste está em
      **inglês**.

## 8. Verificação

```bash
test -f src/rb/api.py && test -f src/rb/wall.py && test -f src/rb/mcp_server.py
grep -q "def create_app" src/rb/api.py
grep -q "class AnswerWall" src/rb/wall.py
grep -q "def create_mcp_server" src/rb/mcp_server.py
```

## Oráculo

- comando: bash bin/oracle.sh api
- exit esperado ANTES do trabalho: 1 (sem `src/rb/api.py`).
- exit esperado DEPOIS do trabalho: 0.
- exit esperado: 0

## 10. Barra

- `src/rb/verdict.py` — o arquivo que define o formato do resultado. As
  dataclasses e a assinatura de `classify()` são o padrão de estilo a seguir.
- `bin/oracle.sh` — o padrão de gate: toda checagem prova uma propriedade, não
  a existência de um arquivo.

## 11. Proibido nesta tarefa

- Tocar qualquer arquivo fora de "Arquivos permitidos".
- Editar `src/rb/search.py`, `src/rb/verdict.py`, `src/rb/catalog.py`,
  `data/eval/calibration.json`, `data/seed/repos.json`,
  `data/eval/labeled-queries.json` ou `bin/oracle.sh`.
- Instalar dependência nova (nenhuma foi autorizada).
- Usar rede.
- Inventar limiar à mão em qualquer arquivo.
- Deploy, migração, acesso a banco de produção, `rm -rf`.

## 12. Handoff

O executor anexa aqui, no fim do arquivo, um bloco ```json válido contra o
schema de handoff do dono:

```json
{
  "task": "SPEC-02",
  "status": "done",
  "files_created": [],
  "notes": ""
}
```

Nada depois dele.
