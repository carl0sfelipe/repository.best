# SPEC-02R — o host do transporte MCP tem que ser configurável e protegido

> Repo-alvo: `repository.best` (este repositório). Workdir do dispatch: a raiz dele.
> Refinamento da SPEC-02. A API, o Mural e o servidor MCP funcionam, e os
> testes passam — mas a proteção de DNS-rebinding do transporte MCP ficou
> **desativada** por causa do valor fixo `MCP_HOST = "testserver"`.

## 1. Objetivo

Fazer o host aceito pelo transporte MCP ser **configurável**, e a proteção de
DNS-rebinding ficar **ligada** com uma lista de hosts explícita — sem quebrar
os testes, que rodam com o host `testserver`.

## 2. Dados verificados

Fatos sobre o estado ATUAL deste repositório, lidos do disco.

- `src/rb/api.py` — define a constante `MCP_HOST = "testserver"` e a usa em
  uma linha:

  ```python
      mcp_app = mcp.streamable_http_app(host=MCP_HOST)
  ```

  A constante está logo acima de `def create_app()`, com o comentário
  "Host the MCP transport is configured with. The transport validates the
  Host header against it, and the default ("127.0.0.1") rejects the host the
  test client sends."

- `src/rb/mcp_server.py` — define `create_mcp_server()`, `get_wall()`,
  `close_wall(wall)`, `reset_wall()`, `load_catalog()`, `load_thresholds()` e
  `search(...)`.

Runtime confirmado fora do disco (procedência declarada, medido nesta máquina
com o pacote `mcp` 2.3.0 instalado):

- Em `mcp.server.lowlevel.server`, o método `streamable_http_app` **auto-ativa
  a proteção de DNS-rebinding apenas quando `host` é um dos valores
  `"127.0.0.1"`, `"localhost"` ou `"::1"`**:

  ```python
          # Auto-enable DNS rebinding protection for localhost (IPv4 and IPv6)
          if transport_security is None and host in ("127.0.0.1", "localhost", "::1"):
              transport_security = TransportSecuritySettings(
                  enable_dns_rebinding_protection=True,
                  allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
                  allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
              )
  ```

  Com `host="testserver"` a condição é falsa, `transport_security` fica
  `None`, e o `TransportSecuritySettings` padrão entra com
  `enable_dns_rebinding_protection=False`. Ou seja: **hoje o transporte aceita
  qualquer header `Host`**.
- `TransportSecuritySettings` tem os campos `enable_dns_rebinding_protection`,
  `allowed_hosts` e `allowed_origins`.
- A classe `TransportSecuritySettings` é importável de
  `mcp.server.transport_security`.
- O transporte aceita `host` com porta explícita: o padrão de `allowed_hosts`
  usa a forma `"<host>:*"`, e a validação casa o host real quando ele começa
  com `"<base>:"`.
- Com a proteção ligada e `allowed_hosts` contendo o host do request, a
  resposta é **200** — foi assim que o `initialize` e o `tools/list` passaram
  nos testes da SPEC-02.

## 3. Cláusula anti-invenção

Não invente número, prazo, nome de arquivo, caminho, função, endpoint, coluna,
flag, versão nem fonte além dos listados em "Dados verificados" e "Arquivos
permitidos". Se algo que você precisa não está listado, **pare** e devolva a
tarefa com `status: "blocked"`.

**NUNCA use `declare const`, stub vazio, `as any`, `# type: ignore`, mock em
código de produção nem `except: pass` como contorno** — importe de verdade ou
marque `blocked`.

## 4. Arquivos permitidos

Lista **fechada**. Tocar qualquer coisa fora daqui reprova a tarefa inteira.

| Caminho | Ação |
|---|---|
| `src/rb/api.py` | editar — **a constante e a linha que monta o app MCP** |
| `tests/test_api.py` | editar — **adicionar um teste** |

**Rollback:** reverter as duas edições em `src/rb/api.py` e a adição em
`tests/test_api.py`.

## 5. Passo a passo

1. Em `src/rb/api.py`, substituir a constante `MCP_HOST = "testserver"` por
   duas constantes nomeadas e **documentadas**:
   - `MCP_ALLOWED_HOSTS` — a tupla de hosts aceitos, lida de uma variável de
     ambiente `MCP_ALLOWED_HOSTS` (separados por vírgula) quando ela existir,
     e, na ausência dela, com o padrão `("testserver", "localhost", "127.0.0.1")`.
     O comentário tem que explicar que `testserver` é o host que o
     `TestClient` envia e que `localhost` serve ao uso local.
   - `MCP_HOST` — o host que o `streamable_http_app` recebe. Continue sendo
     `"testserver"`, **ou** o primeiro da tupla, o que der mais sentido; o
     importante é que ele não desative a proteção, e a proteção passa a ser
     explícita no passo 2.
2. Em `src/rb/api.py`, passar a proteção explicitamente ao montar o app MCP:

   ```python
       mcp_app = mcp.streamable_http_app(
           host=MCP_HOST,
           transport_security=TransportSecuritySettings(
               enable_dns_rebinding_protection=True,
               allowed_hosts=[f"{h}:*" for h in MCP_ALLOWED_HOSTS] + list(MCP_ALLOWED_HOSTS),
               allowed_origins=[f"http://{h}:*" for h in MCP_ALLOWED_HOSTS],
           ),
       )
   ```

   Ajuste ao seu estilo, mas **a proteção tem que estar ligada** e a lista de
   hosts tem que incluir o host que o `TestClient` envia. Importa
   `TransportSecuritySettings` de `mcp.server.transport_security`.
   Atualize o comentário da constante para dizer que a proteção está **ligada
   explicitamente**, e que o padrão do pacote só a liga sozinho em
   `localhost`/`127.0.0.1`/`::1`.
3. Em `tests/test_api.py`, adicionar um teste que prova a propriedade: com a
   proteção ligada, um `POST /mcp` com um header `Host` **fora** da lista
   permitida **não** recebe 200. E um teste que prova que o `Host` da lista
   permitida continua recebendo 200.
   O `TestClient` aceita header customizado no método `get`/`post`
   (`headers={...}`).
4. Rodar `pytest tests -q` e `bash bin/oracle.sh api` até os dois passarem.

## 6. Critérios de aceite

- [ ] `bash bin/oracle.sh api` sai 0.
- [ ] `pytest tests -q` passa.
- [ ] `MCP_ALLOWED_HOSTS` é lido da variável de ambiente `MCP_ALLOWED_HOSTS`
      quando ela existe, e tem um padrão quando não existe.
- [ ] A proteção de DNS-rebinding fica **ligada** com a lista de hosts
      explícita.
- [ ] Um request com `Host` fora da lista não recebe 200.
- [ ] Os testes da SPEC-02 continuam passando — `initialize` e `tools/list`
      respondem 200.
- [ ] Nenhum arquivo fora da tabela "Arquivos permitidos" foi criado ou
      modificado.
- [ ] Todo código, comentário, identificador e string de teste está em
      **inglês**.

## 7. Verificação

```bash
grep -q "MCP_ALLOWED_HOSTS" src/rb/api.py
grep -q "enable_dns_rebinding_protection=True" src/rb/api.py
grep -q "TransportSecuritySettings" src/rb/api.py
```

## Oráculo

- comando: bash bin/oracle.sh api
- exit esperado ANTES do trabalho: 0 (a SPEC-02 está pronta; este refinamento
  **não pode ser medido pelo oráculo sozinho** — o portão é o teste novo do
  passo 3).
- exit esperado DEPOIS do trabalho: 0.
- exit esperado: 0

## 8. Barra

- `src/rb/api.py` — o arquivo que define as constantes do módulo; o padrão de
  comentário é uma linha explicando **por quê**, não o quê.

## 9. Proibido nesta tarefa

- Tocar qualquer arquivo fora de "Arquivos permitidos".
- Editar `src/rb/mcp_server.py`, `src/rb/wall.py`, `src/rb/search.py`,
  `src/rb/verdict.py`, `src/rb/catalog.py`, `data/eval/calibration.json` ou
  `bin/oracle.sh`.
- Instalar dependência nova (nenhuma foi autorizada).
- Deploy, migração, acesso a banco de produção, `rm -rf`.

## 10. Handoff

O executor anexa aqui, no fim do arquivo, um bloco ```json válido contra o
schema de handoff do dono:

```json
{
  "task": "SPEC-02R",
  "status": "done",
  "files_created": [],
  "notes": ""
}
```

Nada depois dele.
