# O plano da noite — o que do PRD vira código real, e o que não

> 2026-11-18, madrugada. O dono deixou o PRD do ecossistema
> repository.best × bestmodel.run × llms.surf e mandou: despachar pro Sonnet e
> implementar, pronto quando ele acordar.

## A regra que cortou o escopo

O PRD é um plano de **6 semanas para um desenvolvedor solo** (a própria Seção
3.4 do documento). Numa noite, com um executor, cabem **três tarefas fechadas
com oráculo**, não o PRD inteiro.

Então o critério de escolha foi: *qual é o pedaço do PRD que, sozinho, já é
um produto, e pode ser provado por um comando mecânico?*

A resposta é o **núcleo do ciclo**: a busca por intenção com veredito de três
modos, o catálogo real, o Mural de Buscas sem Resposta, a API, o servidor MCP
para agentes, e o widget que liga cada repositório ao modelo que roda na
máquina de quem pergunta.

## O que está pronto (medido, não prometido)

| Entrega | Status | Como se prova |
|---|---|---|
| Catálogo real de 51 repositórios, buscado da API do GitHub | pronto | `bash bin/oracle.sh core` |
| Busca por intenção com veredito `MATCH`/`FUSION`/`GAP` | pronto | 27 testes verdes |
| Limiares **medidos** em 40 queries rotuladas | pronto | acurácia **0.925** em `data/eval/calibration.json` |
| Mural de Buscas sem Resposta, com deduplicação | **pronto** | `bash bin/oracle.sh api` |
| API HTTP (4 rotas) | **pronto** | `bash bin/oracle.sh api` |
| Servidor MCP para agentes | **pronto** | `initialize` + `tools/list` + `tools/call` respondem 200 |
| Site (home, busca, repositório, mural) + `llms.txt` | **pronto** | `bash bin/oracle.sh all` |
| Widget do bestmodel (`model-pick-v1`, nível de confiança da fonte) | **pronto** | 2 modelos reais com `confidence: reported`, 9 execuções |

**Estado final verificado:** `bash bin/oracle.sh all` → exit 0. **63 testes
verdes.** Servidor real no ar em `127.0.0.1:8099` respondendo 200 nas sete
rotas. Auditoria de procedência: os números de 12 páginas de repositório
bateram **todos** com o catálogo real.

O custo foi lido do `cost-state` das sessões do Claude Code (o ledger
registrou `cost_usd: 0.0` nestas três execuções — ver o achado 3 em
`docs/findings/llms-surf-ledger-finalize.md`).

| Dispatch | Custo real | Duração |
|---|---|---|
| SPEC-01 (motor) | — | morto pelo watchdog em 1800s |
| SPEC-01R (refinamento) | US$ 2,13 | 928s |
| SPEC-02 (API + MCP) | US$ 5,67 | 1253s |
| SPEC-03 (site) | US$ 2,85 | 1031s |
| **total** | **US$ 10,65** | |

## O que NÃO está, e por quê — cada corte com a razão

| Do PRD | Status | Razão do corte |
|---|---|---|
| Fábrica de código nas 6× RTX 3090 do Paraguai | **fora** | Não existe cluster no Paraguai acessível desta máquina, e há 1× 3090 aqui. A regra do dono é não usar a placa de vídeo dele. A fábrica real deste ecossistema é o **llms.surf**, que já roda — e é por ele que os dispatches desta noite aconteceram. |
| `pgvector` + Supabase + embeddings semânticos | **fora** | Embeddings exigem GPU (proibida) ou uma API de embedding que não está configurada. A busca ficou **lexical**, com stemming e ponderação por campo. É melhor que nada e é honesta; não é semântica. |
| Stripe/Polar, bounties, mural de $$ | **fora** | Depende de conta de pagamento e de decisão do dono sobre dinheiro. Nada disso bloqueia o núcleo. |
| Camada on-chain na Solana | **fora** | O próprio PRD a adia para o Mês 4, e o argumento dele (Prime Intellect apagando os tokens) continua valendo. |
| Modo Arena (votação entre modelos) | **fora** | Cortado pelo próprio PRD na Seção 3.4. |
| PaaS de deploy multi-tenant | **fora** | Cortado pelo próprio PRD; risco de abuso Immediate. |
| GitHub OAuth para votar no Mural | **fora** | Precisa de credencial de app do dono. O Mural grava e deduplica sem voto por enquanto. |
| Crescimento de estrelas em 30 dias | **fora** | Precisa de histórico. O catálogo tem o instante da coleta (`fetched_at`); o histórico de estrelas começa a existir na segunda coleta. |

## Os três desvios do terreno que o PRD não previa

1. **O endpoint do widget não é o do PRD.** O PRD propõe
   `/api/v1/recommend-for-intent`. Esse endpoint não existe. O que existe, e
   está em produção, é o contrato `model-pick-v1`:
   `GET https://api.bestmodel.run/v1/pick?intent=&vram_gib=&gpu=&limit=`.
   O widget usa o contrato **real**.
2. **A calibração substitui os limiares do PRD.** O PRD dá três números
   (0.78 / 0.55 / 0.88) sem fonte. Aqui os limiares foram medidos sobre 40
   queries rotuladas, e a acurácia medida ficou registrada. Se o cálculo
   mudar, `python3 -m rb.calibrate` regenera.
3. **O watchdog matou o primeiro dispatch em 1800s.** O motor ficou pela
   metade: faltava um arquivo de teste e sobrou um `import` quebrado. O
   oráculo pegou os dois, e o refinamento corrigiu. Os dispatches seguintes
   foram com teto de 3000s.

## O achado sobre o gate do llms.surf

`bin/check-spec-facts.py` **se auto-satisfaz** quando a spec mora dentro do
workdir: o literal que a spec afirma existir é encontrado dentro da própria
spec. Provado e documentado em
`docs/findings/check-spec-facts-auto-satisfacao.md`. Não bloqueou nada
porque o oráculo é a prova real — mas o gate de sanidade tem um furo que
vale fechar no `llms.surf`.

## Como o trabalho foi feito

Três specs escritas aqui, cada uma despachada pelo mecanismo do próprio dono:

```bash
bin/dispatch.sh claude-sonnet-5 <spec> <task>
```

com o preflight de três gates (`check-spec`, `check-spec-facts`,
`check-oracle`) e a execução fechada por oráculo mecânico. O **orquestrador**
escreveu as specs e os dados; o **Sonnet** escreveu o código. Nenhuma linha de
código de produção foi escrita à mão.

E o oráculo não é decoração: ele reprovou as duas primeiras versões
(orçamento morto em 1800s; desempate alfabético entregando `caprover` em vez
de `coolify` numa query ambígua). Sem ele, o dono teria acordado com um
"feito" que não rodava.

## O patch da manhã: dois defeitos que a auditoria do entregue achou

O dono acordou, olhou o site, e a auditoria do resultado entregue achou dois
defeitos reais — não de estilo, de comportamento:

1. **A página de GAP listava ruído.** O veredito dizia "Não existe: o
   catálogo não cobre essa busca" e, logo abaixo, "Candidatos ranqueados"
   listava dez repositórios com `score=0.000` e `matched_terms=[]`. A API
   devolvia a mesma lista. A causa: `classify` devolvia `candidates` com a
   lista inteira, e o catálogo tem 51 repositórios — 10 cabem na página, 10
   zeros cabem na página.
2. **O par da FUSION era escolhido pela maior média de score.** Isso
   favorece duplicatas: "record a demo of my app and track who watched the
   analytics" respondia com `plausible/analytics` + `PostHog/posthog` (os dois
   de analytics, os dois casando com "track, analytics") e descartava
   `CapSoftware/Cap`, que é a metade de vídeo da pergunta. O par certo estava
   em 5º lugar.

O dono mandou **corrigir à mão agora** (em vez de despachar outra spec). O
que mudou:

| | antes | depois |
|---|---|---|
| `candidates` | todos os repositórios, incluindo os de score 0.000 | só os que casaram com algum termo |
| par da FUSION | maior média dos dois scores | cobertura da pergunta pelos **dois juntos**, vezes o score do mais forte, e só se o segundo cobrir um termo que o primeiro não cobre |
| limiares | 0.42 / 0.27 | **0.42 / 0.13** (medidos de novo) |
| acurácia | 0.925 (37 de 40) | **0.95 (38 de 40)** |

As duas mudanças mexem na escala do score do par, então os limiares foram
**remedidos** (`python3 -m rb.calibrate`), não ajustados à mão. E o oráculo
ganhou três provas novas, para os defeitos não voltarem sem ele perceber:
busca sem match nenhum → lista vazia; o par da FUSION é complementar; a
página de GAP diz que não há candidato.

As duas queries que ainda erram são as mesmas de antes do patch, e nenhuma das
duas é culpa do motor: "vector design tool in the browser" (nenhum repositório
cobre vetor **e** navegador) e "team wiki that also has a project board" (o
`AppFlowy` sozinho já cobre wiki e projeto — é MATCH, e o rótulo diz FUSION).

**O que este patch quebra na regra do repo:** a regra era "nenhuma linha de
código de produção escrita à mão". O dono sobrescreveu essa regra para estes
dois defeitos, e só para eles. Todo o resto do código continua sendo o que o
Sonnet escreveu, fechado por oráculo.

## O toque de beleza e o ciclo, de novo à mão

O dono abriu o site e disse que estava feio. A causa era objetiva: **a camada
visual eram 68 linhas de CSS escritas pelo Sonnet dentro de uma string
Python**, sem design system, sem hierarquia, sem cartões. O motor estava
certo; o acabamento era de wireframe.

O que mudou, à mão, em `src/rb/templates.py` e `src/rb/site.py`:

- **Um design system de verdade**: tokens de cor, raio, sombra e espaçamento;
  tema claro e escuro (pelo sistema do visitante e por `data-theme`); escala
  tipográfica com `clamp()`; largura de leitura; foco visível; skip link;
  `prefers-reduced-motion` implícito (só transição curta).
- **Hierarquia nova**: hero com busca grande e exemplos clicáveis, categorias
  em grade, veredito como selo colorido com ícone (SVG embutido, zero
  requisição), candidatos como cartões com barra de score, chips dos termos
  casados e badges de categoria/licença, mural em cartões, widget do bestmodel
  em duas colunas.
- **UX**: a tecla `/` foca a busca, o botão de copiar mostra um toast, o
  formulário de busca aparece em toda página, e a página de GAP explica que a
  lista vazia é de propósito.
- **O ciclo, em quatro componentes** (o flywheel e o compartilhamento):
  1. **barra de compartilhamento** em toda busca — copiar link, X, LinkedIn,
     WhatsApp, e-mail, com o veredito já no texto;
  2. **convite da lacuna** na página de GAP — a demanda é pública, o convite
     é compartilhar com quem pode construir;
  3. **widget embarcável** (`/embed` e `/embed/mural`) — o mural em HTML
     autocontido, com o próprio estilo, e o código para copiar;
  4. **RSS do mural** (`/unanswered.xml`) — a assinatura que traz a pessoa
     de volta, sem newsletter e sem conta.
- **Prévia social**: `og:title`, `og:description`, `og:url` e `og:image` em
  todas as páginas, com a imagem em `/og.png` (gerada com o Chromium, no
  `static/`).

A segunda rodada de olhada no visual pegou três defeitos que a primeira
rodada não tinha visto, porque a página do repositório era a única sem
título próprio:

1. **A página do repositório não tinha título.** Começava na descrição, sem
   nunca dizer o nome do repositório. Agora tem `owner/nome` como `h1`.
2. **A tabela do modelo do bestmodel era cortada.** Seis colunas dentro de
   uma coluna estreita: "Confiança" e "Evidência" ficavam fora. A ficha
   agora ocupa uma coluna estreita (`grid-repo`) e a tabela recebe o resto
   da largura.
3. **Números e datas saíam crus.** `66200 estrelas` e
   `2026-11-17T21:33:06Z`. Agora saem `66.200 estrelas` e `17/11/2026`, com o
   valor original no `title` do elemento, para o número exato continuar a
   um clique.

E a página do widget ganhou a **prévia real**: um iframe do próprio
`/embed/mural` rodando na página, em vez de só o código — quem embute
vê antes de copiar.

O RSS também estava emitting o `pubDate` em ISO, que leitor de RSS não
entende. Agora sai em RFC 822 (`Wed, 18 Nov 2026 16:37:32 GMT`), com o
`lastBuildDate` do canal. O instante não mudou: só o formato.

Nenhuma dependência nova: sem framework, sem CDN, sem script de terceiro. O
que roda na página é o que o repo já tinha — Python e navegador.

**O que continua fora:** login, comentários, voto no mural, newsletter com
e-mail e analytics. Cada um deles precisa de credencial ou de um backend que
o diretório não tem; inventar um botão que não faz nada seria exatamente o
tipo de número falso que este repo não permite.
