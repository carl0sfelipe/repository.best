"""The bestmodel widget: which models fit a given machine.

The widget reads the public bestmodel API, contract `model-pick-v1`. Every
number it shows comes from that response, field by field: the client never
computes a score, a VRAM figure or a confidence level of its own. The
confidence level of a pick is the level the source declared (`measured`,
`reported`, `extrapolated`, `formula` or `no data yet`), not a level this
module computes.

When the API has no data for the intent, it answers with an empty `picks`
list and the confidence floor it declared. The client reports that floor as
it came, and reports no pick at all.

Two things come from the source besides the numbers, and both are followed
here. The `source` of a pick is a path on the source's own site, so it
becomes a link the reader can open, not a string to guess. And a pool with
no measurement for the reader's machine is not the end of the answer: it is
the place where the reader can produce the measurement, so the widget says
so and says how.
"""

from dataclasses import dataclass

import httpx

API_URL = "https://api.bestmodel.run/v1/pick"

# The site the source lives on. The paths the source declares in its
# `evidence.source` are relative to it.
SOURCE_SITE = "https://www.bestmodel.run"

# Where the reader goes to measure a machine the pool has not measured.
# The probe is the door that needs no account: it signs what it measures
# and uploads it. The capture page is the door for a number that came
# from somewhere else, which the community then votes on.
CLI_URL = f"{SOURCE_SITE}/cli"
CAPTURE_URL = f"{SOURCE_SITE}/submit"
HARDWARE_URL = f"{SOURCE_SITE}/hardware"

VALID_INTENTS = ("audio", "chat", "image.generate", "vision")

# The confidence floor of a pool with no data. It is the level the API
# declares when it has nothing to say about the intent.
NO_DATA = "no data yet"


@dataclass(frozen=True)
class ModelPick:
    """One model the bestmodel pool recommends for a machine and an intent."""

    model_id: str
    hf_repo: str
    runtime: str
    vram_peak_gib: float | None
    perf_metric: str | None
    perf_value: float | None
    confidence: str
    n_runs: int | None
    source: str | None
    bits: int | None = None
    quant: str | None = None
    quality_eval_score: float | None = None
    quality_n_evals: int | None = None


@dataclass(frozen=True)
class PickResult:
    """The answer for one (intent, machine) pair."""

    intent: str
    gpu: str
    vram_gib: float
    snapshot_at: str | None
    picks: tuple[ModelPick, ...]
    confidence_floor: str | None


def source_url(source: str | None) -> str | None:
    """The address of the source's page about a measurement.

    The source declares where each number came from as a path on its own
    site (`/m/<model-id>?as=agent`). That path is turned into an address
    the reader can open. A path that is not one of the source's own is
    not turned into a link: the widget does not guess an address, and it
    does not send the reader to a host it cannot vouch for.
    """
    text = str(source or "").strip()
    if not text.startswith("/"):
        return None
    return SOURCE_SITE + text


def _as_float(value: object) -> float | None:
    """The value as a float, or None when it is missing or not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _as_int(value: object) -> int | None:
    """The value as an int, or None when it is missing or not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _as_mapping(value: object) -> dict:
    """The value as a dict, or an empty dict when it is not one."""
    return value if isinstance(value, dict) else {}


def _to_model_pick(item: dict) -> ModelPick:
    """One item of the `picks` list as a `ModelPick`.

    The confidence and the number of runs are copied as the source declared
    them. A field the source did not send stays None, so that the page can
    say it has no data instead of showing a zero.
    """
    perf = _as_mapping(item.get("perf"))
    evidence = _as_mapping(item.get("evidence"))
    quality = _as_mapping(item.get("quality"))
    return ModelPick(
        model_id=str(item.get("model_id") or ""),
        hf_repo=str(item.get("hf_repo") or ""),
        runtime=str(item.get("runtime") or ""),
        vram_peak_gib=_as_float(item.get("vram_peak_gib")),
        perf_metric=(str(perf["metric"]) if perf.get("metric") is not None else None),
        perf_value=_as_float(perf.get("value")),
        confidence=str(item.get("confidence") or ""),
        n_runs=_as_int(evidence.get("n_runs")),
        source=(str(evidence["source"]) if evidence.get("source") is not None else None),
        bits=_as_int(item.get("bits")),
        quant=(str(item["quant"]) if item.get("quant") else None),
        quality_eval_score=_as_float(quality.get("eval_score")),
        quality_n_evals=_as_int(quality.get("n_evals")),
    )


def _empty_result(intent: str, gpu: str, vram_gib: float) -> PickResult:
    """The result of a pool with no data for this intent."""
    return PickResult(
        intent=intent,
        gpu=gpu,
        vram_gib=float(vram_gib),
        snapshot_at=None,
        picks=(),
        confidence_floor=NO_DATA,
    )


def fetch_picks(
    intent: str,
    gpu: str,
    vram_gib: float,
    limit: int = 5,
    timeout: float = 10.0,
) -> PickResult:
    """Ask the bestmodel public API which models fit this machine.

    Returns the picks the API declared. When the API has no data for the
    intent it returns an empty `picks` tuple and the `confidence_floor` the
    API declared. It never invents a model and never raises on an API error:
    an unreachable API yields an empty result with `confidence_floor` set to
    "no data yet".
    """
    if intent not in VALID_INTENTS or not str(gpu).strip():
        # The API rejects an unknown intent or rig with a 400. The widget
        # never sends a request it knows is invalid.
        return _empty_result(intent, str(gpu), vram_gib)

    url = httpx.URL(
        API_URL,
        params={
            "intent": intent,
            "vram_gib": vram_gib,
            "gpu": gpu,
            "limit": limit,
        },
    )

    try:
        with httpx.Client() as client:
            response = client.get(url, timeout=timeout)
    except httpx.HTTPError:
        return _empty_result(intent, str(gpu), vram_gib)

    if response.status_code != 200:
        return _empty_result(intent, str(gpu), vram_gib)

    try:
        payload = response.json()
    except ValueError:
        return _empty_result(intent, str(gpu), vram_gib)

    if not isinstance(payload, dict):
        return _empty_result(intent, str(gpu), vram_gib)

    raw_picks = payload.get("picks") or []
    picks = tuple(
        _to_model_pick(item) for item in raw_picks if isinstance(item, dict)
    )

    floor = payload.get("confidence_floor")
    if floor is None and not picks:
        floor = NO_DATA

    reported_vram = _as_float(payload.get("vram_gib"))

    return PickResult(
        intent=str(payload.get("intent") or intent),
        gpu=str(payload.get("gpu") or gpu),
        vram_gib=reported_vram if reported_vram is not None else float(vram_gib),
        snapshot_at=(
            str(payload["snapshot_at"]) if payload.get("snapshot_at") else None
        ),
        picks=picks,
        confidence_floor=(str(floor) if floor is not None else None),
    )
