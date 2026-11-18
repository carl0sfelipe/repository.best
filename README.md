# repository.best

Diretório de alternativas open source a SaaS comercial, com busca por
**intenção** que devolve um veredito de três modos:

| Veredito | Significado |
|---|---|
| `MATCH` | já existe um repositório que cobre a intenção |
| `FUSION` | não existe um, mas dois complementários cobrem |
| `GAP` | não existe no catálogo — e a lacuna vira demanda registrada |

O que diferencia este diretório dos outros (openalternative.co,
opensourcealternatives.to) é o terceiro modo: uma busca que não encontra
nada não termina numa página vazia, ela **registra a demanda** e vira parede
pública.

## O que é real aqui

Nada neste repositório é número inventado:

- **O catálogo** (`data/seed/repos.json`) tem 51 repositórios open source,
  buscados da API do GitHub em 2026-11-18. Cada linha tem estrelas, forks,
  licença SPDX, data do último push, descrição, topics, se está arquivado e o
  SaaS que ele substitui. `bin/fetch-seed-metadata.py` é o script que produz
  o arquivo; ele falha alto quando um repositório não resolve.
- **Os limiares do veredito** (`data/eval/calibration.json`) são **medidos**,
  não chutados. `data/eval/labeled-queries.json` tem 40 queries com o
  veredito correto para este catálogo; `src/rb/calibrate.py` varre uma grade
  de limiares, mede a acurácia e grava o melhor par. A calibração atual
  mede **0.95 de acurácia** (38 de 40), com os limiares 0.42 (MATCH) e 0.13
  (FUSION).
- **O par de uma FUSION é complementar, não duplicado.** O par é pontuado
  pelo tanto que os dois cobrem da pergunta *junto*, vezes o score do mais
  forte dos dois; e o segundo repositório tem de cobrir pelo menos um termo
  que o primeiro não cobre. Duas respostas da mesma metade da pergunta são
  duplicata, não fusão.
- **Um repositório que não casou com nenhum termo não é candidato.** Ele não
  entra na lista ranqueada: uma página de GAP que anuncia "não existe" e
  depois lista dez repositórios com score 0.000 mente sobre a própria lista.
- **O widget do bestmodel** lê o contrato `model-pick-v1` da API pública do
  bestmodel e mostra o nível de confiança **que a fonte declarou**
  (`measured`, `reported`, `extrapolated`, `formula`, `no data yet`).

## O ciclo, e não só a busca

Um diretório que só busca não volta. Por isso o site tem quatro componentes
que fazem a demanda sair do diretório e trazer gente de volta:

| Componente | Onde | O que faz |
|---|---|---|
| **Barra de compartilhamento** | toda busca | copiar link, X, LinkedIn, WhatsApp, e-mail — o texto já carrega o veredito |
| **Convite da lacuna** | página de GAP | a demanda registrada é pública; o convite é compartilhar com quem pode construir |
| **Widget embarcável** | `/embed` + `/embed/mural` | o mural em HTML autocontido, com o próprio estilo, para outro site embutir |
| **RSS do mural** | `/unanswered.xml` | a assinatura que traz a pessoa de volta, sem newsletter e sem conta |

As páginas também trazem `og:title`, `og:description`, `og:url` e `og:image`
(a imagem está em `/og.png`), para que um link compartilhado apareça como
cartão em vez de link pelado.

## O que este repositório NÃO é

- Não é uma API de inferência. Não há GPU nesta máquina, e a regra do dono é
  não usar a placa de vídeo dele. O modelo que roda aqui é o `llms.surf`.
- Não é um marketplace de bounties, nem tem pagamento, nem cripto.
- Não é um serviço hospedado multi-tenant.

## Rodar

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python fastapi uvicorn httpx mcp pytest
.venv/bin/python -m uvicorn rb.api:create_app --factory --port 8080
```

Rotas: `/` (home), `/search?q=`, `/repos/{owner}/{name}`, `/unanswered`,
`/embed`, `/embed/mural`, `/unanswered.xml`, `/og.png`, `/llms.txt`,
`/api/health`, `/api/search?q=`, `/api/repos/{owner}/{name}`,
`/api/unanswered`, e o servidor MCP em `/mcp`.

## Verificar

```bash
bash bin/oracle.sh core   # catálogo + motor + calibração + testes
bash bin/oracle.sh api    # core + a API HTTP
bash bin/oracle.sh all    # api + o site
```

O oráculo é o portão. Ele exige que a calibração exista e tenha as chaves
esperadas, que a acurácia medida seja >= 0.60 sobre as 40 queries rotuladas,
que os testes passem, e — no estágio `api` — que quatro chamadas HTTP
respondam com 200 e o formato certo.

Recalibrar depois de mexer no score:

```bash
.venv/bin/python -m rb.calibrate
```

## Estrutura

| Caminho | O que é |
|---|---|
| `src/rb/catalog.py` | carrega o catálogo de `data/seed/repos.json` |
| `src/rb/search.py` | tokeniza, pontua e ordena os candidatos |
| `src/rb/verdict.py` | `MATCH` / `FUSION` / `GAP` |
| `src/rb/calibrate.py` | mede os limiares sobre as queries rotuladas |
| `src/rb/wall.py` | o Mural de Buscas sem Resposta, em SQLite |
| `src/rb/api.py` | a API HTTP |
| `src/rb/mcp_server.py` | o servidor MCP para agentes |
| `src/rb/site.py`, `src/rb/templates.py` | as páginas, com o design system e a camada de compartilhamento |
| `src/rb/bestmodel.py` | cliente do contrato `model-pick-v1` |
| `static/og-card.png` | a imagem da prévia social |
| `data/seed/` | o catálogo real e a lista semente |
| `data/eval/` | as queries rotuladas e a calibração medida |
| `docs/specs/` | as specs que o llms.surf executou |
| `docs/findings/` | achados medidos, com o comando que os produziu |

## Como isto foi construído

Cada tarefa foi uma spec escrita aqui, despachada para o `clms.surf`
(`bin/dispatch.sh claude-sonnet-5`), e fechada por oráculo mecânico. As specs
estão em `docs/specs/`. Nenhum arquivo de produção foi escrito à mão depois do
dispatch, exceto a auditoria do resultado — que encontrou defeito real em duas
das três tarefas (o watchdog matando o primeiro dispatch em 1800s; o desempate
alfabético entregando o resultado errado numa query ambígua).

Depois da noite, a auditoria do resultado entregue encontrou **dois defeitos no
produto**, e o dono mandou corrigir à mão em vez de despachar outra spec:

1. a página de GAP listava dez repositórios com score 0.000 embaixo do
   anúncio "não existe" (a API devolvia a mesma lista);
2. o par da FUSION era escolhido pela maior média de score, o que favorece
   duplicatas: "gravar um demo do meu app e ver quem assistiu" respondia com
   dois repositórios de analytics e descartava a metade de vídeo.

Os dois foram corrigidos em `src/rb/verdict.py` e `src/rb/templates.py`, com
os limiares remedidos (`python3 -m rb.calibrate`) e o oráculo estendido para
que os defeitos não voltem sem ele perceber. O relatório da noite está em
`docs/PLANO-DA-NOITE.md`.

O achado sobre o gate `check-spec-facts.py` estar se auto-satisfazendo está em
`docs/findings/check-spec-facts-auto-satisfacao.md`.
