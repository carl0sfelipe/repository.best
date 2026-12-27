"""Tests of the pre-fusions: the study made before anybody writes code."""

import copy
import json
import sys
from pathlib import Path

import pytest

from rb.kit import prefusion_brief
from rb.prefusions import load_prefusions, matching, render_new_prefusion, render_prefusion, render_prefusions

sys.path.insert(0, str(Path(__file__).parent))
from test_agents import site, tool  # noqa: F401  (a fixture and a helper)
from test_contrib import contrib  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
ONE, TWO = "n8n-io/n8n", "grafana/grafana"
POINT = {"text": "it has a documented API", "source": "https://example.com/readme"}
STUDY = {
    "question": "charts of my automations", "repos": [ONE, TWO], "checked": "2026-12-27", "verdict": "extend", "choice": TWO,
    "why": "One of them already draws the charts, and only the import of the data is missing.",
    "projects": {repo: {"pros": [POINT, POINT], "cons": [POINT, POINT]} for repo in (ONE, TWO)},
    "licences": "Both allow a private use without conditions.", "test": "Import one execution and look at the chart.",
}
SLUG = "deepseek-harness-from-the-phone"


def changed(**more):
    return {key: value for key, value in (copy.deepcopy(STUDY) | more).items() if value is not None}


def points(**more):
    projects = copy.deepcopy(STUDY["projects"])
    projects[ONE] |= more
    return changed(projects=projects)


def test_a_study_is_accepted_with_each_verdict(contrib):  # noqa: F811
    assert contrib.check_prefusion(changed()) and contrib.check_prefusion(changed(verdict="adopt"))
    for verdict in ("fuse", "build"):
        assert contrib.check_prefusion(changed(verdict=verdict, choice=None))


@pytest.mark.parametrize("bad", [
    changed(verdict="maybe"), changed(choice=None), changed(choice="a/b"), changed(verdict="build"),
    changed(repos=[ONE]), changed(repos=[ONE, ONE.upper()]), changed(repos=[ONE, TWO, "a/b"]),
    changed(checked="2999-01-01"), changed(checked="yesterday"), changed(checked=20261227), changed(stars=10),
    changed(why="short"), changed(test=None), changed(projects=[]), changed(projects={ONE: STUDY["projects"][ONE]}),
    points(pros=[]), points(cons=[POINT]), points(pros=[POINT] * 11), points(pros="good"),
    points(pros=[POINT, {"text": "it has no source at all"}]),
    points(pros=[POINT, {"text": "it links to a script", "source": "javascript:alert(1)"}]),
])
def test_a_study_without_what_it_rests_on_is_refused(contrib, bad):  # noqa: F811
    with pytest.raises(contrib.Problem):
        contrib.check_prefusion(bad)


def test_the_folder_is_checked_file_by_file(contrib):  # noqa: F811
    contrib.PREFUSIONS.mkdir()

    def problems(name, data):
        file = contrib.PREFUSIONS / name
        file.write_text(json.dumps(data), encoding="utf-8")
        found = contrib.validate()[0]
        return found, file

    assert problems("charts.json", STUDY)[0] == []
    found, file = problems("again.json", STUDY)
    assert len(found) == 1 and "already have a pre-fusion" in found[0]
    file.unlink()
    unknown = json.loads(json.dumps(STUDY).replace(ONE, "nobody/unknown"))
    found, _ = problems("other.json", unknown)
    assert len(found) == 1 and "not in the catalog" in found[0] and contrib.main(["validate"]) == 1


def test_the_page_answers_first_and_shows_every_source(site):  # noqa: F811
    study = next(one for one in load_prefusions() if one["slug"] == SLUG)
    for language, words in (("pt", ("Use e complete", study["why_pt"], "A favor", "Contra")),
                            ("en", ("Use it and add what is missing", study["why"], "For", "Against"))):
        page = site.get(f"/pre-fusions/{SLUG}?lang={language}")
        assert page.status_code == 200 and all(word in page.text for word in words)
        assert page.text.index(words[0]) < page.text.index(f"<h4>{words[2]}</h4>")
        for sides in study["projects"].values():
            assert all(f'href="{point["source"]}"' in page.text for side in sides.values() for point in side)
        listing = site.get(f"/pre-fusions?lang={language}").text
        assert f'href="/pre-fusions/{SLUG}"' in listing and "/pre-fusions/new" in listing
    assert site.get("/pre-fusions/nothing-here").status_code == 404
    assert f"/pre-fusions/{SLUG}</loc>" in site.get("/sitemap.xml").text
    assert f'href="/pre-fusions/{SLUG}"' in site.get(f"/repos/{study['choice']}").text


def test_the_request_brings_what_the_catalog_knows(site):  # noqa: F811
    ask = {"question": "a wiki for my team", "repo": ["toeverything/AFFiNE", "appflowy-io/appflowy"], "lang": "en"}
    page = site.get("/pre-fusions/new", params=ask).text
    assert "Do not write code" in page and "Already measured, do not look it up again" in page and "AppFlowy-IO/AppFlowy" in page
    assert "contributors: 30" in page and "share of the top contributor: 50%" in page
    missing = site.get("/pre-fusions/new", params=ask | {"repo": ["toeverything/AFFiNE", "nobody/<b>x</b>"]}).text
    assert "Do not write code" not in missing and "nobody/&lt;b&gt;x&lt;/b&gt;" in missing and "<b>x</b>" not in missing
    for query in ("", "?repo=a&repo=b", "?question=x", "?repo=" + "x" * 5000):
        assert site.get(f"/pre-fusions/new{query}").status_code == 200


def test_the_text_of_a_contributor_is_escaped():
    bad = {"text": "<img src=x>", "source": "javascript:alert(1)"}
    study = changed(slug="x", why="<b>bold</b>", projects={repo: {"pros": [bad], "cons": [bad]} for repo in (ONE, TWO)})
    page = render_prefusion(study, [{"repo": ONE}, {"repo": TWO}]) + render_prefusions([study]) + render_new_prefusion("<i>question</i>", [ONE, TWO], [])
    assert "<img src=x>" not in page and "<b>bold</b>" not in page and "<i>question</i>" not in page and "javascript:alert" not in page


def test_every_number_has_its_project_and_its_value():
    health = [{"repo": ONE, "stars": 1200, "top_contributor_share_pct": 99.5}, {"repo": TWO, "stars": 0}]
    page = render_prefusion(changed(slug="x"), health)
    assert "<td>99,5%</td>" in page and "<td>%</td>" not in page and "<td>1.200</td><td>0</td>" in page
    # The page of two projects hides a column on the phone; this one shows all of them.
    assert "compare-many" in page.split("<main", 1)[1]


def test_an_agent_reads_the_study_in_one_language(site):  # noqa: F811
    assert site.get("/api/pre-fusions").json()[0]["question_pt"]
    found = tool(site, "list_pre_fusions", query="deepseek phone")
    assert found["count"] == 1 and found["pre_fusions"][0]["verdict"] == "extend" and "_pt" not in json.dumps(found)
    assert tool(site, "list_pre_fusions", query="zzz xylophone")["count"] == 0
    assert tool(site, "list_pre_fusions")["count"] == len(load_prefusions())
    assert len(matching([STUDY | {"slug": str(n)} for n in range(9)], limit=3)) == 3


def test_the_request_does_not_repeat_what_was_not_measured():
    text = prefusion_brief("something useful", [ONE, TWO], [{"repo": ONE, "stars": 0, "contributors": None}])
    assert "estrelas: 0" in text and "contribuidores" not in text and "None" not in text


def test_the_command_prints_the_request():
    import subprocess

    done = subprocess.run([sys.executable, str(ROOT / "bin/contrib.py"), "brief-pre-fusion", "--question", "a wiki for my team", "--repos", ONE, TWO],
                          capture_output=True, text=True)
    assert done.returncode == 0 and "Do not write code" in done.stdout and TWO in done.stdout
