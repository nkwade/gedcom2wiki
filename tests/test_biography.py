from types import SimpleNamespace

import pytest

ollama = pytest.importorskip("ollama")

from gedcom2wiki import biography  # noqa: E402


@pytest.fixture
def pulled(monkeypatch) -> list[str]:
    models: list[str] = []
    monkeypatch.setattr(ollama, "pull", models.append)
    return models


def fail_with(error: Exception):
    def call(*args, **kwargs):
        raise error

    return call


def test_context_describes_life_and_family(royal_tree):
    text = biography.gather_context(royal_tree.persons["@I1@"], royal_tree)
    assert "Subject: Victoria Hanover" in text
    assert "Birth: 24 MAY 1819" in text
    assert "Husband: Albert Augustus Charles" in text
    assert "Marriage Date: 10 FEB 1840" in text


def test_context_handles_missing_relatives(edge_tree):
    for person in edge_tree.persons.values():
        assert biography.gather_context(person, edge_tree)


def test_context_is_clear_about_deaths_without_a_date(edge_tree):
    context = biography.gather_context(edge_tree.persons["@I2@"], edge_tree)
    assert "Death: Deceased, date unknown" in context
    context = biography.gather_context(edge_tree.persons["@I1@"], edge_tree)
    assert "Death: Not recorded" in context


def test_missing_model_is_downloaded(monkeypatch, pulled):
    monkeypatch.setattr(ollama, "show", fail_with(ollama.ResponseError("none", 404)))
    biography.prepare("some-model")
    assert pulled == ["some-model"]


def test_ollama_not_running(monkeypatch, pulled):
    monkeypatch.setattr(ollama, "show", fail_with(ConnectionError("refused")))
    with pytest.raises(biography.BiographyError, match="refused"):
        biography.prepare("some-model")
    assert pulled == []


def test_generate_bio(monkeypatch, edge_tree):
    person = edge_tree.persons["@I2@"]
    reply = SimpleNamespace(response="Bob was born.")
    monkeypatch.setattr(ollama, "generate", lambda **kwargs: reply)
    assert biography.generate_bio(person, edge_tree, "m") == "Bob was born."

    monkeypatch.setattr(ollama, "generate", fail_with(ollama.ResponseError("busy")))
    assert biography.generate_bio(person, edge_tree, "m") is None
