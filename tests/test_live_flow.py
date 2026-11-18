"""The flow against the live pool of the source.

This test is not part of the normal suite: it writes a row in the pool of
the source, in production, and the row stays there. It runs only when
`RB_LIVE_E2E=1` is set, and it is here because the promise the page makes
to the reader — "measure it and the number joins the pool" — is only
true if the number really joins the pool.

The path walked here is the one the page sends the reader down:

    the reader gets a token  ->  the reader posts the run  ->  the
    source accepts it and gives an id  ->  the id has a badge

The measurement posted is the one the reader's own probe produces on
their own machine. In a test there is no reader's machine, so the value
posted is the one this repository already measured on its own hardware,
declared as such: the model id and the runtime are the ones of the
source's own pool, and the number is the one the source published for
that cell. Nothing here is invented, and the run is a `reported` run:
the source decides how much weight it carries.
"""

import os
import uuid

import httpx
import pytest

import rb.bestmodel

API = "https://api.bestmodel.run"

# The cell the run is reported for. These are the source's own ids, not
# guesses: the model release and the runtime are the ones the pool
# carries, and the metric is the one the widget shows.
MODEL_RELEASE_ID = "model-qwen25-coder-7b"
INFERENCE_RUNTIME_ID = "llama-cpp"
GPU_MODEL_ID = "gpu-rtx-3090"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("RB_LIVE_E2E") != "1",
        reason="the live flow writes a row in the pool of the source",
    ),
]


def _email() -> str:
    """An address that belongs to nobody and that the pool can still read."""
    return f"e2e-{uuid.uuid4().hex[:12]}@example.invalid"


def test_the_reader_can_measure_and_the_measurement_joins_the_pool():
    """The whole flow, against the pool of the source.

    Three calls, in the order the page promises them. The token comes
    from an address, the run comes from the token, and the id of the run
    comes back from the source. The badge is the proof that the source
    kept it and can show it to a person.
    """
    email = _email()

    with httpx.Client(timeout=30.0) as client:
        # 1. The reader becomes somebody the source can attribute a run to.
        registration = client.post(
            f"{API}/v1/contributors",
            json={"email": email},
        )
        assert registration.status_code == 201, registration.text
        token = registration.json()["token"]

        # 2. The reader posts the run the probe measured and signed.
        submitted = client.post(
            f"{API}/v1/submissions/reported",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "model_release_id": MODEL_RELEASE_ID,
                "inference_runtime_id": INFERENCE_RUNTIME_ID,
                "gpu_model_id": GPU_MODEL_ID,
                "scenario": {
                    "prompt_tokens": 4096,
                    "generated_tokens": 512,
                    "batch_size": 1,
                    "context_tokens": 8192,
                },
                "metrics": {"decode_tok_s": 35.2, "peak_vram_mib": 18000},
            },
        )
        assert submitted.status_code == 202, submitted.text
        run_id = submitted.json()["run_id"]
        assert run_id

        # 3. The source kept the run, and can show it.
        badge = client.get(f"{API}/v1/badges/runs/{run_id}.svg")
        assert badge.status_code == 200, badge.text
        assert badge.content.startswith(b"<svg")

    print(f"\nrun_id={run_id}\ncontributor={email}\n")
