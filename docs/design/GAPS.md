# The design gaps

The maturity dashboard was rebuilt on 2026-12-18. This page lists what is **not** good enough yet, so a stronger design pass, by a person or by a model, spends its time on the hard parts. Each gap says what is there, why it is weak, what is known, and what done looks like.

Grades are the author's own, from 0 to 10. Anything under 9.5 is open, and what is above it may be changed too.

## What must stay true

- Every number is measured. What was not measured is "—" and never zero; it never wins a comparison.
- A period that has not finished is drawn apart and is out of every comparison.
- Time runs from left to right. Every chart has dates and values on its axes, and its numbers in a table.
- Two languages: `t("frase em português")`, with the English in `src/rb/i18n.py`.
- No build step, no chart library, no request to another site. The pages are strings made in Python.
- Pages work at 375 px, in light and in dark, and with the keyboard.

## Where things are

| What | Where |
|---|---|
| The time chart, the sparkline, the meter | `src/rb/charts.py` |
| The dashboard | `render_maturity` in `src/rb/templates.py` |
| The comparison | `render_compare` in `src/rb/templates.py` |
| Colors, spacing, all the CSS | `STYLE` in `src/rb/templates.py` |
| The readout of the charts, the range buttons | `SCRIPT` in `src/rb/templates.py` |
| The four questions and their rules | `_headline_of` in `src/rb/maturity.py` |

## The gaps

### 1. The first five seconds · 7

**Today:** a state pill, four cards of the same size, then nine raw counts.
**Weak:** the cards weigh the same, so nothing says which one matters *for this project*. Grafana is healthy on all four; `formsmd/formsmd` shows "—" on three, and that page should look different, not emptier.
**Known:** attention on a row of equal cards is strongest on the first and falls to the right. A number needs its comparison beside it to become a reading ([a guide on KPI cards](https://tabulareditor.com/blog/kpi-card-best-practices-dashboard-design)). Only the first card has one today.
**Done:** a reader says in five seconds whether they would adopt the project and what worries them. No made-up composite score.

### 2. Compared to what? · 6

**Today:** "2.7 h to merge" and "13.6% by one person" stand alone.
**Weak:** the reader does not know whether that is good. The catalog has the answer: the same number for every other project.
**Known:** [the CHAOSS starter model](https://chaoss.community/starter-project-health-metrics-model/) says health is read in the context of size and maturity, so a comparison inside the category is fairer than a fixed line.
**Done:** each question places the project among its category (a strip of dots, a band with the median, or better), and says how many projects were compared. The data is in the cache; the rule goes in `maturity.py`.

### 3. The spikes have no story · 5

**Today:** Grafana got 559 stars in one week of June 2026. The chart labels the number and not the reason.
**Weak:** it is the first thing a reader asks.
**Known:** text on the chart is the usual way to explain a spike ([Datawrapper](https://www.datawrapper.de/docs/how-to-create-text-annotations)), and dense series do not take a label on every point ([EU guide](https://data.europa.eu/apps/data-visualisation-guide/labels-and-marks)).
**Missing data:** only the date of the last release is stored. Dates and names of releases have to be collected in `bin/fetch-maturity.py` first. Never state a cause: "v13 came out this week" is a fact, "because of v13" is a guess.
**Done:** a few release marks on the stars and commits charts, readable at 375 px.

### 4. Stars, total and new, side by side · 7.5

**Today:** two charts with the same dates, and three ranges.
**Weak:** the pair spends a lot of room on one subject. The readouts are not linked: pointing at June on one does not show June on the other. A cut range starts its axis above zero, which makes a slow climb look steep; the axis says so, the eye may not.
**Done:** one clear picture of "how big" and "how fast", with one readout.

### 5. Comparing two projects of very different size · 5.5

**Today:** two lines on one scale. opencode peaked near 15,000 stars a week; cline is a flat line at the bottom.
**Weak:** an honest scale that hides one of the two. Two axes is not an option: it invents a relation.
**Options to judge:** small multiples with their own scales and a clear notice; a switch to "each one against its own peak"; the age of the project on the axis instead of the date.
**Done:** both shapes can be read, and nobody leaves with the wrong idea of their size.

### 6. The comparison table · 5

**Today:** fifteen rows of the same weight; green text marks the leader.
**Weak:** more stars is not better the way a faster merge is. Units are missing on some rows. Green alone carries the meaning, which a color-blind reader loses.
**Done:** rows grouped by question (size, pace, people, safety), units on every number, the leader marked by more than color, and a short sentence on top with the differences that matter.

### 7. The security block · 7

**Today:** weak checks with a bar and a reason, perfect ones in one line.
**Weak:** the reasons come from OpenSSF in English and in jargon ("score normalized to 4"), also on the Portuguese page. The bar adds little to a number from 0 to 10.
**Done:** each weak check says in plain words what it means for who adopts the project, in both languages, with the original text at hand.

### 8. Top of the repository page · 5.5

**Today:** name, description, badges, and a card that repeats the badges. On a phone the dashboard starts after a full screen of it.
**Done:** identity, license, what it replaces and the way to the code in one compact block, and the answers above the fold.

### 9. Search results on a phone · 5

**Today:** a checkbox alone on a line, loose badges, a large hole before the score.
**Done:** name, why it answers the search, state and stars, in this order, with comparing as a clear second action.

### 10. A face of its own · 5

**Today:** dark blue-gray, one blue, rounded cards, the system font. Correct, and the same as a hundred other sites.
**Known:** `--series-2` and the accent pass the checks for color blindness in both themes; a new pair has to pass too.
**Done:** someone who saw the site once recognizes a screenshot of it. The wall of unanswered searches is the most original idea here and the natural place to start.

## Already considered good

Axes and dates, the unfinished period drawn apart, the readout by pointer, touch and keys, the table under each chart, and the order of the dashboard. Improve them if you can; do not lose them.

## The answer to a request (added after the list above)

This is the page that makes the directory different, so it deserves the most care.
Code: `src/rb/answers.py` (the page), `src/rb/kit.py` (the text to copy), the block
"the request, part by part" of the CSS and "The conversation" of the script in
`src/rb/templates.py`. Try: `/search?q=quero tirar print`, `/search?q=gerar vídeo com IA e
postar no YouTube`, `/search?q=colocar legenda em vídeo e publicar no tiktok`,
`/search?q=controlar o estoque da minha padaria`.

What must stay true: the page answers at once, without a model and without scripts; a
project from GitHub is marked as not checked by us; the text to copy can be read before
it is copied; both ways to start are always offered; the notice about the external AI provider is visible
wherever a visitor can write to it.

| Gap | Grade | What is missing |
| --- | --- | --- |
| From the answer to the start | 6.5 | The path is complete, but it is a column of similar boxes. The eye should go from "this exists" to "this is missing" to "start" without reading. |
| Two boxes to write in | 6 | The search box and the conversation box look the same and sit close together. |
| The wait for the model | 6 | One line with a dot, for 3 to 8 seconds, and then the region is swapped at once. |
| The parts of the request | 7 | A numbered list. It could show how the parts connect, above all in a fusion. |
| Nothing exists | 6 | It should feel like an invitation. It is correct, and flat. |
