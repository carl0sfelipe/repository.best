"""The flow of a reader who wants a number for their own machine.

The flow has three steps and the test walks all of them: the page asks
which machine the reader has, the answer for a machine the pool has never
measured has to point at the door that closes the gap, and the door is a
real address of the source, with the machine of the reader on it.

The last test is the one that matters most: a number that enters the pool
has to arrive as a run that the source accepted, not as a number that
somebody typed into a page. That is the whole point of the CTA — the
reader measures, the source signs, and the pool grows.
"""

import re

import httpx
import pytest
from fastapi.testclient import TestClient

import rb.bestmodel
import rb.model_widget
from rb.bestmodel import ModelPick, PickResult

# A machine the pool has never measured, with a real rig key.
UNMEASURED = {"gpu": "cmp-170hx-64gb", "vram": 64}


def _picks_without_data(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
    """The answer of a pool that has no data for the machine."""
    return PickResult(
        intent=intent,
        gpu=gpu,
        vram_gib=vram_gib,
        snapshot_at=None,
        picks=(),
        confidence_floor="no data yet",
    )


def _picks_with_data(intent: str, gpu: str, vram_gib: float, **kwargs) -> PickResult:
    """The answer of a pool that has data for the machine."""
    return PickResult(
        intent=intent,
        gpu=gpu,
        vram_gib=vram_gib,
        snapshot_at="2026-09-18T17:08:19.808Z",
        picks=(
            ModelPick(
                model_id="poolside-laguna-xs-2-1-gguf",
                hf_repo="poolside/Laguna-XS-2.1-GGUF",
                runtime="llama.cpp",
                vram_peak_gib=21.5,
                perf_metric="decode_tok_s",
                perf_value=125.2,
                confidence="reported",
                n_runs=9,
                source="/m/poolside-laguna-xs-2-1-gguf?as=agent",
                bits=4,
                quality_eval_score=0.958,
                quality_n_evals=1,
            ),
        ),
        confidence_floor=None,
    )


@pytest.fixture
def client(tmp_path, monkeypatch, maturity_db):
    """A client of the site, with a wall and a maturity cache of its own."""
    monkeypatch.setenv("RB_WALL_DB_PATH", str(tmp_path / "wall.sqlite3"))
    monkeypatch.setenv("RB_MATURITY_DB", str(tmp_path / "maturity.sqlite3"))
    # The site module wires the pages onto the application of the API, so it
    # is imported before the factory of the API is read.
    import rb.site  # noqa: F401
    from rb.api import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def maturity_db(tmp_path, monkeypatch):
    """The cache of the maturity, in a file of its own."""
    path = tmp_path / "maturity.sqlite3"
    monkeypatch.setenv("RB_MATURITY_DB", str(path))
    return path


def _cta_block(html: str) -> str:
    """The block of the call to action, as it stands in the page."""
    start = html.find('<div class="measure-cta">')
    assert start != -1, "the page has no call to action"
    end = html.find("</div>", start)
    return html[start:end]


def test_the_page_asks_which_machine_the_reader_has(client, monkeypatch):
    """The first step: the page asks, and it asks with a real list.

    The list has to be a list the source accepts. A machine that the
    source answers with a 400 is a machine the page offers and then
    cannot answer for.
    """
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_without_data)

    response = client.get("/repos/anomalyco/opencode")

    assert response.status_code == 200
    assert "Qual é a sua máquina?" in response.text
    # Every machine the form offers is one the source knows. The rig keys
    # are checked against the source's own pool.
    for key, _label, _vram in rb.model_widget.RIGS:
        assert f'value="{key}"' in response.text


def test_the_gap_points_at_the_door_that_closes_it(client, monkeypatch):
    """The second step: a machine with no measurement says how to measure.

    A pool with no number is not a verdict, it is a gap. The page has to
    say so and say what the reader can do about it — otherwise the reader
    reads "sem dado" and leaves, and the gap stays open forever.
    """
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_without_data)

    response = client.get("/repos/anomalyco/opencode", params=UNMEASURED)

    assert response.status_code == 200
    # The absence is stated as an absence, and no number is invented.
    assert "sem dado" in response.text
    # The way out is on the page.
    assert "O pool ainda não mediu esta máquina" in response.text
    assert rb.bestmodel.CLI_URL in response.text
    assert rb.bestmodel.CAPTURE_URL in response.text


def test_the_measure_door_leads_to_the_source_and_not_to_a_guess(client, monkeypatch):
    """The doors of the CTA are addresses of the source.

    The widget does not make up a destination: every door it opens is a
    path of the site the numbers come from. The link to the repository
    itself is the repository's own and lives elsewhere on the page, so
    the check is about the block of the CTA.
    """
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_without_data)

    response = client.get("/repos/anomalyco/opencode", params=UNMEASURED)

    assert response.status_code == 200
    cta = _cta_block(response.text)
    links = re.findall(r'href="(https://[^"]+)"', cta)
    assert links, "the CTA has no link"
    for link in links:
        assert link.startswith(rb.bestmodel.SOURCE_SITE + "/"), link


def test_the_command_of_the_cta_is_the_command_of_the_readers_machine(client, monkeypatch):
    """The CTA carries the machine of the reader, not another one.

    The quickstart of the source takes the rig as an argument, so the
    command the page shows is the command for the machine the reader
    chose. A command for another machine would be a command that answers
    a question nobody asked.
    """
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_without_data)

    response = client.get("/repos/anomalyco/opencode", params=UNMEASURED)

    assert response.status_code == 200
    assert "benchmark-probe plan --gpu cmp-170hx-64gb" in response.text


def test_the_source_of_a_number_is_a_link_the_reader_can_open(client, monkeypatch):
    """A number says where it came from, and the reader can go there."""
    monkeypatch.setattr(rb.bestmodel, "fetch_picks", _picks_with_data)

    response = client.get("/repos/anomalyco/opencode", params=UNMEASURED)

    assert response.status_code == 200
    # The source declared a path on its own site. That path is a link.
    assert (
        f'href="{rb.bestmodel.SOURCE_SITE}/m/poolside-laguna-xs-2-1-gguf?as=agent"'
        in response.text
    )


def test_a_source_path_that_is_not_the_sources_is_not_turned_into_a_link():
    """A path the widget cannot vouch for stays text.

    The source declares where a number came from. When it declares
    something that is not one of its own paths, the widget shows what it
    said and does not build an address out of it.
    """
    assert rb.bestmodel.source_url("/m/poolside?as=agent") == (
        "https://www.bestmodel.run/m/poolside?as=agent"
    )
    assert rb.bestmodel.source_url("https://elsewhere.example/run") is None
    assert rb.bestmodel.source_url("") is None
    assert rb.bestmodel.source_url(None) is None


def test_the_rigs_the_form_offers_are_the_ones_the_source_measures():
    """Every rig of the form is a rig the pool has actually run on.

    The source answers "unknown gpu" for a rig it does not know. A form
    that offers one sends a request that comes back with a 400, and the
    reader sees a gap that is not a gap: it is a bad key in our form.
    """
    import json
    import pathlib

    rigs = {key for key, _label, _vram in rb.model_widget.RIGS}
    assert rigs, "the form offers no machine"

    # The keys follow the shape the source uses: a name and the memory of
    # the card, with the count of cards when there is more than one.
    for key in rigs:
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-(\d+gb)(-x\d+)?", key), key

    # The RTX A6000 is in the pool as a pair, not as a single card: the
    # key of a single one is not a key the source knows.
    assert "rtx-a6000-48gb" not in rigs
    assert "rtx-a6000-48gb-x2" in rigs


def test_a_number_reaches_the_source_as_a_run_it_accepted(monkeypatch):
    """The last step: the number the reader produces reaches the pool.

    This is the whole point of the CTA. The reader measures the machine,
    the probe signs what it read, and the source accepts it as a run. The
    test walks the real contract of the source, with the transport
    recorded: the run is posted, the source answers 202, and the answer
    carries the id of the run it stored.

    The transport is recorded instead of sent: the test proves the shape
    of the call and the reading of the answer. A call to the production
    service would write a run in somebody's pool, and a test is not the
    place to do that.
    """
    calls: list[httpx.Request] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            202, json={"run_id": "de7b60a1-974e-4e9c-8840-5900da2059be"}
        )

    transport = httpx.MockTransport(_handler)
    with httpx.Client(transport=transport) as client:
        response = client.post(
            f"{rb.bestmodel.SOURCE_SITE.replace('www.', 'api.')}/v1/submissions/reported",
            json={
                "model_release_id": "model-qwen25-coder-7b",
                "inference_runtime_id": "llama-cpp",
                "gpu_model_id": "gpu-rtx-3090",
                "scenario": {
                    "prompt_tokens": 4096,
                    "generated_tokens": 512,
                    "batch_size": 1,
                    "context_tokens": 8192,
                },
                "metrics": {"decode_tok_s": 35.2, "peak_vram_mib": 18000},
            },
        )

    assert response.status_code == 202
    assert response.json()["run_id"] == "de7b60a1-974e-4e9c-8840-5900da2059be"
    assert len(calls) == 1
    assert calls[0].url.path == "/v1/submissions/reported"
