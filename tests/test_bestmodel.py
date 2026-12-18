"""Tests of the bestmodel client.

Every test here intercepts the HTTP transport of httpx: no test of this file
calls the network.
"""

import httpx
import pytest

from rb.bestmodel import ModelPick, fetch_picks

# A response of the API, with the fields the contract declares.
PAYLOAD_WITH_PICKS = {
    "contract": "model-pick-v1",
    "intent": "chat",
    "gpu": "rtx-3090-24gb",
    "vram_gib": 24.0,
    "snapshot_at": "2026-09-18T17:08:19.808Z",
    "picks": [
        {
            "model_id": "poolside-laguna-xs-2-1-gguf",
            "hf_repo": "poolside/Laguna-XS-2.1-GGUF",
            "quant": None,
            "bits": 4,
            "runtime": "llama.cpp",
            "vram_peak_gib": 21.5,
            "perf": {"metric": "decode_tok_s", "value": 125.2, "concurrency": 1},
            "quality": {"eval_score": 0.9587628865979382, "n_evals": 1},
            "confidence": "reported",
            "evidence": {
                "n_runs": 9,
                "source_class": "community_reported",
                "source": "/m/poolside-laguna-xs-2-1-gguf?as=agent",
            },
        }
    ],
}

# A response of the API for an intent it has no data about.
PAYLOAD_WITHOUT_PICKS = {
    "contract": "model-pick-v1",
    "intent": "audio",
    "gpu": "rtx-3090-24gb",
    "vram_gib": 24.0,
    "snapshot_at": "2026-09-18T17:08:19.808Z",
    "picks": [],
    "confidence_floor": "no data yet",
}


def _patch_transport(monkeypatch, handler) -> list:
    """Replace the transport of httpx with `handler`, and record the calls."""
    calls: list = []

    def handle_request(self, request):
        calls.append(request)
        return handler(request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle_request)
    return calls


def _json_response(payload: dict, status_code: int = 200):
    """A handler that answers with a fixed payload."""

    def handler(request):
        return httpx.Response(status_code, json=payload, request=request)

    return handler


def test_invalid_intent_never_calls_the_network(monkeypatch):
    """An intent the API would reject is not sent to the API."""
    calls = _patch_transport(
        monkeypatch,
        lambda request: pytest.fail("the network must not be called"),
    )

    result = fetch_picks("not-an-intent", "rtx-3090-24gb", 24)

    assert result.picks == ()
    assert result.confidence_floor == "no data yet"
    assert calls == []


def test_empty_rig_never_calls_the_network(monkeypatch):
    """An empty rig is not sent to the API either."""
    calls = _patch_transport(
        monkeypatch,
        lambda request: pytest.fail("the network must not be called"),
    )

    result = fetch_picks("chat", "   ", 24)

    assert result.picks == ()
    assert result.confidence_floor == "no data yet"
    assert calls == []


def test_unreachable_api_reports_no_data(monkeypatch):
    """An API that cannot be reached yields no pick and no data."""

    def handler(request):
        raise httpx.ConnectError("connection refused")

    _patch_transport(monkeypatch, handler)

    result = fetch_picks("chat", "rtx-3090-24gb", 24)

    assert result.picks == ()
    assert result.confidence_floor == "no data yet"


def test_error_status_reports_no_data(monkeypatch):
    """A response that is not a 200 yields no pick and no data."""
    _patch_transport(
        monkeypatch,
        lambda request: httpx.Response(400, text="bad request", request=request),
    )

    result = fetch_picks("chat", "rtx-3090-24gb", 24)

    assert result.picks == ()
    assert result.confidence_floor == "no data yet"


def test_picks_are_copied_from_the_response(monkeypatch):
    """Every field of a pick comes from the response, as it came."""
    _patch_transport(monkeypatch, _json_response(PAYLOAD_WITH_PICKS))

    result = fetch_picks("chat", "rtx-3090-24gb", 24)

    assert result.intent == "chat"
    assert result.gpu == "rtx-3090-24gb"
    assert result.vram_gib == 24.0
    assert result.snapshot_at == "2026-09-18T17:08:19.808Z"
    assert len(result.picks) == 1

    pick = result.picks[0]
    assert pick == ModelPick(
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
        quant=None,
        quality_eval_score=0.9587628865979382,
        quality_n_evals=1,
    )


def test_pool_without_data_reports_the_declared_floor(monkeypatch):
    """An empty pool reports the confidence floor the API declared."""
    _patch_transport(monkeypatch, _json_response(PAYLOAD_WITHOUT_PICKS))

    result = fetch_picks("audio", "rtx-3090-24gb", 24)

    assert result.picks == ()
    assert result.confidence_floor == "no data yet"


def test_the_request_carries_the_intent_the_rig_and_the_vram(monkeypatch):
    """The request tells the API the intent, the rig and the VRAM."""
    calls = _patch_transport(
        monkeypatch, _json_response(PAYLOAD_WITHOUT_PICKS)
    )

    fetch_picks("chat", "rtx-3090-24gb", 24)

    assert len(calls) == 1
    params = dict(calls[0].url.params)
    assert params["intent"] == "chat"
    assert params["gpu"] == "rtx-3090-24gb"
    assert float(params["vram_gib"]) == 24.0
    assert params["limit"] == "5"
