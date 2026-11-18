# Achado — `check-spec-facts.py` se auto-satisfaz quando a spec mora no workdir

> Medido em 2026-11-18, durante a noite do `repository.best`. Não é um defeito
> do `repository.best`: é um defeito do gate do `llms.surf` que vale para
> qualquer repo que guarde a spec dentro do próprio workdir.

## O que acontece

`bin/check-spec-facts.py` confere cada literal entre crases citado na seção
"Dados verificados" contra o workdir. A conferência usa, entre outras coisas,
`git grep --untracked -qF -- <literal>`.

Quando a spec está **dentro do workdir** — que é a convenção do `semantype`
(`specs/sprint-*.md`) e a que eu usei no `repository.best`
(`docs/specs/SPEC-*.md`) — o literal que a spec afirma existir aparece
**dentro da própria spec**. O `git grep` encontra, o gate dá verde, e a
afirmação falsa passa sem checagem.

## Prova

A SPEC-03 do `repository.best` afirma que `src/rb/api.py` existe. Naquele
momento o arquivo **não** existia (a SPEC-02, que o cria, ainda não tinha
rodado):

```
$ ls src/rb/api.py
ls: cannot access 'src/rb/api.py': No such file or directory

$ git grep --untracked -qF -- "src/rb/api.py" && echo "ENCONTRADO"
ENCONTRADO
```

E o gate:

```
✅ SPEC-03-site.md: 78 literal(is) afirmado(s) como existentes conferem
```

O literal foi "conferido" contra a própria spec que o afirmava.

## Por que o gate existe (e por que isso importa)

O script foi escrito para pegar o caso medido em 2026-07-29: uma spec afirmava
que um glob existia no repo-alvo, o glob existia mas **em outro repo**, e o
modelo foi "olhar, não achou, e disse". O gate nasceu para que o *orquestrador*
não escrevesse afirmação falsa.

O furo é o inverso do que ele fecha: enquanto a spec mora no workdir, ela
declara a própria verdade, e o gate confere a spec contra a spec.

## Gravidade

Baixa para o `repository.best` (a ordem das specs garante que a SPEC-03 só
roda depois da SPEC-02, e o `bash bin/oracle.sh all` de qualquer jeito falha
sem `src/rb/api.py`). Média para qualquer repo que confie no gate como
prova de que uma dependência de verdade já existe.

## Correções possíveis (nenhuma aplicada — o gate é do `llms.surf`)

1. **Excluir o arquivo da spec da varredura.** O `git grep` aceita
   `--exclude=<path>`; excluir a própria spec fecharia o furo com uma linha.
   O detalhe: o `check-spec-facts.py` não sabe qual arquivo é a spec — o
   chamador sabe (`$1`).
2. **Procurar o literal em arquivo rastreado, não em texto.** A conferência
   poderia exigir que o literal apareça **como caminho existente**, e não
   apenas como substring de algum arquivo. O caminho já é testado (regra 1 do
   próprio script); falta a recusa explícita do "apareceu como texto sem ser
   caminho".
3. **Afastar a spec do workdir.** A spec poderia viver num diretório fora do
   repo-alvo (o `hq` guarda a fila; o `llms.surf` guarda os fluxos). Custa a
   convenção de "spec ao lado do código".

A opção 1 é a mais barata e a que menos mexe no comportamento atual: um
`--exclude` do arquivo da spec no `git grep`.

## O que fiz no lugar

Verificação manual, antes de cada dispatch, de que os arquivos de que a spec
depende **existem de verdade**:

```bash
ls src/rb/api.py
```

E a ordem das specs é imposta pelo oráculo: `bash bin/oracle.sh api` falha sem
`src/rb/api.py`, e `bash bin/oracle.sh all` falha sem `src/rb/site.py`. O
oráculo é a prova real; o gate de facts é a checagem de sanidade.
