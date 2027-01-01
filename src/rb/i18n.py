"""The two languages of the directory.

The site is written in Brazilian Portuguese and it is also served in
English. The text of the page is Portuguese in the source, and the
English of every phrase lives in this module: the Portuguese literal is
the key, and the English is what it becomes when the reader asks for it.

That shape has a reason. The pages are built by concatenating HTML in
Python, so there is no template file to mark up and no extractor to
run: the phrase *is* the string literal in the code. A catalog keyed by
the phrase itself keeps the two side by side, and the fallback is
deliberate: a phrase the catalog does not know stays in Portuguese
rather than disappearing. `rb.i18n` also knows how to tell that this
happened, so the gate can fail instead of shipping a half-translated
page.

The catalog is `EN`: Portuguese in, English out. The reader's language
lives in a context variable, because the pages are rendered by functions
that do not take a language argument and threading one through every
call site would change the shape of the code for no gain.
"""

from __future__ import annotations

import os
import re
from contextvars import ContextVar
from typing import Any

# The languages the directory speaks. Portuguese is the one it was
# written in; English is the one that reaches the readers whose
# repositories are in English.
LANGUAGES = ("pt", "en")

# The default: the page in Portuguese, as it was written.
DEFAULT_LANGUAGE = "pt"


def visitor_language() -> str:
    """The language for a reader who asked for none.

    `RB_DEFAULT_LANGUAGE` sets it for one server. A search engine sends no
    language at all, so this is also the language it indexes.
    """
    asked = os.environ.get("RB_DEFAULT_LANGUAGE", "").strip().lower()
    return asked if asked in LANGUAGES else DEFAULT_LANGUAGE


# The language of the request being rendered.
_LANGUAGE: ContextVar[str] = ContextVar("rb_language", default=DEFAULT_LANGUAGE)

# The address of the page being rendered, in each language.
_URLS: ContextVar[dict[str, str] | None] = ContextVar("rb_language_urls", default=None)

# The phrases the catalog did not know. The gate reads them.
_FALLBACKS: ContextVar[tuple[str, ...]] = ContextVar("rb_fallbacks", default=())

# The cookie that keeps the choice of the reader.
COOKIE_NAME = "rb_lang"


def set_language(language: str) -> None:
    """The language of the page being rendered.

    An unknown language falls back to the default rather than raising:
    a page in the wrong language is better than a page that does not
    answer.
    """
    code = str(language or "").strip().lower()[:2]
    _LANGUAGE.set(code if code in LANGUAGES else DEFAULT_LANGUAGE)


def get_language() -> str:
    """The language of the page being rendered."""
    return _LANGUAGE.get()


def set_language_urls(urls: dict[str, str] | None) -> None:
    """The address of this page in each language, for the switch."""
    _URLS.set(urls)


def language_urls() -> dict[str, str]:
    """The address of this page in each language, empty outside a request."""
    return _URLS.get() or {}


def fallbacks() -> list[str]:
    """The phrases served in Portuguese because the catalog lacks them."""
    return list(_FALLBACKS.get())


def reset_fallbacks() -> None:
    """Forget the phrases the catalog did not know."""
    _FALLBACKS.set(())


def _english(text: str) -> str | None:
    """The English of a phrase. A missing one is remembered."""
    english = EN.get(text)
    if english is None and text and text not in _FALLBACKS.get():
        _FALLBACKS.set((*_FALLBACKS.get(), text))
    return english


def is_english() -> bool:
    """Whether the page being rendered is in English."""
    return get_language() == "en"


# The English of every phrase the site says. The key is the Portuguese
# literal, character for character; the value is the English.
#
# A phrase with a placeholder in it keeps the same placeholder in both
# languages, so a sentence is translated as a sentence and not as a
# fragment around a number.
EN: dict[str, str] = {
    # What a project needs to run.
    "mínimo {low}, recomendado {high}": "at least {low}, {high} recommended",
    "mínimo {low}": "at least {low}",
    "recomendado {high}": "{high} recommended",
    "obrigatória": "required",
    "opcional": "optional",
    "a documentação não pede": "the documentation does not ask for one",
    "pede placa de vídeo": "needs a graphics card",
    "{size} de RAM": "{size} of RAM",
    "aceita IA local": "works with local AI",
    "Memória (RAM)": "Memory (RAM)",
    "Memória da placa (VRAM)": "Graphics memory (VRAM)",
    "Placa de vídeo": "Graphics card",
    "Qual modelo de IA cabe na sua máquina": "Which AI model fits your machine",
    "Aqui o modelo é você quem escolhe. Ele usa memória além da que o projeto pede.": "Here you choose the model. It uses memory on top of what the project asks for.",
    "Memória e velocidade": "Memory and speed",
    "Modelo": "Model",
    "{bits} bits": "{bits}-bit",
    "1 bit": "1-bit",
    "O primeiro da lista do bestmodel.run para texto em cada máquina, com medições da comunidade até {day}.": "The first on the bestmodel.run list for text on each machine, with numbers reported by the community up to {day}.",
    "Ver para outra máquina": "See it for another machine",
    "o autor não informa": "the author does not say",
    "citada na documentação, sem dizer se é obrigatória": "mentioned in the documentation, without saying if it is required",
    "Espaço em disco": "Disk space",
    "IA no seu computador": "AI on your computer",
    "precisa de um modelo, à sua escolha": "needs a model, and you choose it",
    "opcional, com o modelo que você escolher": "optional, with the model you choose",
    "traz o próprio modelo": "brings its own model",
    "opcional, com modelo próprio": "optional, with its own model",
    "fonte": "source",
    "As frases do autor": "What the author wrote",
    "Já rodou na sua máquina?": "Have you run it on your machine?",
    "Conte a velocidade no bestmodel.run": "Report the speed on bestmodel.run",
    "Ver as máquinas já medidas": "See the machines already measured",
    "O que precisa para rodar": "What it needs to run",
    "Lido no README e nas páginas de instalação em {day}. O que o autor não escreveu não é estimado aqui.": "Read in the README and the install pages on {day}. What the author did not write is not estimated here.",
    "Este projeto aceita um modelo de IA rodando no seu computador. A memória da sua máquina decide qual.": "This project accepts an AI model that runs on your computer. The memory of your machine decides which one.",
    # --- pieces and fusions -----------------------------------------------
    "peça": "piece",
    "pacote Python": "Python package",
    "pacote JavaScript ou TypeScript": "JavaScript or TypeScript package",
    "biblioteca em C, C++, Rust ou Go": "library in C, C++, Rust or Go",
    "biblioteca em Java ou Kotlin": "library in Java or Kotlin",
    "biblioteca em Swift ou Objective-C": "library in Swift or Objective-C",
    "biblioteca em .NET": "library in .NET",
    "biblioteca em PHP, Ruby ou Elixir": "library in PHP, Ruby or Elixir",
    "biblioteca em Dart": "library in Dart",
    "API HTTP": "HTTP API",
    "linha de comando": "command line",
    "webhook": "webhook",
    "aceita plugins": "accepts plugins",
    "MCP": "MCP",
    "componente para página": "component for a page",
    "arquivos em formato aberto": "files in an open format",
    "modelo treinado para baixar": "trained model to download",
    "conexão de banco ou fila": "database or queue connection",
    "contêiner pronto": "ready container",
    "Recebe": "Takes",
    "Entrega": "Gives",
    "Conecta por": "Connects through",
    "Tipo": "Type",
    "Peça para construir produtos": "Piece to build products with",
    "{full_name} no repository.best: uma peça open source para construir algo novo.": "{full_name} on repository.best: an open source piece to build something new.",
    "Peças": "Pieces",
    "Junte projetos open source e crie algo novo.": "Join open source projects and make something new.",
    "Fusões para começar": "Fusions to start with",
    "Ver todas as fusões": "See all the fusions",
    "Peças para construir": "Pieces to build with",
    "repository.best: junte projetos open source e crie produtos novos": "repository.best: join open source projects and create new products",
    "Diretório de projetos open source para usar e para fundir: produtos prontos, peças maduras e ideias de fusão, com veredito de três modos: existe, fusão ou não existe.": "Directory of open source projects to use and to join: finished products, mature pieces and fusion ideas, with a three-mode verdict: it exists, fusion or it does not exist.",
    "repository.best: projetos open source para usar e para fundir, com veredito de três modos.": "repository.best: open source projects to use and to join, with a three-mode verdict.",
    "{count} para juntar com outros e criar produtos novos.": "{count} to join with others and create new products.",
    "Peças open source para criar produtos": "Open source pieces to create products with",
    "Bibliotecas, modelos, motores e SDKs maduros. Sozinhos não são um produto; juntos, viram um.": "Mature libraries, models, engines and SDKs. Alone they are not a product; together, they become one.",
    "Dois projetos abertos que, juntos, viram algo que nenhum dos dois é sozinho.": "Two open projects that, together, become something neither of them is alone.",
    "Fusões de projetos open source - repository.best": "Fusions of open source projects - repository.best",
    "Pares de projetos open source que juntos viram produtos novos.": "Pairs of open source projects that together become new products.",
    "Como juntar": "How to join them",
    "Fusões com este projeto": "Fusions with this project",
    "Mas a peça principal existe. Falta construir o produto em volta dela.": "But the main piece exists. The product around it is what is missing.",
    "Ninguém entrega isso pronto, mas estas peças maduras fazem partes do trabalho.": "Nobody delivers this finished, but these mature pieces do parts of the work.",
    "Quer criar a sua versão ou uma extensão? Estas peças maduras fazem partes do trabalho.": "Do you want to make your own version or an extension? These mature pieces do parts of the work.",
    "Peças maduras que podem ajudar. Confira se servem antes de usar:": "Mature pieces that can help. Check that they fit before using them:",
    "Aprendizado de máquina": "Machine learning",
    "Construir com modelos de linguagem": "Build with language models",
    "Visão computacional": "Computer vision",
    "Fala e som": "Speech and sound",
    "Imagem e vídeo": "Image and video",
    "Criar sites e APIs": "Build sites and APIs",
    "Componentes de interface": "Interface components",
    "Criar aplicativos": "Build apps",
    "Montar o seu terminal": "Make your own terminal",
    "Montar a sua área de trabalho": "Make your own desktop",
    "Gráficos e diagramas": "Charts and diagrams",
    "Editores para embutir": "Editors to embed",
    "3D, 2D e física": "3D, 2D and physics",
    "Mapas e rotas": "Maps and routes",
    "Ler e gerar documentos": "Read and write documents",
    "Processar dados": "Process data",
    "Busca e recomendação": "Search and recommendation",
    "Guardar dados": "Store data",
    "Tempo real e colaboração": "Real time and collaboration",
    "Login e criptografia": "Login and cryptography",
    "Automatizar navegador e telas": "Automate browsers and screens",
    "Robôs, avisos e filas": "Bots, notices and queues",
    "Tarefas em segundo plano": "Background jobs",
    "Criar extensões": "Make extensions",
    "Robôs e aparelhos": "Robots and devices",
    "Cálculo e simulação": "Maths and simulation",
    "Idiomas e texto": "Languages and text",
    "Criar ferramentas de código": "Make code tools",
    "Rede e servidores": "Networks and servers",
    "A chave foi salva e respondeu ao teste.":
        "The key was saved, and it answered the test.",
    "A chave foi salva, mas o teste falhou: {problem}":
        "The key was saved, but the test failed: {problem}",
    "A primeira escolha na busca e na triagem, com o GLM 5.3 Flash.":
        "The first choice for the search and the sorting, with GLM 5.3 Flash.",
    "A reserva: responde quando a Z.AI falha ou chega ao limite do dia.":
        "The reserve: it answers when Z.AI fails or reaches the limit of the day.",
    "Ainda não temos um projeto verificado para tudo o que você pediu. O pedido entrou na nossa fila: antes de recomendar um projeto, conferimos a licença e se alguém ainda cuida dele.":
        "We do not have a checked project for everything you asked yet. Your request is in our queue: before we recommend a project, we check its license and whether somebody still maintains it.",
    "Alguém pediu:":
        "Somebody asked for:",
    "Chave do DeepSeek":
        "DeepSeek key",
    "Feito com a fábrica de software llms.surf":
        "Made with the llms.surf software factory",
    "Isto não parece uma chave.":
        "This does not look like a key.",
    "Os projetos abaixo fazem quase tudo. Ainda falta um projeto verificado para: {parts}.":
        "The projects below do almost everything. A checked project is still missing for: {parts}.",
    "Pedidos que o catálogo não atende":
        "Requests the catalog cannot answer",
    "Quer isto funcionando na sua empresa?":
        "Do you want this running at your company?",
    "Reserva no DeepSeek: US$ {spent} de US$ {ceiling}.":
        "DeepSeek reserve: US$ {spent} of US$ {ceiling}.",
    "achado pela nossa busca":
        "found by our search",
    "achou {count}":
        "found {count}",
    "na fila":
        "in the queue",
    "sugerido por um agente":
        "suggested by an agent",
    "licença fora do padrão":
        "custom license",
    # The suggestions and the page of the owner.
    "Token do GitHub": "GitHub token",
    "Só leitura. Usado para coletar os números e os gráficos.": "Read only. Used to collect the numbers and the charts.",
    "Chave da Z.AI": "Z.AI key",
    "salva em {date}": "saved on {date}",
    "Colar uma chave nova": "Paste a new key",
    "Testar e salvar": "Test and save",
    "Salvar": "Save",
    "Chaves": "Keys",
    "Uma chave salva nunca aparece de novo. Para trocar, cole a nova.": "A saved key is never shown again. To change it, paste the new one.",
    "O GitHub não aceitou este token. A chave antiga continua valendo.": "GitHub did not accept this token. The old key is still in use.",
    "Isto não parece um token do GitHub só de leitura: ele começa com github_pat_.": "This does not look like a read-only GitHub token: it starts with github_pat_.",
    "O GitHub aceitou o token, e ele foi salvo.": "GitHub accepted the token, and it was saved.",
    "na fila da triagem": "waiting to be read",
    "esperando a decisão do dono": "waiting for the owner to decide",
    "aprovado, coletando os números": "approved, collecting the numbers",
    "no catálogo": "in the catalog",
    "não entrou": "not accepted",
    "já está no catálogo": "already in the catalog",
    "não é um endereço de repositório do GitHub": "not the address of a GitHub repository",
    "Sugira um projeto": "Suggest a project",
    "Cole o link de um projeto open source que substitui um produto pago. Não precisa de conta.": "Paste the link of an open source project that replaces a paid product. No account needed.",
    "Links do GitHub, um em cada linha": "GitHub links, one on each line",
    "Enviar sugestão": "Send suggestion",
    "O que acontece depois": "What happens next",
    "Uma IA lê a página do projeto e diz o que ele faz e qual produto substitui. Ela usa um provedor externo e só recebe o que já é público no GitHub.": "An AI reads the page of the project and says what it does and which product it replaces. It uses an external provider and only receives what is already public on GitHub.",
    "Uma pessoa decide se ele entra.": "A person decides if it gets in.",
    "Os números e os gráficos são coletados no GitHub, e o projeto aparece na busca.": "The numbers and the charts are collected from GitHub, and the project shows up in the search.",
    "Cada pessoa pode enviar até {count} links por dia.": "Each person can send up to {count} links a day.",
    "Sugira um projeto - repository.best": "Suggest a project - repository.best",
    "Chave errada.": "Wrong key.",
    "Aprovar sugestões": "Approve suggestions",
    "Chave do dono": "Key of the owner",
    "Entrar": "Sign in",
    "a IA recomenda": "the AI recommends it",
    "a IA tem dúvida": "the AI is not sure",
    "a IA não recomenda": "the AI does not recommend it",
    "sugerido {count} vezes": "suggested {count} times",
    "última mudança em {date}": "last change on {date}",
    "Aprovar": "Approve",
    "Recusar": "Refuse",
    "Triagem de hoje: {used} de {limit} tokens, em {calls} leituras.": "Read today: {used} of {limit} tokens, in {calls} readings.",
    "Sugerir projetos": "Suggest projects",
    "Esperando você": "Waiting for you",
    "Nada para decidir agora.": "Nothing to decide now.",
    "Coletando os números": "Collecting the numbers",
    "Na fila da triagem": "Waiting to be read",
    "No catálogo": "In the catalog",
    "Tirar do catálogo": "Remove from the catalog",
    "Recusados por você": "Refused by you",
    "Decidir de novo": "Decide again",
    "Fechados pela conferência": "Closed by the check",
    "Falta dizer o produto que ele substitui e a categoria.": "The product it replaces and the category are missing.",
    "{repo} foi aprovado. A coleta começa agora.": "{repo} was approved. The collection starts now.",
    "Isto já foi decidido.": "This was already decided.",
    "{repo} foi recusado.": "{repo} was refused.",
    "{repo} saiu do catálogo.": "{repo} left the catalog.",
    "{repo} voltou para a lista.": "{repo} is back on the list.",
    "{repo} vai ser tentado de novo.": "{repo} will be tried again.",
    "São links demais. Envie até {count} de cada vez.": "Too many links. Send up to {count} at a time.",
    "Nenhum link de repositório foi encontrado.": "No repository link was found.",
    "O limite de sugestões de hoje acabou. Volte amanhã.": "The limit of suggestions for today is over. Come back tomorrow.",
    "Recebido. Obrigado!": "Received. Thank you!",
    # --- the categories ---------------------------------------------------
    "Vídeo": "Video",
    "Agentes de código": "Coding agents",
    "Backend e dados": "Backend and data",
    "Documentos e notas": "Docs and notes",
    "Monitoramento": "Monitoring",
    "Análise de dados": "Analytics",
    "Design": "Design",
    "Coleta de dados da web": "Web scraping",
    "Automação": "Automation",
    "Formulários": "Forms",
    "E-mail e newsletter": "Email and newsletters",
    "Hospedagem de aplicativos": "App hosting",
    "Senhas": "Passwords",
    "Chat de equipe": "Team chat",
    "Projetos e tarefas": "Projects and tasks",
    "Chat com IA": "AI chat",
    "Atendimento": "Customer support",
    "Loja virtual": "Online stores",
    "Blog e sites": "Blogs and websites",
    "Filmes e música": "Movies and music",
    "Gestão da empresa": "Business management",
    "Cursos": "Courses",
    "Login e acesso": "Login and access",
    "Casa inteligente": "Smart home",
    "Acesso remoto": "Remote access",
    "Integração de dados": "Data integration",
    # --- the door for agents ------------------------------------------------
    "repository.best: o raio-X de projetos open source para agentes de código": "repository.best: the x-ray of open source projects for coding agents",
    "Saúde, ritmo e licença de projetos open source, medidos no GitHub, para o seu agente de código consultar por MCP antes de escolher. E uma página limpa para você comparar.": "Health, pace and license of open source projects, measured on GitHub, for your coding agent to check over MCP before it chooses. And a clean page for you to compare.",
    "Agentes": "Agents",
    "Para agentes de código": "For coding agents",
    "No terminal": "In the terminal",
    "Leia {url} e conecte o repository.best. Depois sugira projetos open source para o que estou construindo.": "Read {url} and connect repository.best. Then suggest open source projects for what I'm building.",
    "Tirar {name}": "Remove {name}",
    "Comparar aqui": "Compare here",
    "Copiar link da comparação": "Copy the link of this comparison",
    "O catálogo não tem {name}, ou ele ainda não foi medido.": "The catalog does not have {name}, or it was not measured yet.",
    "Comparar com:": "Compare with:",
    "Sem histórico de estrelas: {names}.": "No star history: {names}.",
    "Quem está sendo escrito agora.": "Which one is being written now.",
    "Quanto entra no projeto a cada mês.": "How much gets into the project each month.",
    "A linha mais baixa responde mais rápido a quem contribui.": "The lowest line answers contributors faster.",
    "Quanto dos commits vem de uma pessoa só.": "How much of the commits comes from one person.",
    "Adicionar projeto": "Add a project",
    "Cole no seu agente": "Paste this into your agent",
    "Prefiro o comando: Claude Code, Codex ou Cursor": "I'd rather run the command: Claude Code, Codex or Cursor",
    "Ou pelo comando": "Or with the command",
    "{count} estrelas": "{count} stars",
    "+{count} em 4 semanas": "+{count} in 4 weeks",
    "código de {date}": "last push {date}",
    "Exemplo com dados reais": "Example with real data",
    "Crie a tela de escrever posts do meu blog em React.": "Build the screen where I write posts for my React blog.",
    "Antes de escrever um editor do zero, veja estes:": "Before I write an editor from scratch, look at these:",
    "Uso o primeiro?": "Shall I use the first one?",
    "Sugere 2 ou 3 projetos para o que você está construindo, sem você pedir.": "Suggests 2 or 3 projects for what you are building, without being asked.",
    "projetos no catálogo": "projects in the catalog",
    "produtos pagos com alternativa": "paid products with an alternative",
    "última leitura do GitHub": "last read from GitHub",
    "Seu agente acha o projeto open source certo enquanto você constrói.": "Your agent finds the right open source project while you build.",
    "Ele sugere 2 ou 3, com adoção, ritmo e licença medidos no GitHub. Você só escolhe.": "It suggests 2 or 3, with adoption, freshness and license read from GitHub. You just pick.",
    "Ou procure você mesmo": "Or search yourself",
    "Em ~/.cursor/mcp.json, ou no JSON de outro cliente MCP": "In ~/.cursor/mcp.json, or in the JSON of another MCP client",
    "Copiar para {name}": "Copy for {name}",
    "Sem conta e sem chave. Para ler sem MCP:": "No account and no key. To read without MCP:",
    "API com documentação": "API with documentation",
    "Dados depois do corte do treino": "Data from after the training cutoff",
    "Estrelas e commits das últimas semanas, lidos do GitHub. Cada raio-X diz o dia em que foi medido.": "Stars and commits of the last weeks, read from GitHub. Every x-ray says the day it was measured.",
    "Raio-X de engenharia": "Engineering x-ray",
    "Ritmo de commits, fila de pull requests, tempo até o merge e quanto o projeto depende de uma pessoa só.": "Commit pace, pull request queue, time to merge and how much the project depends on one person.",
    "Quando nenhum projeto resolve sozinho, o catálogo mostra as peças para combinar.": "When no project does it alone, the catalog shows the pieces to combine.",
    "Seu agente escolhe projetos pelo que leu até o corte do treino. Aqui ele confere se o projeto ainda anda, se responde a quem contribui e se depende de uma pessoa só.": "Your agent picks projects from what it read before its training cutoff. Here it checks whether a project still moves, answers its contributors and depends on one person.",
    "Codex pelo config.toml": "Codex through config.toml",
    "As ferramentas": "The tools",
    "Peça assim": "Ask like this",
    "Número que não foi medido vem como null, nunca como zero. Não há nota final: quem escolhe é o seu agente, com você.": "A number that was not measured comes as null, never as zero. There is no final grade: your agent chooses, with you.",
    "Acha projetos por intenção, por produto pago ou por nome. Responde MATCH, FUSION ou GAP.": "Finds projects by intent, by paid product or by name. Answers MATCH, FUSION or GAP.",
    "O raio-X completo de um projeto: ritmo, fila, tempo até o merge, concentração e licença.": "The whole x-ray of one project: pace, queue, time to merge, concentration and license.",
    "Dois ou três projetos lado a lado, quem lidera cada número e o link da página.": "Two or three projects side by side, who leads each number and the link of the page.",
    "Receitas para juntar projetos quando um só não resolve.": "Recipes to join projects when one is not enough.",
    "O que as pessoas procuraram e ainda não existe aqui.": "What people searched for and is not here yet.",
    "Põe um projeto na fila de revisão do catálogo.": "Puts a project in the review queue of the catalog.",
    "Preciso de uma alternativa ao Notion para o meu servidor. Consulte o repository.best, compare as duas melhores e diga qual você escolheria e por quê.": "I need a Notion alternative for my own server. Check repository.best, compare the best two and say which one you would choose and why.",
    "Veja no repository.best a saúde dos projetos de que este código depende e avise quais estão parando.": "Check on repository.best the health of the projects this code depends on, and tell me which ones are slowing down.",
    "n/d": "n/a",
    # --- sharing, votes, offers and recipes ---------------------------------
    "alternativa à nuvem do {product}": "alternative to the {product} cloud",
    "Precisa disso rodando em produção?": "Need this running in production?",
    "Peça uma implementação privada via llms.surf": "Ask for a private implementation via llms.surf",
    "Prefere receber pronto?": "Would you rather get it ready to use?",
    "Quer {project} rodando na sua empresa?": "Want {project} running at your company?",
    "Rodar no seu servidor (links de afiliado):": "Run it on your own server (affiliate links):",
    "própria": "custom",
    "Alternativa a": "Alternative to",
    "Linguagem": "Language",
    "Voto contado": "Vote counted",
    "Eu também preciso": "I need this too",
    "Lado a lado": "Side by side",
    "Um projeto assim depende muito de uma pessoa.": "A project like this depends heavily on one person.",
    "Há um mantenedor principal forte, com a comunidade dividindo os commits.": "There is a strong main maintainer, with the community sharing the commits.",
    "A manutenção está bem distribuída entre os contribuidores.": "The maintenance is well spread among the contributors.",
    "validada": "validated",
    "starter kit": "starter kit",
    "abrir o starter kit": "open the starter kit",
    "Ideia: escrita com base na documentação dos dois projetos, ainda sem teste. Validada: há uma prova pública de que funciona. Starter kit: além da prova, há um modelo pronto para copiar.": "Idea: written from the documentation of the two projects, not tested yet. Validated: there is public proof that it works. Starter kit: besides the proof, there is a template ready to copy.",
    "Como executar": "How to run it",
    "Copiar o pedido para o agente": "Copy the request for your agent",
    "Quero juntar dois projetos de código aberto para isto: “{intent}”.": "I want to join two open source projects for this: “{intent}”.",
    "Os projetos:": "The projects:",
    "Como eles se ligam:": "How they connect:",
    "Comece por este modelo: {url}": "Start from this template: {url}",
    "Ninguém testou esta união ainda. Confira no README de cada projeto antes de instalar e me avise se algo não bater.": "Nobody has tested this combination yet. Check the README of each project before you install, and tell me if something does not match.",
    "- Confira a licença dos dois projetos para o uso que eu quero.": "- Check that the license of both projects allows the use I want.",
    "O que o seu agente recebe": "What your agent gets",
    "Resposta de get_repository_health, com os campos principais. A data da medição vem junto:": "Answer of get_repository_health, with the main fields. The day of the measurement comes with it:",
    "Testar a conexão em 5 segundos": "Test the connection in 5 seconds",
    "Rode o comando do seu cliente. O nome {name} precisa aparecer na lista.": "Run the command of your client. The name {name} has to be on the list.",
    "CAD e projeto 3D": "CAD and 3D design",
    "Saúde e exercícios": "Health and fitness",
    # --- the visits, for the owner, and the comparison of many -------------
    "A resposta pode estar errada. Confira.": "The answer may be wrong. Check it.",
    "Acharam algo": "Found something",
    "Agentes de IA": "AI agents",
    "Agora há pouco": "Just now",
    "Agora: {count} no site": "Now: {count} on the site",
    "Aparelhos": "Devices",
    "As estrelas de cada semana, na mesma escala, desde que todos existem.": "The stars of each week, on the same scale, since all of them exist.",
    "Buscaram, abriram ou compararam um projeto": "Searched, opened or compared a project",
    "Buscas": "Searches",
    "Chamadas à API e ao MCP, de {count} origens.": "Calls to the API and to the MCP server, from {count} places.",
    "Comparar {count} projetos": "Compare {count} projects",
    "Comparação de maturidade entre {names}.": "A comparison of maturity between {names}.",
    "Comparações": "Comparisons",
    "Contamos as visitas sem cookies e sem guardar o seu IP.": "We count visits without cookies and without keeping your IP address.",
    "De onde vieram": "Where they came from",
    "Entraram": "Came in",
    "Erros na tela das pessoas": "Errors on the screen of a reader",
    "Foram ao GitHub ou copiaram o plano": "Went to GitHub or copied the plan",
    "Funil": "Funnel",
    "Hoje": "Today",
    "Horário de Brasília. Robôs, quem pede para não ser contado e você ficam de fora. Uma pessoa é contada de novo a cada dia, porque nada fica guardado sobre ela.": "Brasília time. Robots, whoever asks not to be counted, and you are left out. A person is counted again each day, because nothing is kept about them.",
    "Incluir": "Add",
    "Incluir mais um": "Add one more",
    "Mande isto para quem conserta o site.": "Send this to whoever fixes the site.",
    "Ninguém ainda neste período.": "Nobody yet in this period.",
    "O que buscaram": "What they searched",
    "O que copiaram": "What they copied",
    "O que falta no catálogo.": "What the catalog lacks.",
    "Os mesmos números dos painéis, lado a lado. Em destaque, quem lidera cada linha. Não há nota final: o que pesa mais é escolha sua.": "The same numbers of the panels, side by side. The highlight is who leads each row. There is no final grade: what matters more is your choice.",
    "Países": "Countries",
    "Pediram e não temos": "Asked for, and we do not have it",
    "Pessoas": "People",
    "Pessoas por dia": "People per day",
    "Pessoas por hora": "People per hour",
    "Ponha ?via=nome no fim do link que você divulga e o nome aparece aqui.": "Put ?via=name at the end of the link you share, and the name shows up here.",
    "Projetos": "Projects",
    "Páginas": "Pages",
    "Respondemos e ninguém abriu": "We answered, and nobody opened it",
    "Tempo por visita": "Time per visit",
    "n/d quer dizer que o número não existe ou não foi medido, por exemplo quando o projeto não recebe pull requests.": "n/a means that the number does not exist or was not measured, for example when a project takes no pull requests.",
    "Visitas": "Visits",
    "abriram": "opened",
    "abriu a página: {what}": "opened the page: {what}",
    "abriu no GitHub: {what}": "opened on GitHub: {what}",
    "acharam": "found",
    "antes: 0": "before: 0",
    "antes: {old}": "before: {old}",
    "buscou: {what}": "searched: {what}",
    "celular": "phone",
    "comparou: {what}": "compared: {what}",
    "computador": "computer",
    "copiou: {what}": "copied: {what}",
    "direto ou desconhecido": "direct or unknown",
    "dono/projeto": "owner/project",
    "existe": "it exists",
    "foram ao GitHub": "went to GitHub",
    "fusão": "fusion",
    "hora": "time",
    "não existe": "not in the catalog",
    "pessoas": "people",
    "resposta": "answer",
    "usaram": "used it",
    "vezes": "times",
    "visitas": "visits",
    "vistos": "views",
    "viu o projeto: {what}": "saw the project: {what}",
    "viu um erro: {what}": "saw an error: {what}",
    "{count} dias": "{count} days",
    # --- the launch: lists, home, wall ------------------------------------
    "Alternativas": "Alternatives",
    "Rodapé": "Footer",
    "Sugerir um projeto": "Suggest a project",
    "Link copiado": "Link copied",
    "ver a prova": "see the proof",
    "Página não encontrada": "Page not found",
    "Este endereço não existe. Procure o que você precisa aqui:": "This address does not exist. Search for what you need here:",
    "1 projeto": "1 project",
    "{count} projetos": "{count} projects",
    "Marque dois projetos para comparar os números deles lado a lado.": "Mark two projects to compare their numbers side by side.",
    "Comparar {name}": "Compare {name}",
    "Não achou?": "Not what you need?",
    "Diga o que você precisa fazer, com as suas palavras.": "Say what you need to do, in your own words.",
    "Alternativa open source ao {name}": "Open source alternative to {name}",
    "{count} alternativas open source ao {name}": "{count} open source alternatives to {name}",
    "Projetos abertos que substituem o {name}, com licença, estrelas e atividade lidas do GitHub.":
        "Open projects that replace {name}, with the license, stars and activity read from GitHub.",
    "{count} que substituem {names}.": "{count} that replace {names}.",
    "{label}: projetos open source": "{label}: open source projects",
    "Alternativas open source, produto por produto": "Open source alternatives, product by product",
    "Escolha o produto que você usa hoje e veja os projetos abertos que fazem o mesmo trabalho.":
        "Pick the product you use today and see the open projects that do the same job.",
    "Substitua": "Replace",
    "Por categoria": "By category",
    "Use de dentro do seu agente de código": "Use it from your coding agent",
    "Antes de escrever do zero, o agente pergunta se já existe. Sem conta e sem chave.":
        "Before writing it from scratch, the agent asks if it already exists. No account, no key.",
    "Ligar no Claude Code": "Connect Claude Code",
    "Comando copiado": "Command copied",
    "Copiar o comando": "Copy the command",
    "Depois, peça": "Then ask",
    "Antes de escrever esta parte do zero, procure no repository.best um projeto aberto que já faça isso.":
        "Before you write this part from scratch, search repository.best for an open project that already does it.",
    "Outro agente? O endereço MCP é o mesmo. Há também a": "Another agent? The MCP address is the same. There is also the",
    "e o": "and",
    "<b>{projects}</b> projetos abertos no lugar de <b>{products}</b> produtos. Números lidos do GitHub em {date}.":
        "<b>{projects}</b> open projects in place of <b>{products}</b> products. Numbers read from GitHub on {date}.",
    "O que você quer deixar de pagar?": "What do you want to stop paying for?",
    "Ver todos os produtos": "See every product",
    "Diga o que você quer fazer. A resposta é uma de três: já existe um projeto, dois projetos juntos resolvem, ou ninguém fez ainda.":
        "Say what you want to do. You get one of three answers: a project already does it, two projects together do it, or nobody has built it yet.",
    "Abrir no GitHub": "Open on GitHub",
    "Comparar com outro": "Compare with another",
    "Outras opções": "Other options",
    "{project}: alternativa open source ao {product}": "{project}: open source alternative to {product}",
    "{project} substitui o {product}.": "{project} replaces {product}.",
    "último pedido em {date}": "last asked on {date}",
    "pedido 1 vez": "asked once",
    "pedido {count} vezes": "asked {count} times",
    # The other language of the site is not the same one on each side.
    "Pedidos em inglês": "Requests in Portuguese",
    "O que as pessoas procuraram e o catálogo não tem. O mais pedido fica no topo. Se você sabe fazer, comece por aqui.":
        "What people searched for and the catalog does not have. The most asked is at the top. If you know how to build it, start here.",
    # --- the frame -------------------------------------------------------
    "Pular para o conteúdo": "Skip to content",
    "Início": "Home",
    "Mural": "Wall",
    "Widget": "Widget",
    "llms.txt": "llms.txt",
    "repository.best: diretório de alternativas open source, com veredito de três modos.":
        "repository.best: a directory of open source alternatives, with a three-mode verdict.",
    "RSS do mural": "Wall RSS",
    "Widget para o seu site": "Widget for your site",
    "Buscar": "Search",
    "O que você procura": "What you are looking for",
    "Mural de buscas sem resposta": "Wall of unanswered searches",
    "Embutir o mural no meu site": "Embed the wall on my site",
    "Comparar": "Compare",
    # --- the home page ----------------------------------------------------
    "O open source que substitui o seu SaaS.":
        "The open source that replaces your SaaS.",
    "Categorias": "Categories",
    "O que o catálogo já cobre, e quanto de cada coisa.":
        "What the catalog already covers, and how much of each thing.",
    "%s repositórios": "%s repositories",
    "Como o diretório fecha o ciclo": "How the directory closes the loop",
    "Você procura": "You search",
    "A lacuna vira parede": "The gap goes on the wall",
    "Alguém vê a demanda": "Someone sees the demand",
    "Alguém constrói": "Someone builds",
    "Veredito do catálogo para “{query}”: {title}.":
        "Catalog verdict for “{query}”: {title}.",
    # --- the wall ---------------------------------------------------------
    "Nenhuma busca sem resposta ainda.": "No unanswered search yet.",
    "Assinar o RSS": "Subscribe to the RSS",
    "RSS do mural": "Wall RSS",
    # --- the repository page ---------------------------------------------
    "Ficha do repositório": "Repository card",
    "Categoria": "Category",
    "Substitui": "Replaces",
    "Estrelas": "Stars",
    "Licença": "License",
    "Último push": "Last push",
    "Tópicos": "Topics",
    "Código": "Code",
    "sem dado": "no data",
    "sem licença declarada": "no license declared",
    "stars": "stars",
    "estrelas": "stars",
    "repositórios": "repositories",
    "substitui {saas}": "replaces {saas}",
    "Comparar este repositório com outro": "Compare this repository with another",
    # --- the widget -------------------------------------------------------
    "Independência de tokens": "Token independence",
    "Modelo local": "Local model",
    "Máquina": "Machine",
    "Memória da GPU (GiB)": "GPU memory (GiB)",
    "Qual é a sua máquina?": "What is your machine?",
    "escolha a máquina": "choose the machine",
    "Ver o que roda aqui": "See what runs here",
    "Intenção: {intent}": "Intent: {intent}",
    "Máquina: {rig}": "Machine: {rig}",
    "VRAM: {vram} GiB": "VRAM: {vram} GiB",
    "Runtime": "Runtime",
    "VRAM pico": "Peak VRAM",
    "Desempenho": "Performance",
    "Qualidade": "Quality",
    "Evidência": "Evidence",
    "fonte: {source}": "source: {source}",
    "execução": "run",
    "execuções": "runs",
    "avaliação": "evaluation",
    "avaliações": "evaluations",
    "tok/s de decodificação": "tok/s of decoding",
    "tok/s de prefill": "tok/s of prefill",
    "semana": "week",
    "semanas": "weeks",
    "dia": "day",
    "dias": "days",
    "mês": "month",
    "meses": "months",
    "ano": "year",
    "anos": "years",
    "contribuidor": "contributor",
    "contribuidores": "contributors",
    "pull requests": "pull requests",
    "abertos": "open",
    "mesclados": "merged",
    "fechados": "closed",
    "Issues abertas": "Open issues",
    "Releases": "Releases",
    "Commits": "Commits",
    "Forks": "Forks",
    "Observadores": "Watchers",
    "Contribuidores": "Contributors",
    "PRs abertos": "Open PRs",
    "PRs fechados": "Closed PRs",
    # --- errors -----------------------------------------------------------
    "Busca sem pergunta": "Search without a question",
    "A busca precisa de uma pergunta: escreva o que você procura.":
        "The search needs a question: write what you are looking for.",
    "Repositório não encontrado": "Repository not found",
    "O catálogo não tem {name}.": "The catalog does not have {name}.",
    "Comparar dois repositórios": "Compare two repositories",
    "Não existe": "Does not exist",
    "Existe": "It exists",
    "Fusão": "Fusion",
    "Nenhum candidato para esta busca": "No candidate for this search",
    "Candidatos ranqueados": "Ranked candidates",
    "Nenhum repositório do catálogo coincide com essa busca. A lista de "
    "candidatos está vazia de propósito: um repositório que não casa com "
    "nenhum termo da pergunta não é um candidato.":
        "No repository in the catalog matches this search. The list of "
        "candidates is empty on purpose: a repository that matches none of "
        "the terms of the question is not a candidate.",
    "Nenhum deles cobre a busca inteira. Estes são os mais próximos, e "
    "nenhum chega perto o bastante:":
        "None of them covers the whole search. These are the closest, and "
        "none gets close enough:",
    "Nenhum candidato ranqueado.": "No ranked candidate.",
    "Com uma lista de candidatos você compara a maturidade de dois "
    "projetos lado a lado, com os mesmos números do painel.":
        "With a list of candidates you compare the maturity of two projects "
        "side by side, with the same numbers as the panel.",
    "Marque dois candidatos para comparar a maturidade deles lado a lado.":
        "Mark two candidates to compare their maturity side by side.",
    "Comparar os marcados": "Compare the marked ones",
    # --- the pages, phrase by phrase --------------------------------------
    "Compartilhar": "Share",
    "Copiar link": "Copy link",
    "E-mail": "Email",
    "Link copiado": "Link copied",
    # --- the pre-fusions ---------------------------------------------------
    "Pré-fusões":
        "Pre-fusions",
    "Pré-fusões com este projeto":
        "Pre-fusions with this project",
    "Use pronto":
        "Use it as it is",
    "Use e complete":
        "Use it and add what is missing",
    "Vale juntar":
        "Worth joining",
    "Vale criar do zero":
        "Worth building from zero",
    "Estudado em {date}":
        "Studied on {date}",
    "Estudado em {date}. Projetos mudam: confira o que decide antes de começar.":
        "Studied on {date}. Projects change: check what decides before you start.",
    "Projeto {n}":
        "Project {n}",
    "O que você quer ter":
        "What you want to have",
    "Escrever o pedido":
        "Write the request",
    "Nenhuma pré-fusão ainda.":
        "No pre-fusion yet.",
    "Antes de escrever código: vale usar um projeto pronto, completar um, juntar dois ou começar do zero?":
        "Before you write code: use a project as it is, complete one, join two or start from zero?",
    "Cada estudo lista o que é bom e o que é ruim em cada projeto, com o link de onde foi lido. Os números vêm do catálogo.":
        "Each study lists what is good and what is bad about each project, with a link to where it was read. The numbers come from the catalog.",
    "Estude o seu caso":
        "Study your case",
    "O site escreve o pedido com os números que já tem. O seu agente faz só a pesquisa que falta.":
        "The site writes the request with the numbers it already has. Your agent does only the research that is missing.",
    "Pré-fusões: estudar antes de construir - repository.best":
        "Pre-fusions: study before you build - repository.best",
    "Estudos que dizem se vale usar um projeto pronto, completar, juntar ou começar do zero.":
        "Studies that say whether to use a project as it is, complete it, join two or start from zero.",
    "Estude o seu caso - repository.best":
        "Study your case - repository.best",
    "Escreva o que você quer e dois projetos do catálogo.":
        "Write what you want and two projects of the catalog.",
    "Parte de quem mais contribui":
        "Share of the top contributor",
    "Commits em 4 semanas":
        "Commits in 4 weeks",
    "Última versão":
        "Last release",
    "Licenças":
        "Licenses",
    "Os números":
        "The numbers",
    "A favor e contra":
        "For and against",
    "A favor":
        "For",
    "Contra":
        "Against",
    "O teste mais barato":
        "The cheapest test",
    "Refazer este estudo":
        "Redo this study",
    "licença":
        "license",
    "parte de quem mais contribui":
        "share of the top contributor",
    "commits em 4 semanas":
        "commits in 4 weeks",
    "última versão":
        "last release",
    "medido em":
        "measured on",
    "Não escreva código. Quero decidir antes de construir isto: “{question}”.":
        "Do not write code. I want to decide before I build this: “{question}”.",
    "Projetos para estudar:":
        "Projects to study:",
    "Já medido, não procure de novo: {facts}.":
        "Already measured, do not look it up again: {facts}.",
    "Leia só isto, nesta ordem, e pare quando tiver a resposta:":
        "Read only this, in this order, and stop when you have the answer:",
    "1. O README e a licença de cada projeto.":
        "1. The README and the license of each project.",
    "2. As issues abertas sobre o que eu pedi: no máximo 5 por projeto.":
        "2. The open issues about what I asked for: 5 per project at most.",
    "3. As notas da última versão.":
        "3. The notes of the last release.",
    "Responda com:":
        "Answer with:",
    "- O veredito, um só: usar um pronto, usar um e completar, juntar, ou criar do zero. Prefira o que dá menos trabalho.":
        "- One verdict: use one as it is, use one and add what is missing, join them, or build from zero. Prefer the one with less work.",
    "- De 2 a 10 pontos a favor e contra de cada projeto, cada um com o link de onde você leu.":
        "- From 2 to 10 points for and against each project, each with the link where you read it.",
    "- O que as licenças permitem se eu quiser vender.":
        "- What the licenses allow if I want to sell it.",
    "- O teste mais barato que derruba ou confirma o veredito.":
        "- The cheapest test that breaks or confirms the verdict.",
    "- O que você não conseguiu verificar. Não invente.":
        "- What you could not verify. Do not invent.",
    "Para publicar o estudo: https://github.com/carl0sfelipe/repository.best, pasta data/contrib/prefusions. O formato está no AGENTS.md.":
        "To publish the study: https://github.com/carl0sfelipe/repository.best, folder data/contrib/prefusions. The format is in AGENTS.md.",
    "Estudos prontos que dizem se vale usar, completar, juntar ou criar do zero.":
        "Studies that already say whether to use, complete, join or build from zero.",
    "Fusões": "Fusions",
    "repository.best: o Mural de Buscas sem Resposta":
        "repository.best: the Wall of Unanswered Searches",
    "O diretório responde por": "The directory answers by",
    "intenção": "intent",
    ", não por nome de produto: você diz o que quer fazer, e ele diz se já existe uma alternativa open source, se existem duas que juntas dão conta, ou se não existe, e nesse caso registra a demanda.":
        ", not by product name: you say what you want to do, and it tells you whether an open source alternative already exists, whether two of them together do the job, or whether there is none yet, and in that case it records the demand.",
    "A demanda que não tem resposta não morre na busca: ela vira página pública, e é isso que traz gente de volta.":
        "A search without an answer does not end there: it becomes a public page, and that is what brings people back.",
    "Uma busca por intenção, em português ou inglês, com o veredito de três modos.":
        "A search by intent, in Portuguese or English, with one of three verdicts.",
    "Se o catálogo não cobre, a demanda entra no Mural de Buscas sem Resposta, com data e contagem.":
        "If the catalog does not cover it, the search goes on the Wall of Unanswered Searches, with a date and a count.",
    "Você compartilha, embute o mural no seu site ou assina o RSS. A demanda viaja.":
        "You share it, embed the wall on your site or subscribe to the RSS. The demand travels.",
    "Com a demanda na frente, a alternativa que falta passa a ter dono, e entra no catálogo.":
        "With the demand in plain sight, the missing alternative finds an owner, and joins the catalog.",
    "As buscas que o catálogo não cobriu. Cada linha é uma demanda registrada, e a forma mais rápida de criar um produto novo.":
        "The searches the catalog did not cover. Each line is a recorded demand, and the fastest way to find a new product to build.",
    "repository.best: alternativas open source a produtos SaaS":
        "repository.best: open source alternatives to SaaS products",
    "Diretório de alternativas open source a produtos SaaS, com busca por intenção e veredito de três modos: existe, fusão ou não existe.":
        "A directory of open source alternatives to SaaS products. Search by intent and get one of three answers: it exists, two projects together do it, or nothing does yet.",
    "ex.: alternativa ao Datadog para logs": "e.g. alternative to Datadog for logs",
    "alternativa ao Datadog para logs": "alternative to Datadog for logs",
    "survey que manda o resultado para a minha mailing list":
        "survey that sends the results to my mailing list",
    "self hosted paas para times pequenos": "self hosted paas for small teams",
    "loom alternative for screen recording": "loom alternative for screen recording",
    "alternativa ao Notion para documentação de time":
        "alternative to Notion for team documentation",
    "{commits_per_year} commits/ano": "{commits_per_year} commits/year",
    "{contributors} contribuidores": "{contributors} contributors",
    "marque para comparar": "select to compare",
    "{stars} estrelas": "{stars} stars",
    "{stars_text} estrelas": "{stars_text} stars",
    "responde à busca.": "answers this search.",
    "Nenhum repositório sozinho cobre a busca, mas":
        "No single repository covers this search, but",
    "e": "and",
    "juntos cobrem.": "cover it together.",
    "O catálogo não cobre essa busca. A demanda foi registrada no mural, e a lacuna está aberta para quem quiser construir a alternativa que falta.":
        "The catalog does not cover this search. The demand was recorded on the wall, and the gap is open to anyone who wants to build the missing alternative.",
    "Procurei “{query}” no repository.best e o catálogo open source não cobre essa busca. A demanda está aberta.":
        "I searched for “{query}” on repository.best and the open source catalog does not cover it. The demand is open.",
    "No repository.best: “{query}”: {lower}.": "On repository.best: “{query}”: {lower}.",
    "Esta lacuna pode virar produto": "This gap could become a product",
    "A demanda que você acabou de registrar é pública.":
        "The demand you just recorded is public.",
    "Compartilhe com quem pode construir": "Share it with someone who can build it",
    "Ver o mural completo": "See the full wall",
    "Embutir o mural no seu site": "Embed the wall on your site",
    "Captura de tela": "Screen capture",
    "Finanças": "Finance",
    "Produtividade": "Productivity",
    "Redes sociais": "Social media",
    # The answer to a request, and how to start.
    "tirar print da tela":
        "take a screenshot",
    "transcrever áudio de reuniões":
        "transcribe meeting recordings",
    "remover o fundo de uma foto":
        "remove the background of a photo",
    "controlar minhas finanças":
        "track my personal finances",
    "O que você quer fazer?":
        "What do you want to do?",
    "ex.: gerar vídeo com IA e postar no YouTube":
        "e.g. make a video with AI and post it on YouTube",
    "Quem pediu já sai com o plano pronto: uma gambiarra só para si ou um projeto novo para todo mundo.":
        "Whoever asked leaves with the plan in hand: a quick fix just for them or a new project for everyone.",
    "Cole no Claude Code, no Codex, no Cursor ou em outro agente de código.":
        "Paste it into Claude Code, Codex, Cursor or another coding agent.",
    "Me ajude a instalar e usar um projeto pronto para isto: “{query}”.":
        "Help me install and use an existing project for this: “{query}”.",
    "ou":
        "or",
    "O que já existe em código aberto:":
        "What already exists as open source:",
    "Regras:":
        "Rules:",
    "O que falta. Procure no GitHub antes de escrever do zero:":
        "What is missing. Search GitHub before writing it from scratch:",
    "Passos sugeridos:":
        "Suggested steps:",
    "Está pronto quando:":
        "It is done when:",
    "- É para eu usar no meu computador. Não crie repositório, conta nem site.":
        "- It is for me, on my own computer. Do not create a repository, an account or a website.",
    "- Use o que já está pronto e ligue as partes com um script curto.":
        "- Use what already exists and join the parts with a short script.",
    "- Antes de instalar, diga o que vai instalar e se algo custa dinheiro.":
        "- Before installing, tell me what you will install and whether anything costs money.",
    "- Comece pelo menor teste que prova que funciona e me mostre o resultado.":
        "- Start with the smallest test that proves it works and show me the result.",
    "- No fim, explique em três linhas como eu uso de novo.":
        "- At the end, explain in three lines how I use it again.",
    "- Nunca peça minhas senhas na conversa nem coloque chaves no código: diga onde eu devo guardá-las.":
        "- Never ask for my passwords in the chat or put keys in the code: tell me where to keep them.",
    "Quer usar agora?":
        "Want to use it now?",
    "Este texto pede para um agente de código instalar o projeto e fazer o primeiro teste com você.":
        "This text asks a coding agent to install the project and run the first test with you.",
    "Copiar o pedido":
        "Copy the request",
    "Texto copiado":
        "Text copied",
    "Ver o texto antes":
        "Read the text first",
    "O link mostra a mesma resposta para qualquer pessoa.":
        "The link shows the same answer to anyone.",
    "sugerido":
        "suggested",
    "Só para mim":
        "Just for me",
    "Uma gambiarra boa: junta o que já existe no seu computador, sem criar projeto nem repositório.":
        "A good quick fix: it joins what already exists on your computer, without a new project or repository.",
    "Quero resolver isto só para mim, do jeito mais simples: “{query}”.":
        "I want to solve this just for me, in the simplest way: “{query}”.",
    "Copiar o plano":
        "Copy the plan",
    "Um projeto para todo mundo":
        "A project for everyone",
    "Se mais gente precisa disso, comece o projeto que falta. São três passos:":
        "If more people need this, start the project that is missing. It takes three steps:",
    "Quero começar um projeto de código aberto que faça isto: “{query}”.":
        "I want to start an open source project that does this: “{query}”.",
    "- Antes de programar, me mostre o plano em até dez linhas e pergunte o que estiver em dúvida.":
        "- Before coding, show me the plan in ten lines at most and ask about anything unclear.",
    "- Primeira versão: um único caminho que funciona do começo ao fim. Diga o que ficou de fora.":
        "- First version: one path that works from start to finish. Say what was left out.",
    "- Use os projetos acima como peças. Não copie código sem conferir a licença.":
        "- Use the projects above as parts. Do not copy code without checking its licence.",
    "- Escreva um README com o problema, a instalação e um exemplo real, um arquivo LICENSE e testes do caminho principal.":
        "- Write a README with the problem, the installation and a real example, a LICENSE file, and tests for the main path.",
    "Copiar o plano do projeto":
        "Copy the project plan",
    "Criar o repositório no GitHub":
        "Create the repository on GitHub",
    "Avisar no mural que é você":
        "Tell the wall it is you",
    "Comece agora":
        "Start now",
    "Não existe no catálogo":
        "Not in the catalog",
    "Nenhum projeto do catálogo faz isso. Veja o que há no GitHub ou comece você mesmo, aqui embaixo.":
        "No project in the catalog does this. See what is on GitHub or start it yourself, right below.",
    "Não existe pronto":
        "Not ready-made",
    "Uma parte já existe e outra falta. Dá para começar daqui.":
        "One part exists and another is missing. You can start from here.",
    "Cada parte já tem um projeto aberto. Falta só ligar uma na outra.":
        "Each part already has an open project. They only need to be joined.",
    "Isso não é um pedido de software":
        "This is not a request for software",
    "falta":
        "missing",
    "Procurar no GitHub":
        "Search GitHub",
    "O que o seu pedido precisa":
        "What your request needs",
    "Os pedidos sem resposta ficam no mural público. Quem vê pode construir.":
        "Requests without an answer go to the public wall. Whoever sees them can build.",
    "Ver os projetos mais próximos":
        "See the closest projects",
    "Começar":
        "Start",
    "Responda, corrija ou conte mais":
        "Answer, correct or add something",
    "Enviar":
        "Send",
    "Quem responde é a IA do llms.surf, que usa um provedor externo. Não escreva senhas nem dados pessoais.":
        "The llms.surf AI answers here, using an external provider. Do not write passwords or personal data.",
    "Quando o catálogo não sabe responder, a IA do llms.surf lê o seu pedido, usando um provedor externo.":
        "When the catalog has no answer, the llms.surf AI reads your request, using an external provider.",
    "patrocinado pelo llms.surf":
        "sponsored by llms.surf",
    "Ainda não achamos isso pronto. Seja o mantenedor da primeira versão.":
        "We have not found this ready-made. Be the maintainer of the first version.",
    "A fábrica de software do llms.surf escreve a primeira versão, o projeto fica na sua conta do GitHub, e os tokens são por nossa conta.":
        "The llms.surf software factory writes the first version, the project lives in your GitHub account, and the tokens are on us.",
    "Criar a primeira versão de graça":
        "Create the first version for free",
    "Você já usou a sua primeira versão patrocinada dos últimos 30 dias.":
        "You already used your sponsored first version of the last 30 days.",
    "Foram tentativas demais hoje. Tente de novo amanhã.":
        "Too many attempts today. Try again tomorrow.",
    'O patrocínio de hoje acabou. Ele volta às 21h, no horário de Brasília.':
        "Today's sponsorship is over. It is back at midnight UTC.",
    "Há outros projetos sendo escritos agora. Tente de novo em alguns minutos.":
        "Other projects are being written now. Try again in a few minutes.",
    "Para evitar abuso, a sua conta do GitHub precisa ter pelo menos 30 dias.":
        "To prevent abuse, your GitHub account must be at least 30 days old.",
    "Você entrou no GitHub com outra conta. Use a mesma conta que pediu o projeto.":
        "You signed in to GitHub with another account. Use the one that asked for the project.",
    "O GitHub não criou o repositório. O projeto continua guardado: tente de novo ou baixe o arquivo.":
        "GitHub did not create the repository. Your project is still here: try again or download it.",
    "A entrada pelo GitHub não terminou. Tente de novo.":
        "The GitHub sign-in did not finish. Try again.",
    "Já existe um projeto pronto para isso, então não faz sentido criar outro.":
        "A project already does this, so there is no point in making another.",
    "Não deu certo agora. Tente de novo.":
        "It did not work this time. Try again.",
    "Você entrou como {login}.":
        "You are signed in as {login}.",
    "Guardamos o seu nome do GitHub e os projetos que você criou aqui.":
        "We keep your GitHub name and the projects you created here.",
    "Apagar mesmo? O que já está no seu GitHub continua lá.":
        "Delete for real? What is already on your GitHub stays there.",
    "Sair e apagar os meus dados":
        "Sign out and delete my data",
    "a parte que falta":
        "the missing part",
    "Entrar com o GitHub":
        "Sign in with GitHub",
    "Entrar só lê o seu perfil público. Ainda não tem conta? O GitHub cria uma de graça no mesmo caminho, mas ela precisa ter 30 dias para usar o patrocínio.":
        "Signing in only reads your public profile. No account yet? GitHub makes one for free along the way, but it must be 30 days old to use the sponsorship.",
    "Voltar e copiar o plano para fazer com o seu agente":
        "Go back and copy the plan to do it with your own agent",
    "Quer dar algum detalhe? (opcional)":
        "Any detail to add? (optional)",
    "Exemplo: uso Windows, e o resumo deve chegar às 18h.":
        "Example: I use Windows, and the summary should arrive at 6 pm.",
    "A fábrica do llms.surf usa um provedor externo de IA, que recebe o pedido e os detalhes. Não escreva senhas nem dados pessoais.":
        "The llms.surf factory uses an external AI provider, which receives the request and the details. Do not write passwords or personal data.",
    "Criar a minha primeira versão":
        "Create my first version",
    "Seus projetos":
        "Your projects",
    "Seja o mantenedor da primeira versão":
        "Be the maintainer of the first version",
    "O que você recebe":
        "What you get",
    "Um projeto de código aberto com um caminho que vai do começo ao fim, instruções e testes.":
        "An open source project with one path from start to end, instructions and tests.",
    "O repositório na sua conta do GitHub. Você manda nele.":
        "The repository in your GitHub account. You are in charge.",
    "Os tokens por conta do llms.surf: uma primeira versão por pessoa a cada 30 dias.":
        "The tokens on llms.surf: one first version per person every 30 days.",
    "É uma primeira versão escrita por IA. Ninguém executa o código antes de entregar, então leia e teste antes de confiar nela. A licença é MIT.":
        "It is a first version written by AI. Nobody runs the code before delivery, so read it and test it before you trust it. The licence is MIT.",
    "O que ele vai juntar":
        "What it will join",
    "Primeira versão patrocinada - repository.best":
        "Sponsored first version - repository.best",
    "Tentar de novo":
        "Try again",
    "Fazendo o plano":
        "Making the plan",
    "Escrevendo os arquivos":
        "Writing the files",
    "Revisando o que escreveu":
        "Reviewing what it wrote",
    "Escrevendo a sua primeira versão":
        "Writing your first version",
    "Leva alguns minutos. Você pode fechar esta página e voltar depois: o endereço é o mesmo.":
        "It takes a few minutes. You can close this page and come back later at the same address.",
    "Este projeto não vai ser criado":
        "This project will not be created",
    "O seu patrocínio continua disponível para outra ideia.":
        "Your sponsorship is still there for another idea.",
    "A primeira versão não ficou boa":
        "The first version was not good enough",
    "O que a IA escreveu não passou na nossa conferência, então não vamos entregar. O seu patrocínio não foi gasto.":
        "What the AI wrote did not pass our check, so we will not deliver it. Your sponsorship was not used.",
    "Baixar os arquivos":
        "Download the files",
    "Está no ar, e é seu":
        "It is live, and it is yours",
    "Abrir o meu repositório":
        "Open my repository",
    "Já devolvemos ao GitHub a permissão que você deu.":
        "We already gave the permission back to GitHub.",
    "Pronto. Agora leve para o seu GitHub":
        "Ready. Now take it to your GitHub",
    "Criar o repositório na minha conta":
        "Create the repository in my account",
    "O GitHub vai pedir permissão para os seus repositórios públicos, porque não existe uma menor para isso. Usamos uma vez, para criar este, e devolvemos na hora. Se preferir não dar, baixe os arquivos.":
        "GitHub will ask for access to your public repositories, because there is no smaller permission for this. We use it once, to create this one, and give it back at once. If you would rather not, download the files.",
    "Escrito por IA e ainda não executado por ninguém. Siga o README, rode os testes e só depois confie nele.":
        "Written by AI and not run by anyone yet. Follow the README, run the tests, and only then trust it.",
    "Leia antes":
        "Read it first",
    "Sua primeira versão - repository.best":
        "Your first version - repository.best",
    "Não foi desta vez":
        "Not this time",
    "Para melhorar a nossa biblioteca aberta de receitas, guardamos o pedido, o plano e os erros que a conferência achou, sem o seu nome e sem os detalhes que você escreveu. Uma pessoa revisa antes de publicar. Se você apagar os seus dados, isso some também.":
        "To improve our open library of specs, we keep the request, the plan and the mistakes the check found, without your name and without the details you wrote. A person reviews it before anything is published. If you delete your data, this goes too.",
    "Entendi assim:":
        "How I understood it:",
    "Não consegui pensar melhor agora. A resposta abaixo continua valendo.":
        "I could not think it through right now. The answer below still stands.",
    "Lendo o seu pedido com mais calma…":
        "Reading your request more carefully…",
    "Alguém já começou:":
        "Somebody already started:",
    "Veja se dá para ajudar antes de criar outro.":
        "See if you can help before creating another one.",
    "Assinar por RSS": "Subscribe by RSS",
    "Leve esta busca com você": "Take this search with you",
    "O veredito é público e o link é o mesmo para qualquer pessoa. Compartilhar a busca traz mais gente para o catálogo, e mais buscas.":
        "The verdict is public and the link is the same for everyone. Sharing the search brings more people to the catalog, and more searches.",
    "buscar de novo: {query}": "search again: {query}",
    "Limiar usado: {threshold}.": "Threshold used: {threshold}.",
    "Busca: {query} - repository.best": "Search: {query} - repository.best",
    "Veredito do catálogo para “{query}”: {lower}.":
        "Catalog verdict for “{query}”: {lower}.",
    "Commits por semana nas últimas {count} semanas":
        "Commits per week over the last {count} weeks",
    "pico de {peak} commits numa semana": "peak of {peak} commits in a week",
    "{value} commits": "{value} commits",
    "mais antigo": "oldest",
    "mais recente": "latest",
    "Pull requests mesclados por mês nos últimos {count} meses":
        "Pull requests merged per month over the last {count} months",
    "{value} PRs mesclados em {month}": "{value} PRs merged in {month}",
    "Tempo mediano até o merge, por mês": "Median time to merge, by month",
    "mediana de {label} em {month}": "median of {label} in {month}",
    "medida numa amostra de {sample_size} PRs":
        "measured on a sample of {sample_size} PRs",
    "Comparação de duas séries": "Comparison of two series",
    "Concentração do trabalho: {share_label}% de {who}":
        "Concentration of the work: {share_label}% by {who}",
    "os outros: {others_label}%": "everyone else: {others_label}%",
    "participação no total de commits": "share of all commits",
    "o maior contribuidor": "the top contributor",
    "abertos hoje": "open today",
    "mesclados por mês": "merged per month",
    "Pull requests abertos hoje contra pull requests mesclados por mês":
        "Pull requests open today against pull requests merged per month",
    "Verificações do OpenSSF Scorecard": "OpenSSF Scorecard checks",
    "{name}: o OpenSSF não conseguiu avaliar esta verificação":
        "{name}: OpenSSF could not evaluate this check",
    "{name}: {value} de 10. {reason}": "{name}: {value} out of 10. {reason}",
    "0 = a prática não existe · 10 = a prática existe e é verificada":
        "0 = the practice is absent · 10 = the practice is in place and verified",
    "Curva de estrelas do repositório": "Star curve of the repository",
    "{value} estrelas em {label}": "{value} stars on {label}",
    "Estrelas por semana": "Stars per week",
    "Todos": "All",
    "Ritmo do código": "Code activity",
    "Commits por semana": "Commits per week",
    "As {weeks} últimas semanas, em commits por semana. As quatro últimas estão destacadas: são o período comparado com as quatro anteriores.":
        "The last {weeks} weeks, in commits per week. The last four are highlighted: they are compared with the four before them.",
    "PRs mesclados": "Merged PRs",
    "Pull requests mesclados por mês": "Pull requests merged per month",
    "O que a API de busca do GitHub conta como mesclado, mês a mês. O mês em andamento aparece em amarelo: ele ainda não acabou.":
        "What the GitHub search API counts as merged, month by month. The current month is in yellow: it is not over yet.",
    "Nos meses fechados com mais de {page_size} PRs mesclados ({months} {deles}), a mediana foi medida numa amostra: a API de busca devolve no máximo {page_size2} pull requests por consulta, e o diretório mede os {page_size3} criados mais recentemente dentro do mês. São os pontos vazados do gráfico.":
        "In the full months with more than {page_size} merged PRs ({months} {deles}), the median was measured on a sample: the search API returns at most {page_size2} pull requests per query, and the directory measures the {page_size3} most recently created in the month. They are the hollow points of the chart.",
    "dele": "of them",
    "deles": "of them",
    "Tempo até o merge": "Time to merge",
    "A mediana das horas entre abrir e mesclar um pull request, mês a mês. O volume diz quanto código andou; isto diz quanto o projeto responde a quem contribui. O mês em andamento fica de fora: só tem os PRs já mesclados, que são os rápidos.":
        "The median hours between opening and merging a pull request, month by month. Volume says how much code moved; this says how responsive the project is to contributors. The current month is left out: it only has the PRs merged so far, which are the fast ones.",
    "Concentração": "Concentration",
    "Concentração do trabalho": "Concentration of the work",
    "A fatia do maior contribuidor no total de commits. É a pergunta de quem vai adotar a ferramenta: se essa pessoa sair, o projeto para?":
        "The top contributor's share of all commits. It is the question to ask before adopting a tool: if this person leaves, does the project stop?",
    "Fila de pull requests": "Pull request queue",
    "A fila e o ritmo": "The queue and the pace",
    "Quantos pull requests esperam revisão hoje e quantos o projeto mescla em um mês. As duas barras são a mesma coisa em unidades diferentes: o tempo.":
        "How many pull requests are waiting for review today, and how many the project merges in a month. Together, the two bars tell how long the queue takes to clear.",
    "As verificações do OpenSSF Scorecard, a varredura semanal que mede a higiene do repositório: proteção do branch, revisão de código, releases assinadas, dependências fixadas.":
        "The checks of the OpenSSF Scorecard, the weekly scan that measures repository hygiene: branch protection, code review, signed releases, pinned dependencies.",
    "Resultado de {date_label}.": "Result of {date_label}.",
    "Governança": "Governance",
    "Governança e segurança": "Governance and security",
    "A varredura semanal do OpenSSF Scorecard mede a higiene do repositório: proteção do branch, revisão de código, releases assinadas, dependências fixadas.":
        "The weekly OpenSSF Scorecard scan measures repository hygiene: branch protection, code review, signed releases, pinned dependencies.",
    "O GitHub dá {health}% de saúde a este projeto.":
        "GitHub gives this project a community health score of {health}%.",
    "Licença: {license}.": "License: {license}.",
    "{rulesets_active} de {rulesets} regras de proteção ativas.":
        "{rulesets_active} of {rulesets} protection rules active.",
    "Saúde do projeto": "Project health",
    "A saúde do projeto": "The health of the project",
    "Os arquivos que o projeto mantém e as regras que ele mesmo criou para proteger o branch principal. É a pergunta de quem quer contribuir: aqui se acha como entrar?":
        "The files the project keeps and the rules it set to protect its main branch. It is the question of anyone who wants to contribute: can I find my way in?",
    "Curva de estrelas": "Star curve",
    "Estrelas agora: {stars}.": "Stars now: {stars}.",
    "Maturidade do projeto": "Project maturity",
    "Pulso": "Pulse",
    "Cada indicador traz o período que ele compara. Nenhum deles é uma nota composta: o número e a comparação são a informação.":
        "Each indicator states the period it compares. None of them is a composite score: the number and the comparison are the information.",
    "Fonte: API do GitHub, coletada em {collected_label}. Todo número acima é o que a API respondeu; o que ela não respondeu não aparece.":
        "Source: GitHub API, collected on {collected_label}. Every number above is what the API answered; what it did not answer is not shown.",
    "O pool ainda não mediu esta máquina.": "The pool has not measured this machine yet.",
    "A ausência de número aqui não é um veredito: é uma lacuna. A resposta existe, e a forma de ela aparecer é medindo.":
        "No number here is not a verdict: it is a gap. The answer exists, and measuring is how it shows up.",
    "Meça e publique.": "Measure and publish.",
    "O probe do bestmodel detecta a máquina, roda o modelo e assina o que mediu: o número que entra no pool é o número que ele leu.":
        "The bestmodel probe detects the machine, runs the model and signs what it measured: the number that joins the pool is the number it read.",
    "Ou publique um número que você viu.": "Or publish a number you saw.",
    "A página de captura guarda a origem, e a comunidade pesa o que foi declarado.":
        "The capture page keeps the source, and the community weighs what was declared.",
    "A lista completa das máquinas que o pool mediu está em":
        "The full list of machines the pool has measured is at",
    "A resposta vem da API pública do bestmodel (contrato":
        "The answer comes from the public bestmodel API (contract",
    "): modelo, memória de pico, velocidade e nível de confiança, como a fonte os mediu para a máquina que você escolheu.":
        "): model, peak memory, speed and confidence level, as the source measured them for the machine you chose.",
    "A API do bestmodel não tem medição para esta máquina: sem dado, e nenhum número é inventado aqui.":
        "The bestmodel API has no measurement for this machine: no data, and no number is made up here.",
    "Nível de confiança declarado do conjunto:": "Declared confidence level of the set:",
    "Instantâneo da fonte:": "Source snapshot:",
    "Intenção: {intent} · Máquina: {dado} · VRAM: {dado2} GiB":
        "Intent: {intent} · Machine: {dado} · VRAM: {dado2} GiB",
    "Fonte: API pública do bestmodel, contrato": "Source: public bestmodel API, contract",
    ". Todo número abaixo vem da resposta da fonte, com o nível de confiança que ela declarou.":
        ". Every number below comes from the source's answer, with the confidence level it declared.",
    "{full_name} no repository.best: a alternativa open source que responde a esta busca.":
        "{full_name} on repository.best: the open source alternative that answers this search.",
    "substitui {saas_replaced}": "replaces {saas_replaced}",
    "Comparar com": "Compare with",
    "escolha um repositório…": "choose a repository…",
    "Escolha dois repositórios do catálogo. A comparação põe lado a lado os mesmos números do painel de maturidade, e as curvas, na mesma escala.":
        "Choose two repositories from the catalog. The comparison puts the numbers of the maturity panel side by side, and the curves, on the same scale.",
    "Primeiro repositório": "First repository",
    "escolha…": "choose…",
    "Segundo repositório": "Second repository",
    "Comparar dois repositórios - repository.best":
        "Compare two repositories - repository.best",
    "Comparação de maturidade entre dois repositórios open source: números de desenvolvimento e curvas lado a lado.":
        "Maturity comparison of two open source repositories: development numbers and curves side by side.",
    "As 52 últimas semanas de cada projeto, na mesma escala. A linha de cima é o primeiro repositório; a de baixo, o segundo.":
        "The last 52 weeks of each project, on the same scale. The colors are those of the legend.",
    "Quantos pull requests entraram em cada mês, nos dois projetos, na mesma escala.":
        "How many pull requests were merged each month in the two projects, on the same scale.",
    "Tempo mediano até o merge": "Median time to merge",
    "As horas entre abrir e mesclar um pull request, mês a mês, nos dois projetos. A linha mais baixa é a que responde mais rápido a quem contribui.":
        "The hours between opening and merging a pull request, month by month, in the two projects. The lower line is the one that answers contributors faster.",
    "As estrelas de cada semana nos dois projetos, na mesma escala. A fonte é a API de histórico de estrelas do GitHub, a mesma que o star-history.com lê.":
        "The stars of each week in the two projects, on the same scale. The source is the GitHub star history API, the same one star-history.com reads.",
    "Trocar de lugar": "Swap sides",
    "Os mesmos números dos painéis, lado a lado. A coluna em destaque é a que lidera cada linha, e, nas linhas de tempo, a que é melhor: uma fila curta e um merge rápido valem mais do que um número grande.":
        "The same numbers as the panels, side by side. The highlighted column leads each row, and in the rows about time, the better one: a short queue and a fast merge are worth more than a big number.",
    "Número a número": "Number by number",
    "Métrica": "Metric",
    "Diferença": "Difference",
    "A diferença é a razão entre o maior e o menor. Nas linhas de tempo, o destaque é de quem tem menos: a fila curta e o merge rápido.":
        "The difference is the ratio of the larger to the smaller. In the rows about time, the highlight goes to the lower one: the short queue and the fast merge.",
    "Curvas lado a lado": "Curves side by side",
    "{name_a} contra {name_b} - repository.best": "{name_a} vs {name_b} - repository.best",
    "Comparação de maturidade entre {name_a} e {name_b}: números de desenvolvimento e curvas lado a lado.":
        "Maturity comparison of {name_a} and {name_b}: development numbers and curves side by side.",
    "Falta a coleta de maturidade de {names}. A comparação usa os mesmos números medidos do painel.":
        "The maturity numbers of {names} have not been collected yet. The comparison uses the same measured numbers as the panel.",
    "Voltar para a página inicial": "Back to the home page",
    "primeira vez {first_seen} · última vez {last_seen}":
        "first seen {first_seen} · last seen {last_seen}",
    "{occurrences}× pedido": "searched {occurrences}×",
    "O que o catálogo ainda não cobre. A demanda mais repetida fica no topo: é ela que diz o que o diretório ainda não tem, e o que dá para construir.":
        "What the catalog does not cover yet. The most repeated demand is at the top: it says what the directory is missing, and what could be built.",
    "Espalhe o mural": "Spread the wall",
    "O mural é público e cresce com o uso. Três caminhos para levar a demanda para mais gente:":
        "The wall is public and grows with use. Three ways to bring the demand to more people:",
    "Mural de buscas sem resposta - repository.best":
        "Wall of unanswered searches - repository.best",
    "As buscas que o catálogo do repository.best não cobre: cada uma é uma demanda registrada, aberta para quem quiser construir a alternativa open source que falta.":
        "The searches the repository.best catalog does not cover: each one is a recorded demand, open to anyone who wants to build the missing open source alternative.",
    "Widget do mural": "Wall widget",
    "Um iframe e nada mais. Quem embute o mural traz gente para o diretório, e o mural mostra a demanda que essa pessoa não achou. É o começo do ciclo.":
        "One iframe and nothing else. Embedding the wall brings people to the directory, and the wall shows what others searched for and did not find. It is the start of the loop.",
    "O código": "The code",
    "Copiar": "Copy",
    "Código copiado": "Code copied",
    "Código do widget": "Widget code",
    "A altura é livre: ajuste pelo atributo":
        "The height is up to you: set it with the attribute",
    "Como ele se paga": "Why it is worth it",
    "Cada visitante do widget vê a demanda mais pedida. Ao clicar, ele chega na busca, que, se o catálogo não cobrir, registra uma demanda nova. O mural cresce, a demanda mais repetida sobe, e o diretório ganha o que falta.":
        "Every visitor of the widget sees the most wanted searches. A click opens the search, and if the catalog does not cover it, a new demand is recorded. The wall grows, the most repeated demand rises, and the directory learns what is missing.",
    "Prévia real": "Live preview",
    "O widget é servido pelo próprio diretório. O que está abaixo é ele rodando, sem mockup.":
        "The widget is served by the directory itself. What you see below is it running, not a mockup.",
    "Widget do mural - repository.best": "Wall widget - repository.best",
    "O widget para embutir o Mural de Buscas sem Resposta em outro site.":
        "The widget that embeds the Wall of Unanswered Searches on another site.",
    "no repository.best →": "on repository.best →",
    "desconhecido": "unknown",
    "abandonado": "abandoned",
    "movimento baixo": "low activity",
    "sem release recente": "no recent release",
    "com atividade": "active",
    "O repositório tem estrelas, mas nenhum commit no histórico.":
        "The repository has stars, but no commit in its history.",
    "A API não disse quando foi o último push.":
        "The API did not say when the last push was.",
    "Sem push há {days} dias. O código está lá, mas ninguém mexeu nele no último ano.":
        "No push for {days} days. The code is there, but nobody has touched it in the last year.",
    "Sem push há {days} dias. O código está lá, mas o ritmo do projeto caiu: ninguém mexeu nele há mais de meio ano.":
        "No push for {days} days. The code is there, but the project slowed down: nobody has touched it for more than half a year.",
    "Teve commits nos últimos meses, mas nenhum release em 12 meses.":
        "It had commits in recent months, but no release in 12 months.",
    "há {days} dias": "{days} days ago",
    "hoje": "today",
    "Push {hoje} e": "Last push {hoje} and",
    "{m} releases em 12 meses.": "{m} releases in 12 months.",
    "atividade recente.": "recent activity.",
    "Estrelas por mês": "Stars per month",
    "média dos últimos {window} meses fechados. A API do GitHub conta as estrelas semana a semana":
        "average of the last {window} full months. The GitHub API counts stars week by week",
    "média desde a criação, em {age_days} meses":
        "average since creation, over {age_days} months",
    "stargazers_count ÷ idade": "stargazers_count ÷ age",
    "Commits nas últimas 4 semanas": "Commits in the last 4 weeks",
    "as 4 semanas anteriores: {previous}": "the 4 weeks before: {previous}",
    "em {last_month}. No mês anterior: {before_count}":
        "in {last_month}. The month before: {before_count}",
    "Semanas com commit": "Weeks with commits",
    "{active} de {weeks}": "{active} of {weeks}",
    "nas últimas 52 semanas": "in the last 52 weeks",
    "dos commits são de {top_contributor}": "of the commits are by {top_contributor}",
    "(projeto com pouca gente no leme)": "(few people at the helm)",
    "(o trabalho está distribuído)": "(the work is spread out)",
    "mediana dos PRs mesclados de cada mês fechado":
        "median of the PRs merged in each full month",
    "mês houve": "month there were",
    "meses houve": "months there were",
    "(em {sampled} {houve} mais de {search_page} PRs mesclados, e a mediana foi medida numa amostra de {search_page2})":
        "(in {sampled} {houve} more than {search_page} merged PRs, and the median was measured on a sample of {search_page2})",
    "Commits por ano": "Commits per year",
    "média desde a criação, para comparar projetos de idades diferentes":
        "average since creation, to compare projects of different ages",
    "commits ÷ idade": "commits ÷ age",
    "Releases em 12 meses": "Releases in 12 months",
    "último release: {last_release_at}": "last release: {last_release_at}",
    "o repositório não publica releases": "the repository does not publish releases",
    "{hours} dias": "{hours} days",
    "o ritmo é o mesmo": "the pace is the same",
    "o ritmo subiu": "the pace went up",
    "o ritmo caiu": "the pace went down",
    "Nas últimas {trend_weeks} semanas foram {recent} commits; nas {trend_weeks2} anteriores, {previous}: {movement}.":
        "The last {trend_weeks} weeks had {recent} commits; the {trend_weeks2} before had {previous}: {movement}.",
    "Em {label} foram mesclados {count} pull requests; em {label2}, {count2}.":
        "{count} pull requests were merged in {label}; {count2} in {label2}.",
    "A mediana dos meses fechados foi de {middle}; o mais rápido foi {fastest} ({fastest2}) e o mais lento, {slowest} ({slowest2}).":
        "The median of the full months was {middle}; the fastest was {fastest} ({fastest2}) and the slowest was {slowest} ({slowest2}).",
    "{who} responde por {share}% dos commits; os outros {contributors_total} contribuidores respondem pelos outros {others}%.":
        "{who} accounts for {share}% of the commits; the other {contributors_total} contributors account for the remaining {others}%.",
    "Há {open_label} pull requests abertos hoje. O projeto mesclou {per_month_label} por mês em média nos {months} meses fechados: a fila de hoje equivale a {days_label} dias de trabalho no ritmo atual.":
        "There are {open_label} pull requests open today. The project merged {per_month_label} per month on average over the {months} full months: today's queue is worth {days_label} days of work at the current pace.",
    "{last} estrelas na última coleta": "{last} stars at the last collection",
    ", {difference} a mais que na primeira.": ", {difference} more than at the first.",
    ", as mesmas da primeira coleta.": ", the same as at the first collection.",
    "O OpenSSF Scorecard deu {score} de 10 em {date}.":
        "The OpenSSF Scorecard gave it {score} out of 10 on {date}.",
    "O que mais pesa para baixo é {lower} ({score}): {reason}.":
        "What pulls it down the most is {lower} ({score}): {reason}.",
    "O GitHub dá {health}% de saúde a este projeto: os arquivos que ele mantém e a licença que ele publica.":
        "GitHub gives this project a community health score of {health}%: the files it keeps and the license it publishes.",
    "a atenção é a mesma": "the attention is the same",
    "a atenção subiu": "the attention went up",
    "a atenção caiu": "the attention went down",
    "Nas últimas {trend_weeks} semanas o projeto ganhou {recent} estrelas; nas {trend_weeks2} anteriores, {previous}: {movement}.":
        "In the last {trend_weeks} weeks the project gained {recent} stars; in the {trend_weeks2} before, {previous}: {movement}.",
    "{total} estrelas desde {label}, acumuladas semana a semana pela API do GitHub.":
        "{total} stars since {label}, added up week by week from the GitHub API.",
    "As estrelas de cada semana, como a API do GitHub as conta (a mesma fonte que o star-history.com lê).":
        "The stars of each week, as the GitHub API counts them (the same source star-history.com reads).",
    "A curva vem da API de histórico de estrelas do GitHub, a mesma fonte que o star-history.com lê. As semanas começam no domingo e podem estar deslocadas em um dia.":
        "The curve comes from the GitHub star history API, the same source star-history.com reads. Weeks start on Sunday and may be off by one day.",
    "O GitHub não expõe a data de cada estrela. O diretório registra a contagem a cada coleta, e a curva cresce a partir daí.":
        "GitHub does not expose the date of each star. The directory records the count at each collection, and the curve grows from there.",
    "Pontos colhidos pelo próprio diretório: o GitHub não expõe a data de cada estrela.":
        "Points collected by the directory itself: GitHub does not expose the date of each star.",
    "coleta atual": "current collection",
    "Concentração do maior contribuidor": "Share of the top contributor",
    "Fila de PRs, em dias": "PR queue, in days",
    "Governança (OpenSSF)": "Governance (OpenSSF)",
    "Mantido": "Maintained",
    "Revisão de código": "Code review",
    "Workflow perigoso": "Dangerous workflow",
    "Boas práticas do CII": "CII best practices",
    "Permissões de token": "Token permissions",
    "Proteção do branch": "Branch protection",
    "Política de segurança": "Security policy",
    "Releases assinadas": "Signed releases",
    "Artefatos binários": "Binary artifacts",
    "Empacotamento": "Packaging",
    "Fuzzing": "Fuzzing",
    "Análise estática": "Static analysis",
    "Dependências fixadas": "Pinned dependencies",
    "README": "README",
    "Guia de contribuição": "Contribution guide",
    "Código de conduta": "Code of conduct",
    "Modelo de issue": "Issue template",
    "Modelo de pull request": "Pull request template",
    "o OpenSSF ainda não examinou este repositório":
        "OpenSSF has not scanned this repository yet",
    "ideia": "idea",
    "ver a prova": "see the proof",
    "Nenhuma fusão proposta ainda.": "No fusion proposed yet.",
    "Fusões da comunidade": "Community fusions",
    "Dois projetos abertos que, juntos, resolvem o que nenhum dos dois resolve sozinho.":
        "Two open projects that together solve what neither solves alone.",
    "Conhece outra?": "Know another one?",
    "Proponha uma fusão": "Propose a fusion",
    "Fusões da comunidade - repository.best": "Community fusions - repository.best",
    "Pares de projetos open source que funcionam juntos.":
        "Pairs of open source projects that work together.",
    "áudio": "audio",
    "texto": "text",
    "imagem": "image",
    "visão": "vision",
    "Este repositório é a sua liberdade na camada da aplicação: o código é livre, você lê o que roda no seu servidor, ninguém pode te cobrar por ele. Mas a inferência ainda vem emprestada. Enquanto o modelo é servido na nuvem de outra pessoa, cada token que a sua pergunta gasta é um token de outra pessoa, e a sua conta depende de uma decisão que não é sua. A camada de tokens é a última dependência do caminho.":
        "This repository is your freedom at the application layer: the code is open, you can read what runs on your server, and nobody can charge you for it. But the inference is still borrowed. While the model is served from someone else's cloud, every token your question spends is someone else's token, and your bill depends on a decision that is not yours. The token layer is the last dependency on the way.",
    "Para ser independente dela, a pergunta é uma só: você consegue rodar este projeto localmente?":
        "To be independent of it, there is only one question: can you run this project locally?",
    "Modelo local no agente de código": "Local model in the coding agent",
    "O opencode é um agente que roda um modelo local no seu terminal. O que interessa aqui é o modelo que cabe na sua máquina e quanto ele entrega por segundo.":
        "opencode is an agent that runs a local model in your terminal. What matters here is which model fits on your machine and how much it delivers per second.",
    "Modelo local no terminal": "Local model in the terminal",
    "O aider conversa com um modelo local (llama.cpp, Ollama) dentro do seu editor. O modelo que cabe na sua VRAM é o que decide se ele roda de verdade.":
        "aider talks to a local model (llama.cpp, Ollama) inside your editor. The model that fits in your VRAM decides whether it really runs.",
    "Modelo local na extensão do editor": "Local model in the editor extension",
    "A extensão do cline aceita um modelo local (Ollama, LM Studio). O widget mostra o que a sua máquina aguenta, e o quanto o modelo rende.":
        "The cline extension accepts a local model (Ollama, LM Studio). The widget shows what your machine can handle and how well the model performs.",
    "Modelo local no editor": "Local model in the editor",
    "O continue aceita modelos locais por Ollama ou LM Studio. O modelo que cabe na máquina é o que separa um autocomplete de um erro de memória.":
        "continue accepts local models through Ollama or LM Studio. The model that fits on the machine is the difference between autocomplete and an out-of-memory error.",
    "Modelo local no agente": "Local model in the agent",
    "O OpenHands roda um agente inteiro sobre um modelo local. O número que importa aqui é o VRAM de pico: é ele que decide se o agente sobe na sua máquina.":
        "OpenHands runs a whole agent on a local model. The number that matters here is the peak VRAM: it decides whether the agent starts on your machine.",
    "Modelo local no construtor de apps": "Local model in the app builder",
    "O dyad é explicitamente local: ele constrói o app com um modelo que roda na sua máquina. Um modelo de imagem também entra aqui, quando o app pede uma ilustração.":
        "dyad is explicitly local: it builds the app with a model that runs on your machine. An image model fits here too, when the app needs an illustration.",
    "Modelo local no workspace": "Local model in the workspace",
    "O AppFlowy aceita IA local para as respostas dentro do workspace. O modelo que cabe na máquina define se isso roda offline.":
        "AppFlowy accepts local AI for the answers inside the workspace. The model that fits on the machine decides whether that runs offline.",
    "Modelo local nos nós de IA": "Local model in the AI nodes",
    "Os nós de IA do n8n apontam para um modelo local por Ollama. O widget mostra o que cabe na máquina e o que o modelo entrega.":
        "The n8n AI nodes can point to a local model through Ollama. The widget shows what fits on the machine and what the model delivers.",
    "Demanda registrada {count} vez(es).": "Demand recorded {count} time(s).",
    "As buscas que o catalogo ainda nao cobre.":
        "The searches the catalog does not cover yet.",
    # --- the dashboard ----------------------------------------------------
    "Ver os números em tabela": "See the numbers in a table",
    "Período": "Period",
    "em andamento": "in progress",
    "semana de {date}": "week of {date}",
    "Como é medido": "How it is measured",
    "1 ano": "1 year",
    "3 anos": "3 years",
    "Desde o início": "Since the start",
    "Total de estrelas": "Total stars",
    "Estrelas novas por mês": "New stars per month",
    "Estrelas novas": "New stars",
    "Estrelas novas por ano": "New stars per year",
    "O ponto mais fraco é {name}, com {score}.": "The weakest point is {name}, with {score}.",
    "Nota 10 em:": "10 out of 10 in:",
    "O OpenSSF não conseguiu avaliar:": "OpenSSF could not evaluate:",
    "As {weeks} últimas semanas. As quatro últimas semanas completas estão em destaque: são elas que a página compara com as quatro anteriores. A semana em andamento fica fora da conta.": "The last {weeks} weeks. The last four full weeks are highlighted: the page compares them with the four before. The week in progress is not counted.",
    "O que a API de busca do GitHub conta como mesclado, mês a mês. O mês em andamento aparece mais claro: ele ainda não acabou.": "What the GitHub search API counts as merged, month by month. The month in progress is lighter: it is not over yet.",
    "Mediana": "Median",
    "A mediana do tempo entre abrir e mesclar um pull request, mês a mês. O mês em andamento fica de fora: só tem os PRs já mesclados, que são os rápidos.": "The median time between opening and merging a pull request, month by month. The month in progress is left out: it only has the PRs merged so far, which are the fast ones.",
    "Nos meses fechados com mais de {page_size} PRs mesclados ({months} {deles}), a mediana foi medida numa amostra: a API de busca devolve no máximo {page_size2} pull requests por consulta, e o diretório mede os {page_size3} criados mais recentemente dentro do mês.": "In the full months with more than {page_size} merged PRs ({months} {deles}), the median was measured on a sample: the search API returns at most {page_size2} pull requests per query, and the directory measures the {page_size3} most recently created in the month.",
    "PRs abertos hoje": "PRs open today",
    "Quem segura o projeto": "Who holds the project together",
    "De onde vem cada número": "Where each number comes from",
    "Valor": "Value",
    "O que ele compara": "What it compares",
    "Fonte": "Source",
    "As últimas semanas completas de cada projeto, na mesma escala.": "The last full weeks of each project, on the same scale.",
    "O projeto está andando?": "Is the project moving?",
    "o GitHub ainda não devolveu os commits por semana": "GitHub has not returned the weekly commits yet",
    "commits nas últimas 4 semanas completas; nas 4 anteriores, {previous}": "commits in the last 4 full weeks; {previous} in the 4 before",
    "Responde a quem contribui?": "Does it answer contributors?",
    "sem pull request mesclado nos meses medidos": "no pull request merged in the measured months",
    "é o tempo mediano para aceitar um pull request": "is the median time to merge a pull request",
    "Depende de uma pessoa só?": "Does it depend on one person?",
    "o GitHub não devolveu os contribuidores": "GitHub did not return the contributors",
    "Segue práticas de segurança?": "Does it follow security practices?",
    "{score} de 10": "{score} out of 10",
    "na varredura do OpenSSF de {date}": "in the OpenSSF scan of {date}",
    "Último push em {date} e": "Last push on {date} and",
    "Commits nas últimas 4 semanas completas": "Commits in the last 4 full weeks",
    "Nas últimas {trend_weeks} semanas completas foram {recent} commits; nas {trend_weeks2} anteriores, {previous}: {movement}.": "The last {trend_weeks} full weeks had {recent} commits; the {trend_weeks2} before had {previous}: {movement}.",
    "Nas últimas {trend_weeks} semanas completas o projeto ganhou {recent} estrelas; nas {trend_weeks2} anteriores, {previous}: {movement}.": "In the last {trend_weeks} full weeks the project gained {recent} stars; in the {trend_weeks2} before, {previous}: {movement}.",
    "o ritmo é quase o mesmo": "the pace is about the same",
    "a atenção é quase a mesma": "the attention is about the same",
    # --- categories added with the bookmark catalog -----------------------
    "Inferência de IA": "AI inference",
    "Modelos de IA": "AI models",
    "Game dev e 3D": "Game dev and 3D",
    "Infraestrutura": "Infrastructure",
    "Áudio e produção musical": "Audio and music production",
    # --- provenance of a catalogued repository ----------------------------
    "Bookmark X": "X bookmark",
    "Origem": "Source",
    "Status": "Status",
    "ativo": "active",
    "arquivado": "archived",
    "inativo": "inactive",
    "Catalogação": "Catalogued",
    "Catalogado em {date}": "Catalogued on {date}",
    "Resumo": "Summary",
    "Post no X": "Post on X",
    "Fotos": "Photos",
    "Mensagens e chamadas": "Messages and calls",
    "Rede e VPN": "Network and VPN",
    "Segurança": "Security",
    "Arquivos e backup": "Files and backup",
    "Ferramentas de desenvolvimento": "Developer tools",
    "Bancos de dados": "Databases",
    "Utilitários do computador": "Computer utilities",
    "Navegadores e privacidade": "Browsers and privacy",
    "Leitura e livros": "Reading and books",
    "Mapas e viagem": "Maps and travel",
    "Saúde e vida em casa": "Health and home life",
    "Ciência e engenharia": "Science and engineering",
}


# Labels of the categories that are not already a word of the page.
# The slug stays the key of the data (search, filters, MCP). The label
# is what the reader sees. A category without an entry keeps its slug,
# which is how the original thirteen categories are shown.
CATEGORY_LABELS: dict[str, str] = {
    # The pieces.
    "ml-kit": "Aprendizado de máquina",
    "llm-kit": "Construir com modelos de linguagem",
    "vision-kit": "Visão computacional",
    "speech-kit": "Fala e som",
    "media-kit": "Imagem e vídeo",
    "web-kit": "Criar sites e APIs",
    "ui-kit": "Componentes de interface",
    "app-kit": "Criar aplicativos",
    "terminal-kit": "Montar o seu terminal",
    "desktop-kit": "Montar a sua área de trabalho",
    "charts-kit": "Gráficos e diagramas",
    "editor-kit": "Editores para embutir",
    "graphics-kit": "3D, 2D e física",
    "maps-kit": "Mapas e rotas",
    "documents-kit": "Ler e gerar documentos",
    "data-kit": "Processar dados",
    "search-kit": "Busca e recomendação",
    "storage-kit": "Guardar dados",
    "realtime-kit": "Tempo real e colaboração",
    "auth-kit": "Login e criptografia",
    "automation-kit": "Automatizar navegador e telas",
    "messaging-kit": "Robôs, avisos e filas",
    "jobs-kit": "Tarefas em segundo plano",
    "extension-kit": "Criar extensões",
    "devices-kit": "Robôs e aparelhos",
    "science-kit": "Cálculo e simulação",
    "language-kit": "Idiomas e texto",
    "dev-kit": "Criar ferramentas de código",
    "infra-kit": "Rede e servidores",
    # The finished products.
    "capture": "Captura de tela",
    "finance": "Finanças",
    "productivity": "Produtividade",
    "social": "Redes sociais",
    "ai-inference": "Inferência de IA",
    "ai-models": "Modelos de IA",
    "gamedev-3d": "Game dev e 3D",
    "infra": "Infraestrutura",
    "audio-music": "Áudio e produção musical",
    "video": "Vídeo",
    "agents": "Agentes de código",
    "apps": "Backend e dados",
    "docs": "Documentos e notas",
    "observability": "Monitoramento",
    "analytics": "Análise de dados",
    "design": "Design",
    "scraping": "Coleta de dados da web",
    "workflows": "Automação",
    "forms": "Formulários",
    "mailing": "E-mail e newsletter",
    "paas": "Hospedagem de aplicativos",
    "passwords": "Senhas",
    "team-chat": "Chat de equipe",
    "projects": "Projetos e tarefas",
    "ai-chat": "Chat com IA",
    "support": "Atendimento",
    "ecommerce": "Loja virtual",
    "publishing": "Blog e sites",
    "media": "Filmes e música",
    "business": "Gestão da empresa",
    "education": "Cursos",
    "auth": "Login e acesso",
    "smart-home": "Casa inteligente",
    "remote-access": "Acesso remoto",
    "data": "Integração de dados",
    "photos": "Fotos",
    "messaging": "Mensagens e chamadas",
    "networking": "Rede e VPN",
    "security": "Segurança",
    "files-backup": "Arquivos e backup",
    "dev-tools": "Ferramentas de desenvolvimento",
    "cad": "CAD e projeto 3D",
    "health": "Saúde e exercícios",
    "databases": "Bancos de dados",
    "desktop": "Utilitários do computador",
    "browsers": "Navegadores e privacidade",
    "reading": "Leitura e livros",
    "maps": "Mapas e viagem",
    "home-life": "Saúde e vida em casa",
    "science": "Ciência e engenharia",
}


def category_label(slug: str) -> str:
    """The name of a category in the language of the reader.

    Unknown slugs pass through unchanged: the original categories are
    their own label, and a new slug without a translation stays visible
    instead of disappearing.
    """
    text = CATEGORY_LABELS.get(str(slug or ""))
    if not text:
        return str(slug or "")
    return t(text)


def t(text: str, **fields: Any) -> str:
    """The phrase in the language of the reader.

    The Portuguese is the key of the catalog and the fallback: a phrase
    the catalog does not know stays in Portuguese, and the gate can see
    that it happened.
    """
    if not is_english():
        return text.format(**fields) if fields else text
    english = _english(text)
    if english is None:
        return text.format(**fields) if fields else text
    try:
        return english.format(**fields)
    except (KeyError, IndexError):
        # A placeholder the catalog does not carry. The Portuguese is
        # better than a broken sentence.
        return text.format(**fields) if fields else text


def tp(singular: str, plural: str, count: int) -> str:
    """The phrase in the language of the reader, in the right number.

    English puts the number before the word, Portuguese after it, so the
    two languages cannot share one sentence: the singular and the plural
    are two catalog entries and the count chooses between them.
    """
    return f"{count} {t(singular if count == 1 else plural)}"


def untranslated(html: str) -> list[str]:
    """The Portuguese phrases that the English page still shows.

    The gate uses this to fail when a phrase is missing from the
    catalog: the page is not half-translated by accident.
    """
    if not is_english():
        return []
    missing: list[str] = []
    for phrase, english in EN.items():
        # The same word in both languages is not a missing translation.
        if phrase != english and phrase in html:
            missing.append(phrase)
    return missing


# The Portuguese words that the English page must never show. A phrase
# of the catalog that reaches the page means the translation did not
# happen; these are the fragments the gate looks for.
_PT_MARKERS = (
    "sem dado",
    "Independência de tokens",
    "Mural de buscas sem resposta",
    "Ficha do repositório",
    "Candidatos ranqueados",
    "Nenhum deles cobre a busca",
    "repositórios",
    "estrelas",
)


def portuguese_leaks(html: str) -> list[str]:
    """The Portuguese fragments the English page still shows."""
    if not is_english():
        return []
    return [marker for marker in _PT_MARKERS if marker in html]
