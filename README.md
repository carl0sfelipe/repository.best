# repository.best

**Search for what you need, not for a project name.** repository.best is a directory of open source alternatives to commercial software. Every search gets one of three answers:

| Answer | What it means |
|---|---|
| `MATCH` | One open source project already does it. |
| `FUSION` | No single project does it, but two of them together do. |
| `GAP` | Nothing here covers it yet, so the search goes on a public wall of missing things. |

Try it: **[dev.repository.best](https://dev.repository.best)** · [Português](README.pt-BR.md)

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

**What is a fusion?** Two projects that solve a problem together. For example, [Firecrawl](https://github.com/firecrawl/firecrawl) reads websites and [n8n](https://github.com/n8n-io/n8n) automates what happens next. You describe how they connect; it appears at [/fusions](https://dev.repository.best/fusions) after the next deploy.

**Need ideas?** The [wall of unanswered searches](https://dev.repository.best/unanswered) lists what people looked for and did not find.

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
| `GET /api/repos/{owner}/{name}` | One project of the catalog |
| `GET /api/fusions` | The fusions proposed by the community |
| `GET /api/unanswered` | The searches nobody has covered yet |
| `/mcp` | The same search as an MCP server, for AI agents |
| `/llms.txt` | The contract, written for agents (in Portuguese) |

## How it works

- **The numbers come from GitHub.** Stars, licences and dates are fetched from its API, never typed by hand.
- **The search is simple and repeatable.** It compares the words of your question with the words of each project. It does not use an AI model, so it can miss synonyms.
- **The limits between the three answers are measured.** They are tuned on 40 labelled searches; [calibration.json](data/eval/calibration.json) shows how many the current setting gets right. Those are the same searches used for tuning, so expect less on new ones.

```
data/contrib/   your suggestions: one small file each
data/seed/      the catalog the site reads, generated from GitHub
data/eval/      the labelled searches and the measured limits
src/rb/         the search, the API, the site and the MCP server
bin/            the contribution tool and the checks
```

## Other ways to help

- **Translate.** The site is in Portuguese and the English version is not finished. `bash bin/oracle.sh i18n` lists what is missing, and the plan is in [docs/HANDOFF-i18n.md](docs/HANDOFF-i18n.md).
- **Improve the search.** Add a search it gets wrong to `data/eval/labeled-queries.json`.
- **Test a fusion.** Turn an `idea` into `working` with a link that proves it.

## Licence

The code is [AGPL-3.0](LICENSE): if you run a changed version as a service, share your changes. The data in `data/` is [MIT](data/LICENSE): use it anywhere. By contributing, you agree to the licence of the part you change.
