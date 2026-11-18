# SPEC-01R — refinamento do motor: desempate por popularidade, import faltando, teste de calibração

> Repo-alvo: `repository.best` (este repositório). Workdir do dispatch: a raiz dele.
> Refinamento da SPEC-01, que foi **matada pelo watchdog** ao atingir o teto de
> 1800s: o motor, a calibração e dois dos três arquivos de teste existem; falta
> `tests/test_calibration.py`, falta um `import` em `tests/test_verdict.py`, e o
> desempate entre candidatos de score igual é alfabético, o que entrega o
> resultado errado para uma consulta ambígua.

## 1. Objetivo

Três correções pequenas, todas com defeito observável já medido:

1. **Desempate por popularidade.** Duas consultas empatam com score idêntico e o
   desempate alfabético entrega o repositório errado. O desempate tem que
   considerar estrelas.
2. **`import pytest` faltando** em `tests/test_verdict.py`, que faz o teste
   levantar `NameError`.
3. **`tests/test_calibration.py` não existe** — o arquivo foi listado na
   SPEC-01, mas o dispatch foi morto antes de escrevê-lo.

## 2. Dados verificados

Fatos sobre o estado ATUAL deste repositório, lidos do disco.

- `src/rb/search.py` — na função `search_intents`, a ordenação dos candidatos
  é feita por esta linha:

  ```python
      scored.sort(key=lambda c: (-c.score, c.full_name))
  ```

  A linha 228 do arquivo. O primeiro termo da chave é o score (decrescente);
  o segundo é o nome completo (crescente, alfabético).

- `src/rb/verdict.py` — a função `classify` ordena os candidatos recebidos por
  score, de forma **estável**: `ordered = sorted(candidates, key=lambda c:
  c.score, reverse=True)`. Candidatos com o mesmo score mantêm a ordem em que
  chegaram. Ou seja: **a ordem de empate é decidida em `search.py`**, não em
  `verdict.py`.
- `src/rb/calibrate.py` — o script de calibração. Ele mede a acurácia de
  `classify()` sobre as queries rotuladas e grava `data/eval/calibration.json`.
  O `main()` roda como `python3 -m rb.calibrate` da raiz do repositório.
- `data/eval/calibration.json` — a calibração atual. Tem `accuracy` 0.925,
  `match_threshold` 0.42, `fusion_threshold` 0.27, `measured_at`
  2026-11-18T05:32:56+00:00 e `queries_total` 40.
- `data/eval/labeled-queries.json` — as 40 queries rotuladas.
- `data/seed/repos.json` — o catálogo real, 51 repositórios.
- `tests/test_verdict.py` — o arquivo de teste do veredito. Os imports no topo
  do arquivo são `import dataclasses` e `from rb.verdict import Candidate,
  SearchResult, classify`. **Não há `import pytest`**, e a linha 117 do arquivo
  usa `pytest.raises`.
- `tests/test_search.py` — o arquivo de teste da busca. Ele importa `pytest`
  (linha 6) e afirma, na linha 83, que a consulta
  `"heroku alternative to deploy docker apps"` devolve
  `coollabsio/coolify` como `primary`.
- `bin/oracle.sh` — o gate. No estágio `core` ele exige, além do resto:
  `tests/test_calibration.py` existe, e — num bloco Python que chama
  `search_intents` com a consulta `"heroku alternative to deploy docker apps"`
  e os limiares 0.42 e 0.27 — que **nenhum candidato com o mesmo score do
  anterior tenha menos estrelas que o anterior**.

Runtime confirmado fora do disco (procedência declarada, medido nesta máquina):

- As duas consultas que empatam com score 1.000 são `caprover/caprover`
  (15209 estrelas) e `coollabsio/coolify` (66200 estrelas). Medido com
  `search_intents` sobre o catálogo real.
- As estrelas de cada repositório estão no campo `stars` de
  `data/seed/repos.json`, e o `Candidate` expõe esse campo com o nome `stars`.

## 3. Cláusula anti-invenção

Não invente número, prazo, nome de arquivo, caminho, função, endpoint, coluna,
flag, versão nem fonte além dos listados em "Dados verificados" e "Arquivos
permitidos". Se algo que você precisa não está listado, **pare** e devolva a
tarefa com `status: "blocked"`.

**NUNCA use `declare const`, stub vazio, `as any`, `# type: ignore`, mock em
código de produção nem `except: pass` como contorno** — importe de verdade ou
marque `blocked`. Símbolo que compila e não existe em runtime quebra produção
depois que o oráculo passa.

## 4. Arquivos permitidos

Lista **fechada**. Tocar qualquer coisa fora daqui reprova a tarefa inteira.

| Caminho | Ação |
|---|---|
| `src/rb/search.py` | editar — **a chave de ordenação, uma linha** |
| `tests/test_verdict.py` | editar — **o bloco de imports, uma linha** |
| `tests/test_calibration.py` | criar |
| `data/eval/calibration.json` | regenerar — pelo `main()` de `src/rb/calibrate.py` |

**Rollback:** reverter a linha em `src/rb/search.py`, a linha em
`tests/test_verdict.py`, e apagar `tests/test_calibration.py`. O arquivo
`data/eval/calibration.json` volta ao conteúdo anterior com `git checkout`.

## 5. Passo a passo

1. Em `src/rb/search.py`, mudar a chave de ordenação de
   `(-c.score, c.full_name)` para `(-c.score, -c.stars, c.full_name)`, e
   atualizar o docstring da função `search_intents` para dizer que o desempate
   entre score igual é por **popularidade (estrelas decrescentes)** e, em
   empate de estrelas, alfabético. Documente o porquê em uma linha: a query
   `"heroku alternative to deploy docker apps"` casa com duas PaaS com score
   1.000, e o alfabeto entregaria a menos usada na frente.
2. Em `tests/test_verdict.py`, acrescentar `import pytest` ao bloco de imports
   do topo do arquivo.
3. Criar `tests/test_calibration.py`, cobrindo:
   - `data/eval/calibration.json` existe e é JSON válido;
   - ele tem as chaves `match_threshold`, `fusion_threshold`, `accuracy`,
     `measured_at`, `queries_total` e `per_verdict`;
   - `0.0 < match_threshold < 1.0` e `0.0 < fusion_threshold < 1.0`;
   - `accuracy >= 0.60` e `queries_total >= 20`;
   - `per_verdict` tem uma entrada para cada um dos três vereditos.
   Todo código, comentário e nome de teste do arquivo em **inglês**.
4. Rodar `python3 -m rb.calibrate` da raiz do repositório, para **regenerar**
   `data/eval/calibration.json` com os limiares medidos depois da correção do
   desempate. O arquivo tem que conter os números que o script mediu, não
   números digitados à mão. Confirme que `accuracy` continua >= 0.60.
5. Rodar `pytest tests -q` até passar tudo, e `bash bin/oracle.sh core` até
   sair 0.

## 6. Critérios de aceite

- [ ] `bash bin/oracle.sh core` sai 0.
- [ ] `pytest tests -q` passa, sem nenhum teste em `xfail` ou `skip`.
- [ ] `search_intents` para `"heroku alternative to deploy docker apps"` devolve
      `coollabsio/coolify` como `primary` (o mais popular entre os empatados).
- [ ] `data/eval/calibration.json` foi regenerado pelo script, e a acurácia
      medida continua >= 0.60 sobre as 40 queries rotuladas.
- [ ] `tests/test_calibration.py` existe e cobre as seis afirmações do passo 3.
- [ ] Nenhum arquivo fora da tabela "Arquivos permitidos" foi criado ou
      modificado.
- [ ] Todo código, comentário, identificador e string de teste está em
      **inglês**.

## 7. Verificação

```bash
test -f tests/test_calibration.py && grep -q "import pytest" tests/test_verdict.py
grep -q "c.stars" src/rb/search.py
test -f data/eval/calibration.json && python3 -c "import json;d=json.load(open('data/eval/calibration.json'));assert d['accuracy']>=0.60"
```

## Oráculo

- comando: bash bin/oracle.sh core
- exit esperado ANTES do trabalho: 1 (sem `tests/test_calibration.py`, com o
  `NameError` no `tests/test_verdict.py`, e com o desempate alfabético).
- exit esperado DEPOIS do trabalho: 0.
- exit esperado: 0

## 8. Barra

- `src/rb/search.py` — a docstring de `search_intents` é o padrão de
  documentação a seguir: cada regra do score é explicada no lugar onde ela é
  aplicada.

## 9. Proibido nesta tarefa

- Tocar qualquer arquivo fora de "Arquivos permitidos".
- Editar `src/rb/verdict.py`, `src/rb/catalog.py`, `src/rb/calibrate.py`,
  `data/eval/labeled-queries.json`, `data/seed/repos.json` ou `bin/oracle.sh`.
- Instalar dependência nova (nenhuma foi autorizada).
- Usar rede.
- Inventar limiar à mão em qualquer arquivo.
- Deploy, migração, acesso a banco de produção, `rm -rf`.

## 10. Handoff

O executor anexa aqui, no fim do arquivo, um bloco ```json válido contra o
schema de handoff do dono:

```json
{
  "task": "SPEC-01R",
  "status": "done",
  "files_created": [],
  "calibration": {},
  "notes": ""
}
```

Nada depois dele.
