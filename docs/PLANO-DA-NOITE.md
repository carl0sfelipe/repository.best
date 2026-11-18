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

## A rodada do dono: o widget só onde ele faz sentido, e o painel de maturidade

O dono abriu a página do repositório e disse o que ela devia ser:

> "o widget do bestmodel deve aparecer soh quando fizer sentido... no caso do
> opencode faz sentido rodar ia local no harness do opencode e mostrar a
> performance, mas a pagina do repositorio deve focar em metricas de
> desenvolvimento como graficos progresso de estrelas forks commits prs
> mantenedores etc etc coisas que a pessoa vai avaliar se o projeto ja tem a
> maturidade necessaria para ela usar essa ferramenta"

Ou seja: a página do repositório é a página de **quem decide se adota a
ferramenta**. E o widget do modelo é uma **exceção condicional**, não o
protagonista.

### O widget virou condicional

`data/model-widget.json` é a lista curada dos repositórios onde a pergunta
"qual modelo roda na minha máquina" tem resposta. São os harnesses de código
(opencode, aider, cline, continue, OpenHands, dyad) e mais três que aceitam
modelo local (AppFlowy, n8n). Cada entrada diz **por que**, em português, na
própria página — o leitor não precisa adivinhar por que o widget está lá.

Dentro do widget, a intenção é escolhida pelo leitor (texto, visão, imagem) e
só as intenções que fazem sentido naquele repositório são oferecidas. Fora da
lista, a página do repositório **não tem widget nenhum**.

### O painel de maturidade

O painel mostra os números de desenvolvimento que a decisão de adotar pesa:
estrelas, forks, observadores, commits totais, PRs abertos e fechados,
issues, releases, contribuidores, commits por semana (52 semanas), PRs
mesclados por mês (12 meses), tempo mediano até o merge, concentração do
trabalho, commits por ano e a curva de estrelas.

Duas regras, que valem para tudo:

1. **Nenhuma nota composta.** Não existe "maturidade 8,2/10". Cada indicador
   é um número com o período que ele compara (as quatro últimas semanas
   contra as quatro anteriores; o mês passado contra o mês antes) e a
   **fonte do campo** escrita embaixo dele.
2. **O mês em andamento não entra em comparação.** Um mês que não acabou
   sempre parece uma queda; ele aparece no gráfico em amarelo, marcado como
   parcial. (Isto não era teoria: o painel do coolify mostrava "PRs
   mesclados ▼" só porque novembro ainda não acabou.)

E o que não aparece: **um repositório ainda não coletado aparece sem painel**,
nunca com um painel de zeros.

### Como os dados saíram (e um bloqueio real)

O leitor é o `src/rb/github.py`, com token do dono (lido em tempo de
execução, nunca gravado em arquivo):

- contagem pelo cabeçalho `Link` — `rel="last"` no número da página é o
  total, **um request por número**;
- `stats/commit_activity` para as 52 semanas;
- a API de busca (`is:merged`) para os PRs mesclados de cada mês, com o
  tempo mediano até o merge calculado das datas de criação e fechamento;
- `contributors` para a concentração do trabalho;
- `releases` paginado até passar da janela de 12 meses (o grafana tem 666
  releases em 12 meses; a primeira versão parava em 100 e mentia).

**O bloqueio:** o GitHub não expõe a data de cada estrela. `GET
/stargazers` devolve 401 sem token e 404 com o token (testado em 5
repositórios, com variantes de `Accept` e `Api-Version`), e no GraphQL o
`stargazerCount` funciona mas `stargazers(first/last:N).edges` vem sempre
vazio. **A curva de estrelas não é do GitHub: é do próprio diretório.** A
coleta grava um ponto por rodada, semeado com a contagem do catálogo, e a
página diz isso embaixo do gráfico. É a única curva que cresce de verdade a
partir de agora.

### O oráculo cresceu

`bin/oracle.sh` ganhou dois portões novos, para que nada disso voltar sem
que ele perceba:

1. a lista curada é válida (todo repositório está no catálogo, tem motivo,
   só intenções conhecidas), o widget aparece no opencode e **não** aparece
   no coolify, e um repositório sem coleta não mostra painel;
2. com um `RB_MATURITY_DB` de teste, a página mostra "Maturidade do
   projeto", "Commits por semana", "Pull requests mesclados por mês",
   "Curva de estrelas", "Concentração do trabalho" e o número medido.

### O que ficou para trás

- A curva de estrelas começa com um ponto (o do catálogo). Ela vira curva de
  verdade a partir da segunda coleta; até lá, é reta.
- O painel só mostra repositórios já coletados. A coleta do catálogo inteiro
  (51 repositórios, ~30 s cada pelo ritmo da API de busca) é de ~30 min.
- `contributors` foi limitado a 100 por repositório: para medir a
  concentração do trabalho, os 100 maiores contribuidores já bastam, mas o
  total exibido é o que a API devolve no limite, não o total absoluto.

### Um gráfico a mais: o tempo até o merge, mês a mês

O painel já mostrava a **mediana** do tempo entre abrir e mesclar um PR. Um
número solto, porém, não diz a história: o que interessa é a **linha** ao
longo do ano. Volume de PR diz quanto código andou; a curva do tempo de
merge diz **quanto o projeto responde a quem contribui** — e isso muda de
sentido entre um mês e outro.

O gráfico (`_svg_merge_time`) sai dos mesmos dados que a mediana, sem pedir
nada novo à API. O mês em andamento fica **de fora** dele (e não só marcado
em amarelo): um mês pela metade contém só os PRs já mesclados, que são os
rápidos, e desenhá-los junto dos meses fechados faria a linha cair à toa.

### O defeito que a coleta mostrou: a mediana era de uma amostra, e não dizia

A coleta do catálogo inteiro terminou e o número falou: **280 dos 612
meses** do catálogo têm mais de 100 pull requests mesclados. A API de
busca devolve no máximo 100 pull requests por consulta (`per_page=100`),
então a mediana do tempo até o merge desses meses foi calculada sobre os
100 PRs **criados mais recentemente** dentro do mês — não sobre todos.

O contador de PRs mesclados continua exato (`total_count` não depende da
página). Só a mediana é de amostra. E ela é a mediana dos PRs que a busca
devolveu: a amostra pende para o lado dos PRs criados por último, que em
geral são os mais rápidos de fechar. Passar isso como "a mediana do mês"
é medir uma coisa e publicar outra.

A correção não muda a coleta (pager todas as páginas de um mês com 7.554
PRs mesclados custaria mais de 70 requisições só naquele mês): muda o que
a página **diz**.

- o painel marca o mês como amostrado (`"sampled"`, `count > SEARCH_PAGE`);
- o ponto do gráfico sai **vazado**, com a legenda "medida numa amostra de
  100 PRs";
- o texto embaixo do gráfico diz quantos meses foram assim e por quê;
- o indicador "Tempo até o merge" acrescenta a mesma ressalva.

É a regra do painel aplicada a si mesmo: **nenhum número sem a sua
fonte**. A fonte aqui é uma amostra de cem, e a página conta isso.

Comando que mediu: a leitura do `data/maturity.sqlite3` contando os meses
com mais de 100 PRs mesclados por repositório.

### A rodada do dono: o widget no fim, e gráficos que se explicam

O dono olhou a página do opencode e mandou duas coisas: o widget **vai para
o fim** ("isso tinha que estar no fim nao antes"), e o painel precisa de
**"vários gráficos auto explicativos de diferentes métricas que tragam
insights"**.

O widget mudou de lugar (de uma coluna ao lado da ficha para o fim da
página) e de forma: a tabela virou cartões, com o número no formato
brasileiro, o nome da métrica da fonte no `title` e o plural certo ("1
avaliação", "9 execuções"). O que a fonte mede continua medido: o widget
não inventa número, ele só deixa de ser um despejo de tabela.

Os gráficos deixaram de ser uma pilha. A página agora oferece um **seletor**
de métrica — feito com botões e um script pequeno, sem biblioteca — e
cada gráfico carrega **a frase que diz o que ele mostra**:

- **Ritmo do código** — commits por semana. "Nas últimas 4 semanas foram
  1.708 commits; nas 4 anteriores, 1.708 — o ritmo é o mesmo."
- **PRs mesclados** — quantos PRs entraram por mês.
- **Tempo até o merge** — a mediana mensal, com o aviso da amostra.
- **Concentração** — a fatia do maior contribuidor. "O trabalho está
  distribuído" ou "um projeto assim depende de uma pessoa".
- **Fila de pull requests** — os PRs abertos hoje contra os mesclados por
  mês: a mesma unidade, o tempo. "A fila de hoje equivale a 42,5 dias de
  trabalho no ritmo atual."
- **Curva de estrelas** — os pontos colhidos pelo próprio diretório.

O seletor também responde à URL (`#fila`), o que deixa o gráfico citável.
Sem JavaScript, todos os gráficos ficam na página, empilhados.

Um gráfico que foi **descartado**: "popularidade × produção" (estrelas por
mês contra commits por mês). As unidades não se comparam e, com 12.250
estrelas por mês contra 1.326 commits, a escala deixava a segunda barra
invisível. A comparação honesta é a da fila: mesma unidade, tempo contra
tempo.

### A rodada das fontes: o star-history.com, a governança e a comparação de dois

O dono mandou três coisas: **usar o star-history.com como fonte de dado**,
**pesquisar outras fontes** para visualizações de maturidade melhores, e
**comparar dois repositórios**. E deixou a parte de IA local marcada em
vermelho, para ser reformulada depois da aprovação do resto — ela não foi
tocada.

**O star-history.com não tem API de dado.** A pesquisa direto no serviço
mostrou que o site só publica SVG, e o SVG não embute os pontos: são
coordenadas de pixel de uma curva suavizada, sem data e sem contagem. Os
endpoints `/chart`, `/svg`, `/data`, `/history` devolvem o mesmo desenho.
O que o próprio site do star-history usa para desenhar a curva é a API
documentada do GitHub, `/repos/{owner}/{repo}/stargazers/history`, que
agrupa as estrelas por semana e traz o dia a dia dentro da semana.

Então a fonte real é essa, e ela foi implementada: `GitHub.star_history()`
lê as páginas (30 semanas por página, do mais novo para o mais velho) e
devolve a série em ordem. O cache ganhou a tabela `star_week`, e a
coleta tem um modo só de estrelas (`--stars-only`), que percorre o
catálogo inteiro sem refazer os 30 minutos da busca.

**A checagem que dá confiança:** a soma das estrelas semanais bate com o
contador de estrelas do repositório — 51 de 51 dentro de 1%. No
grafana/grafana, 676 semanas e 78.007 estrelas.

**A curva deixou de ser do diretório.** Antes ela era o punhado de pontos
que o próprio diretório media a cada coleta. Agora são dois gráficos: as
estrelas de cada semana (a barra) e o acumulado desde a primeira estrela
(a linha). O texto embaixo diz de onde veio, e avisa que a semana começa
no domingo e pode estar deslocada em um dia.

**Caveira que valeu a pena achar:** desde **julho de 2026** a listagem
`/stargazers` — que dá a data exata de cada estrela — está **fechada para
terceiros**. O histórico por semana continua aberto. A rota antiga não
serviria, nem se o site do star-history fosse consumido.

**Outras fontes, o que foi usado e o que foi deixado de fora.** Duas
entraram:

- **OpenSSF Scorecard** (`api.securityscorecards.dev`, sem token, CORS
  liberado): a varredura semanal do repositório, com **14 verificações de
  0 a 10** — proteção do branch, revisão de código, releases assinadas,
  dependências fixadas, fuzzing, análise estática. Virou o gráfico
  "Governança e segurança", com as barras da pior para a melhor. Uma
  verificação que o OpenSSF não conseguiu avaliar vem como `-1` e aparece
  como um traço: "não deu para olhar" não é "a prática não existe". Um
  repositório que a varredura não alcançou recebe a frase "o OpenSSF ainda
  não examinou este repositório" — nunca um zero.
- **Perfil de comunidade do GitHub** (`/community/profile`) mais
  **`/rulesets`**: os arquivos que o projeto mantém (README, guia de
  contribuição, código de conduta, licença SPDX, modelos de issue e de
  pull request) e as regras de proteção que ele mesmo criou. Viraram o
  checklist "A saúde do projeto": "O GitHub dá 87% de saúde a este
  projeto. Licença: AGPL-3.0. 15 de 16 regras de proteção ativas."

E o que foi verificado e **descartado**, com a razão:

| Fonte | Por que não entrou |
|---|---|
| commit.god | o domínio não resolve (NXDOMAIN); não há API nem rastro de ter existido |
| OSS Insight | a API documentada devolve 500 em todos os repositórios testados, inclusive o exemplo da documentação |
| libraries.io | o endpoint de repositório exige chave; o de pacote dá 10/min sem chave |
| CII Best Practices | só 20 dos projetos têm `repo_url`; não dá para juntar com o catálogo |
| deps.dev | o Scorecard dele está defasado (6,8 de agosto contra 7,4 de novembro da API do OpenSSF) |
| shields.io | é proxy com cache de 30 min; serve de reserva, não de fonte |
| `/stats/code_frequency` | responde 422 em repositórios com mais de 10.000 commits |
| `/stats/contributors` | devolve zero em contagens de linhas quando o repositório passa de 10.000 commits |
| `/community/code_of_conduct` | saiu da especificação da API; responde 404 mesmo onde existe código de conduta |

**A comparação de dois repositórios** ficou pronta na mesma rodada:
`/compare?a=owner/repo&b=owner/repo`, com o número a número (15 linhas,
a razão entre os dois e o destaque de quem lidera cada linha — nas linhas
de tempo, quem tem menos), e as curvas na mesma escala: commits por semana,
PRs mesclados por mês, tempo mediano até o merge e estrelas por semana,
**nas mesmas datas**. A página de busca ganhou uma caixa de marcar em cada
candidato; marcar dois leva à comparação.

Um detalhe que a comparação exigiu: as duas séries de estrelas foram
alinhadas **pelo calendário**, não pela posição na lista. Um repositório
com 676 semanas e outro com 82 ficariam errados se a comparação pegasse
"os últimos N" de cada um.

### A última rodada: a parte de IA local, reformulada

O dono liberou a parte de IA local, que até aqui ficava marcada em vermelho e
intocada. O pedido foi duplo:

> "a parte sobre a ia local e o mechan para o bestmodel deve ter uma
> introducao, tipo esse repositorio eh sua liberdade da camada da aplicacao
> mas voce ainda depede da camada de tokens, nao sei como chamar, para
> idependencia de tokens voce consegue rodar esse projeto localmennte? ai se
> tiver preenchido qual eh o hardware da pessoa vem o widget do bestmodel
> com as respostas"

Três decisões saíram disso, e as três são do dono, não do modelo:

**O nome da camada.** Ele escreveu a ideia e disse que não sabia como chamar.
A parte em que a inferência é servida por outra pessoa é a **camada de
tokens** — é ela que cobra por token, que decide o que o seu modelo pode e
não pode fazer, e que é a última dependência antes de o caminho fechar.
O estado em que ela deixa de existir é a **independência de tokens**.

**A seção abre com a pergunta, não com a tabela.** A página agora termina
com "Independência de tokens", e a ordem dentro dela é: o que o repositório
já te dá (a liberdade da camada da aplicação), o que ele não te dá (a
inferência ainda vem emprestada), a pergunta que fecha ("você consegue rodar
este projeto localmente?") e só então o formulário.

**A resposta vem com a máquina.** A pergunta da independência não se
responde no abstrato: depende do que o leitor tem. Então há um formulário
— máquina e memória da GPU — e, preenchido, o widget do bestmodel aparece
com a resposta **daquela** máquina, vinda da API (`model-pick-v1`): modelo,
memória de pico, velocidade e o nível de confiança que a fonte declarou.
Sem a máquina, **o widget não aparece**: não há resposta para dar e a página
não inventa número. Os links de intenção carregam a máquina do leitor, para
a resposta da outra intenção ser do mesmo hardware.

O oráculo ganhou a prova disso: numa página sem máquina, a seção mostra a
introdução, a pergunta e o formulário, e **não** traz "VRAM pico"; com a
máquina, traz o widget; num repositório que não roda modelo, não traz
widget nenhum.

### O que ficou para trás nesta rodada

O widget continua sendo uma **exceção**: só aparece nos repositórios da
lista curada, e continua no fim da página. A página de repositório segue
sendo a página de quem decide se adota a ferramenta.

### O defeito que a conferência manual achou: a varredura ausente calava

O README prometia, desde a rodada das fontes, que um repositório que a
varredura do OpenSSF não alcançasse **não receberia zero**: a página diria
que ele ainda não foi examinado. O código não cumpria. A frase estava no
dado (`Scorecard.missing`) e o painel só desenhava o gráfico quando havia
verificações — então, num repositório não examinado, o gráfico inteiro
desaparecia **em silêncio**.

O leitor via um repositório sem nenhuma pista de que existe uma varredura
semanal de governança, ou de que ela não o alcançhou. Para quem está
decidindo se adota a ferramenta, isso é a mesma falha que a mediana da
amostra foi: uma ausência de resposta parecendo uma resposta.

A correção é o oposto do que parece: o painel **ganha** um item quando não
tem número. Se a varredura não alcançou o repositório, o gráfico
"Governança e segurança" aparece com a frase "o OpenSSF ainda não examinou
este repositório" e nada mais — sem barra, sem zero, sem pontuação
inventada. A regra do painel continua a mesma: **todo número vem da sua
fonte, e a falta de fonte se declara**.

Isso só apareceu porque alguém leu a página do `anomalyco/opencode` (um dos
repositórios não examinados) e procurou a frase. O oráculo ganhou a prova:
um repositório com a varredura ausente precisa mostrar a frase na página.

### A segunda regressão: o GAP que voltou a listar como se fosse resposta

A mesma leitura encontrou outro: a busca por "crm automoção de vendas" diz
**"Não existe — o catálogo não cobre essa busca"** e, logo abaixo, mostra
**"Candidatos ranqueados"** com oito repositórios de score 0,25. A página se
contradiz: o veredito fecha a porta e a lista em seguida a abre.

Isto **já tinha sido corrigido** (o commit `215806b`, "GAP sem candidatos
ranqueados"), e a correção se perdeu na refatoração que trocou a lista
simples pelos cartões com maturidade: o texto que dizia "nenhum deles cobre
a busca inteira" foi embora junto com o `<ul class="plain">` que ele
introduzia, e ninguém olhou para o GAP **com** candidatos — o oráculo cobria
só o GAP **sem** eles.

A frase voltou, e o oráculo ganhou a prova do segundo caso: uma busca que é
um GAP com vizinhos precisa dizer que nenhum deles cobre. O mesmo teste
unitário cobre a página.

A lição é a das outras duas: **o portão prova o caso que ele conhece**. Um
oráculo que só prova "não existe" não sabe nada sobre "existem vizinhos que
não cobrem" — e é esse o caso que a página mostra primeiro.

