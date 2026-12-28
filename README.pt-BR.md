# repository.best

[English](README.md) · Quer ajudar? Veja [CONTRIBUTING.md](CONTRIBUTING.md): um repositório ou uma fusão nova é um arquivo pequeno, e dá para propor por formulário, sem usar git.

Diretório de projetos open source para usar e para fundir: produtos prontos,
que substituem software comercial, e peças maduras (bibliotecas, modelos,
motores e SDKs) para criar produtos novos. A busca é por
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

- **O catálogo** (`data/seed/repos.json`) tem 94 repositórios open source,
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

## O painel de maturidade

A página de um repositório é a página de quem decide se adota a
ferramenta. Ela não mostra um placar: mostra os **números de
desenvolvimento** que essa decisão pesa, todos lidos da API do GitHub.

| O que a página mostra | De onde vem |
|---|---|
| Commits totais, PRs abertos e fechados, issues, releases, contribuidores, watchers | contagem pelo cabeçalho `Link` da API, um request por número |
| Commits por semana (52 semanas) | `stats/commit_activity` |
| PRs mesclados por mês (12 meses) | API de busca, `is:merged`, uma consulta por mês |
| Tempo mediano até o merge | as datas de criação e fechamento dos PRs que a busca devolveu — nos meses com mais de 100 PRs mesclados, a mediana é de uma amostra de 100, e o gráfico diz quais |
| A fila e o ritmo | PRs abertos hoje contra PRs mesclados por mês — a mesma unidade, para o tempo que a fila leva |
| Tempo mediano até o merge, mês a mês | a mesma mediana, por mês, em horas — o volume diz quanto código andou, a curva diz quanto o projeto responde a quem contribui |
| Concentração do trabalho | participação do maior contribuidor no total de commits |
| Commits por ano desde a criação | commits ÷ idade, para comparar projetos de idades diferentes |
| Estrelas por mês desde a criação | estrelas ÷ idade |
| Estrelas por semana | `stargazers/history`: a API do GitHub agrupa as estrelas por semana, e o dia a dia dentro da semana |
| Curva de estrelas | o acumulado das semanas, desde a primeira estrela do projeto |
| Governança e segurança | OpenSSF Scorecard (`api.securityscorecards.dev`): a varredura semanal do repositório, com 14 verificações de 0 a 10 |
| A saúde do projeto | perfil de comunidade do GitHub (README, guia de contribuição, código de conduta, licença, modelos de issue e de pull request) e as regras de proteção que o próprio repositório criou |

Os gráficos não ficam empilhados: a página oferece **um seletor** (Ritmo do
código · PRs mesclados · Tempo até o merge · Concentração · Fila de pull
requests · Estrelas por semana · Curva de estrelas · Todos) e cada gráfico traz **a frase que
diz o que os números significam** — por exemplo, "a fila de hoje equivale a
42,5 dias de trabalho no ritmo atual". O seletor também responde à URL
(`#fila`), e sem JavaScript todos os gráficos ficam na página, um embaixo do
outro.

Duas regras valem em tudo isso:

1. **Nenhuma nota composta.** Não existe "maturidade 8,2/10". Cada
   indicador é um número com o período que ele compara — as quatro
   últimas semanas contra as quatro anteriores, o mês passado contra o
   mês antes — e a fonte de cada campo está escrita embaixo dele.
2. **O mês em andamento não entra em comparação.** Um mês que não
   acabou sempre parece uma queda; ele aparece no gráfico em amarelo,
   marcado como parcial.
3. **A amostra é declarada.** A API de busca devolve no máximo 100 pull
   requests por consulta. Num mês com mais PRs mesclados que isso, a
   mediana do tempo até o merge é medida sobre os 100 mais recentes: o
   ponto aparece vazado no gráfico e o texto diz por quê.
4. **A governança tem nome e data.** O OpenSSF Scorecard é uma varredura
   semanal: o gráfico diz de que dia é o resultado. Uma verificação que o
   OpenSSF não conseguiu avaliar vem como `-1` e aparece como um traço —
   "não deu para olhar" não é "a prática não existe". E um repositório
   que a varredura ainda não alcançou não recebe zero: a página diz que
   ele ainda não foi examinado.
5. **A curva de estrelas é da API, não do diretório.** A API do GitHub
   não expõe a data de cada estrela na listagem, mas expõe o
   **histórico por semana** (`stargazers/history`) — que é exatamente a
   fonte que o [star-history.com](https://www.star-history.com/) lê para
   desenhar a curva dele. O site do star-history não publica API de
   dados: os gráficos dele vêm de lá. Aqui a série é lida da API, guardada
   no cache e desenhada como SVG próprio, com a frase do que ela diz.
   A semana começa no domingo e pode estar deslocada em um dia: o texto
   embaixo do gráfico avisa.

A coleta vive em `bin/fetch-maturity.py` e é cacheada em SQLite
(`data/maturity.sqlite3`, fora do versionamento). A página lê o cache:
ela nunca chama a API do GitHub enquanto responde a um pedido, e um
repositório ainda não coletado aparece **sem painel**, nunca com um
painel de zeros.

## Comparar dois repositórios

A busca diz qual repositório responde à pergunta. A **comparação** diz qual
dos dois é a aposta mais segura: `/compare?a=owner/repo&b=owner/repo` põe os
dois lado a lado — o número a número (estrelas, commits, contribuidores,
fila de pull requests, concentração, tempo de merge) com a razão entre os
dois e o destaque de quem lidera cada linha, e as **curvas na mesma
escala** (commits por semana, PRs mesclados por mês, tempo mediano até o
merge, estrelas por semana, nas mesmas datas). Sem JavaScript, a
comparação continua inteira.

Dois caminhos para chegar nela: `/compare` abre com os dois seletores, e a
página de busca traz uma caixa de marcar em cada candidato — marcar dois
leva à comparação.

## O widget só onde ele faz sentido

O widget responde "qual modelo roda na minha máquina". Essa pergunta só
tem sentido num repositório que roda um modelo. Então ele aparece só
nos que estão na lista curada de `data/model-widget.json` — hoje, os
harnesses de código (opencode, aider, cline, continue, OpenHands, dyad)
e mais três que aceitam modelo local — e em nenhum outro. Cada entrada
da lista diz **por que**, em português, na própria página.

Dentro do widget, a intenção é escolhida pelo leitor (texto, visão,
imagem), e só as intenções que fazem sentido naquele repositório são
oferecidas.

O widget fica **no fim da página**: a página é sobre o projeto, e o modelo
que roda dentro dele é o extra. Cada modelo é um cartão, com o número da
fonte no formato brasileiro e o nome da métrica da fonte no `title`.

### A introdução: a camada da aplicação e a camada de tokens

A seção final não abre com a tabela de modelos. Abre com o que o
repositório **não** resolve sozinho:

> Este repositório é a sua liberdade na camada da aplicação: o código é
> livre, você lê o que roda no seu servidor, ninguém pode te cobrar por ele.
> Mas a inferência ainda vem emprestada. Enquanto o modelo é servido na
> nuvem de outra pessoa, cada token que a sua pergunta gasta é um token de
> outra pessoa, e a sua conta depende de uma decisão que não é sua. A
> camada de tokens é a última dependência do caminho.
>
> Para ser independente dela, a pergunta é uma só: você consegue rodar
> este projeto localmente?

O **nome da camada** era a dúvida do dono ("não sei como chamar"). A
resposta que ficou: **a camada de tokens** — a parte em que a inferência é
servida por outra pessoa. A **independência de tokens** é o estado em que
ela roda na sua máquina.

E a pergunta só tem resposta com a máquina do leitor. Por isso a seção
agora tem um formulário: **qual é a sua máquina?** (as chaves de rig que a
API do bestmodel aceita, com a memória de cada uma, e a memória livre para
quem tem uma placa diferente) e a memória da GPU em GiB. Com a máquina
preenchida, o widget vem com a resposta da fonte (`model-pick-v1`) para
aquela máquina: modelo, memória de pico, velocidade e nível de
confiança, como a API os mediu.

Sem a máquina, **o widget não aparece**: não há resposta para dar, e a
página não inventa número. Os links de intenção carregam a máquina do
leitor, para a resposta da outra intenção ser para o mesmo hardware. A
lista completa das 185 máquinas que o pool mediu fica a um clique, em
`bestmodel.run/hardware`.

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
uv pip install --python .venv/bin/python -e . pytest
.venv/bin/python -m uvicorn rb.api:create_app --factory --port 8080
```

Rotas: `/` (home), `/search?q=`, `/repos/{owner}/{name}` (com o painel de
maturidade e, onde faz sentido, o widget), `/unanswered`,
`/embed`, `/embed/mural`, `/unanswered.xml`, `/og.png`, `/llms.txt`,
`/api/health`, `/api/search?q=`, `/api/discover?need=`, `/api/repos/{owner}/{name}`,
`/api/unanswered`, e o servidor MCP em `/mcp`.

## Coletar a maturidade

```bash
GITHUB_TOKEN=... .venv/bin/python bin/fetch-maturity.py            # o catálogo inteiro
GITHUB_TOKEN=... .venv/bin/python bin/fetch-maturity.py --repo grafana/grafana --months 6
```

Com token a API do GitHub deixa 5000 requests por hora; sem token são
60, e o catálogo não cabe. A API de busca tem limite próprio (30 por
minuto), e é ela que conta os PRs mesclados de cada mês — por isso a
coleta leva meia hora, e ela guardou a data de cada coleta para a curva
de estrelas.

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
| `src/rb/github.py` | leitor da API do GitHub (contagem pelo `Link`, atividade semanal, PRs mesclados) |
| `src/rb/maturity.py` | o painel de maturidade: o registro, o cache e as regras dos indicadores |
| `src/rb/model_widget.py` | a lista curada de onde o widget do bestmodel faz sentido |
| `src/rb/numbers.py` | os números e as datas no formato brasileiro |
| `bin/fetch-maturity.py` | a coleta da maturidade do catálogo, com token do GitHub |
| `data/model-widget.json` | a lista curada dos repositórios que rodam um modelo |
| `static/og-card.html` | a fonte da imagem da prévia social, em português e em inglês |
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
