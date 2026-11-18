"""Tests of the curated list of the widget.

The widget appears only on the repositories that run a model. The list
is a judgement, and the tests check that the judgement is applied: the
entry of a repository that is not on the list is None, and an entry with
an intent the API does not know is ignored.
"""

from rb import model_widget


def test_a_repository_that_runs_a_model_has_an_entry():
    """The harness of a coding agent has the widget."""
    entry = model_widget.entry_for("anomalyco/opencode")

    assert entry is not None
    assert entry["reason"], "the entry says why the widget is there"
    assert "chat" in entry["intents"]
    assert entry["default_intent"] == "chat"


def test_a_repository_that_does_not_run_a_model_has_no_entry():
    """A deployment tool has no widget."""
    assert model_widget.entry_for("coollabsio/coolify") is None
    assert model_widget.entry_for("grafana/grafana") is None
    assert model_widget.entry_for("nobody/nothing") is None


def test_the_intents_are_the_ones_the_api_knows():
    """An intent the API does not accept is not offered."""
    entry = model_widget.entry_for("anomalyco/opencode")

    assert entry is not None
    for intent in entry["intents"]:
        assert intent in model_widget.VALID_INTENTS


def test_the_default_intent_is_one_of_the_intents():
    """The default is never outside the list."""
    for full_name in ("anomalyco/opencode", "dyad-sh/dyad", "n8n-io/n8n"):
        entry = model_widget.entry_for(full_name)
        assert entry is not None
        assert entry["default_intent"] in entry["intents"]


def test_the_labels_are_in_portuguese():
    """The switcher of the widget speaks the language of the page."""
    assert model_widget.intent_label("chat") == "texto"
    assert model_widget.intent_label("vision") == "visão"
    assert model_widget.intent_label("image.generate") == "imagem"
