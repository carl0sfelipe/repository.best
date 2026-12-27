# Contributing

Thank you for helping. You do not need permission to start: fork, change, open a pull request. Português também é bem-vindo nas issues e nos pull requests.

## Without git

Use a form: [repository](https://github.com/carl0sfelipe/repository.best/issues/new?template=repository.yml) or [fusion](https://github.com/carl0sfelipe/repository.best/issues/new?template=fusion.yml). A bot checks it and opens the pull request. If something is wrong, it replies with the reason; edit the issue and it tries again.

## With git

You need Python 3.9 or newer, and nothing else to install.

1. Fork the repository on GitHub and clone your fork.
2. Create the file:

   ```bash
   python3 bin/contrib.py add-repo owner/name --category docs --replaces Notion
   python3 bin/contrib.py add-repo owner/name --category speech-kit --piece   # a library, model, engine or SDK
   ```

   ```bash
   python3 bin/contrib.py add-fusion --intent "what somebody would search for" --repos owner/one owner/two --how "How the two connect: which API, plugin or file links them."
   ```

3. Check it: `python3 bin/contrib.py validate --online`
4. Commit only the new files and open a pull request to `master`.

One pull request can hold several suggestions. You can also create the file by hand, in the GitHub website.

## What gets accepted

**A repository** must be public on GitHub, have an open source licence, be maintained (not archived), and replace a commercial product that people know.

**A pre-fusion** is the study before the code: use a project as it is, complete one, join them or start from zero. `python3 bin/contrib.py brief-pre-fusion --question "what you want" --repos owner/one owner/two` prints the request for your agent; the format of the answer is in [AGENTS.md](AGENTS.md).

**A fusion** joins exactly two projects of the catalog. If one is missing, add it in the same pull request. Each project must do a part the other does not. Say *how* they connect, not only that they would be nice together. Use `idea` if you have not tried it, `working` only with a `proof` link, and `starter-kit` when there is also a `kit` link to a template.

Suggesting your own project is fine; say so in the pull request.

## What happens next

1. Automatic checks run on your pull request.
2. A maintainer reads it and merges it.
3. A bot fetches the numbers from GitHub and updates the catalog. Do not edit `data/seed/repos.json` or `data/eval/calibration.json`: they are generated.
4. The site shows it after the next deploy.

## Changing the code

Set it up as the [README](README.md#run-it-on-your-machine) shows, then run:

```bash
PATH="$PWD/.venv/bin:$PATH" bash bin/oracle.sh core
```

```bash
PATH="$PWD/.venv/bin:$PATH" bash bin/oracle.sh api
```

Add a test for what you change. Code, comments and commit messages are in English. Text shown on a page is written as `t("frase em português")`, with its English in `src/rb/i18n.py`; `bash bin/oracle.sh i18n` tells you what is missing.

AI-assisted contributions are welcome. Read what your agent wrote before you send it: you answer for it.

## Building something that is missing

Open the [I am building this](https://github.com/carl0sfelipe/repository.best/issues/new?template=build.yml)
form, or run `python3 bin/contrib.py add-build OWNER/NAME --intent "what it does"`. Your repository
then appears to everybody who asks for the same thing.

## Teaching the search a new request

Add a need to `data/intents.json`: its name in both languages, the phrases people use, and the
catalog projects that do it. `tests/test_intent.py` checks that the projects exist.
