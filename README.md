# repository.best

**Search for what you need, not for a project name.** repository.best is a directory of open source projects to use and to join: finished projects that replace commercial software, and mature pieces (libraries, models, engines, SDKs) to build new products with. Every search gets one of three answers:

| Answer | What it means |
|---|---|
| `MATCH` | One open source project already does it. |
| `FUSION` | No single project does it, but two of them together do. |
| `GAP` | Nothing here covers it yet, so the search goes on a public wall of missing things. |

Try it: **[repository.best](https://repository.best/?lang=en)** · [Português](README.pt-BR.md)

## Help in two minutes

The catalog grows with your suggestions. Pick the way that suits you:

| You | Do this |
|---|---|
| don't use git | Fill in a form: [suggest a repository](https://github.com/carl0sfelipe/repository.best/issues/new?template=repository.yml) or [suggest a fusion](https://github.com/carl0sfelipe/repository.best/issues/new?template=fusion.yml). A bot writes the file and opens the pull request. |
| use git | Fork, run one command, open a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md). |
| are an AI agent | Read [AGENTS.md](AGENTS.md). The whole contract is there. |

You never need a token, an invitation or write access. The forms and the pull requests only need a free GitHub account.

```bash
python3 bin/contrib.py add-repo owner/name --category docs --replaces Notion
```

**What is a fusion?** Two projects that solve a problem together. For example, [Firecrawl](https://github.com/firecrawl/firecrawl) reads websites and [n8n](https://github.com/n8n-io/n8n) automates what happens next. You describe how they connect; it appears at [/fusions](https://repository.best/fusions) after the next deploy.

**Need ideas?** The [wall of unanswered searches](https://repository.best/unanswered) lists what people looked for and did not find.

## How a request is answered

1. **The catalog and the everyday needs** (`data/intents.json`, `src/rb/intent.py`). "Make a video
   with AI and post it on YouTube" is two parts, and each part has its projects. No model, no cost.
2. **What was learned** (`data/assist.sqlite3`). An earlier answer, found by any of the phrases
   that ask for the same thing, in Portuguese or English.
3. **DeepSeek** (`src/rb/assist.py`), only when the first two do not know. Its answer feeds step 2,
   for the next person and for the next agent that uses the API or the MCP server.

When something is missing, the page offers a plan to solve it just for yourself, or to start the
project. Whoever starts can [tell the wall](https://github.com/carl0sfelipe/repository.best/issues/new?template=build.yml).

Step 3 is optional. Its settings come from the environment: `DEEPSEEK_API_KEY`,
`RB_ASSIST_DAILY_USD` (default 1), and `RB_ALERT_URL`, which receives a POST with one line of text
when a visitor hits the limit, the budget is nearly spent, or the model fails.
`python -m rb.assist` (with `PYTHONPATH=src`) shows calls, cost and the most asked requests.

## The sponsored first version

When something is missing, llms.surf can pay for its first version. The person signs in with
GitHub, the factory (`src/rb/sponsor.py`) plans, writes and reviews the files, and the repository is
created in that person's account. Nothing the model writes runs on our server.

It needs `DEEPSEEK_API_KEY`, `RB_GITHUB_CLIENT_ID` and `RB_GITHUB_CLIENT_SECRET` (an OAuth app whose
callback is `<RB_PUBLIC_URL>/sponsor/callback`). `RB_BUILD_DAILY_USD` (default 1) is its own budget.
The context is stacked in `data/factory` so that most of the input is billed at the cache price.
Each build also leaves a draft for the [llms.surf](https://llms.surf) library of specs:
`PYTHONPATH=src python -m rb.sponsor specs DIR`.

The offers of the pages are addresses of yours: `RB_CONTACT_URL` (a page, a calendar or a contact for private work; `https://llms.surf` when it is not set, and `off` hides it) and the affiliate links `RB_DEPLOY_HETZNER_URL`, `RB_DEPLOY_RAILWAY_URL` and `RB_DEPLOY_DIGITALOCEAN_URL`, which only show when they are set.

## Run it on your machine

You need [uv](https://docs.astral.sh/uv/). No database to set up, no keys.

```bash
git clone https://github.com/carl0sfelipe/repository.best
cd repository.best
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e . pytest
.venv/bin/python -m uvicorn rb.api:create_app --factory --port 8080
```

Open <http://localhost:8080>.

## Use it from code or from an agent

| Address | What you get |
|---|---|
| `GET /api/search?q=...` | The answer, with the ranked projects |
| `GET /api/discover?need=...&language=...` | Two or three projects for what you are building, with the reasons |
| `GET /api/repos/{owner}/{name}` | One project of the catalog |
| `GET /api/fusions` | The fusions proposed by the community |
| `GET /api/pre-fusions` | The studies made before anybody writes code |
| `GET /api/unanswered` | The searches nobody has covered yet |
| `/mcp` | The same search as an MCP server, for AI agents |
| `/llms.txt` | The contract, written for agents (in Portuguese) |

## How it works

- **The numbers come from GitHub.** Stars, licences and dates are fetched from its API, never typed by hand.
- **The search is simple and repeatable.** It compares the words of your question with the words of each project. It does not use an AI model, so it can miss synonyms.
- **The limits between the three answers are measured.** They are tuned on 95 labelled searches; [calibration.json](data/eval/calibration.json) shows how many the current setting gets right. Those are the same searches used for tuning, so expect less on new ones.

```
data/contrib/   your suggestions: one small file each
data/seed/      the catalog the site reads, generated from GitHub
data/eval/      the labelled searches and the measured limits
src/rb/         the search, the API, the site and the MCP server
bin/            the contribution tool and the checks
```

## Other ways to help

- **Improve the English.** The site speaks Portuguese and English. Every phrase lives in `src/rb/i18n.py`, the Portuguese next to its English: better wording is a one-line pull request.
- **Improve the search.** Add a search it gets wrong to `data/eval/labeled-queries.json`.
- **Test a fusion.** Turn an `idea` into `working` with a link that proves it.

## Licence

The code is [AGPL-3.0](LICENSE): if you run a changed version as a service, share your changes. The data in `data/` is [MIT](data/LICENSE): use it anywhere. By contributing, you agree to the licence of the part you change.
