"""Analisis AI untuk Laporan Lengkap, dengan klien AI tiruan (tanpa panggilan jaringan)."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from app import ai_draft


class FakeMessages:
    def __init__(self, reply: str, stop_reason: str = "end_turn"):
        self.reply, self.stop_reason, self.calls = reply, stop_reason, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            model=kwargs["model"],
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text=self.reply),
            ],
        )


@pytest.fixture
def fake(monkeypatch):
    msgs = FakeMessages("Paragraf draf.\n\n- butir")
    monkeypatch.setattr(ai_draft, "settings", replace(ai_draft.settings, anthropic_api_key="x"))
    monkeypatch.setattr(
        ai_draft, "_get_client", lambda: SimpleNamespace(beta=SimpleNamespace(messages=msgs))
    )
    return msgs


def _analysis(client, dataset_id, syntax):
    r = client.post(
        "/api/analyses/bootstrap",
        json={"dataset_id": dataset_id, "model": {"syntax": syntax}, "n_boot": 30, "seed": 1},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_disabled_without_key(client, dataset_id, mobi_syntax, monkeypatch):
    monkeypatch.setattr(ai_draft, "settings", replace(ai_draft.settings, anthropic_api_key=""))
    a = _analysis(client, dataset_id, mobi_syntax)
    assert client.get("/api/models/report-template").json()["ai_enabled"] is False
    r = client.post(f"/api/analyses/{a['id']}/full-report/draft", json={"section": "ringkasan"})
    assert r.status_code == 503


def test_draft_sends_summary_not_raw_data(client, dataset_id, mobi_syntax, fake):
    a = _analysis(client, dataset_id, mobi_syntax)
    assert client.get("/api/models/report-template").json()["ai_enabled"] is True
    info = {
        "title": "Model Uji",
        "background": "Latar belakang dari peneliti.",
        "ai_notes": "untuk pembaca pemda",
        "constructs": [{"code": "Image", "name": "Citra perusahaan", "definition": "Persepsi"}],
        "sections": {"pendahuluan": "Pendahuluan dari peneliti."},
    }
    r = client.post(
        f"/api/analyses/{a['id']}/full-report/draft",
        json={"section": "analisis_struktural", "instruction": "maksimal 200 kata", "info": info},
    )
    assert r.status_code == 200, r.text
    assert r.json()["text"] == "Paragraf draf.\n\n- butir"
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    prompt = call["messages"][0]["content"]
    for expected in [
        "Model Uji",
        "Citra perusahaan",
        "Persepsi",
        "Latar belakang dari peneliti.",
        "Pendahuluan dari peneliti.",
        "Hasil uji hipotesis",
        "Statistik deskriptif",
        "maksimal 200 kata",
        "untuk pembaca pemda",
        "Analisis Model Struktural",
    ]:
        assert expected in prompt, expected
    # Fokus bagian: hasil model struktural muncul sebelum kelompok lain.
    assert prompt.index("## Evaluasi model struktural") < prompt.index("## Statistik deskriptif")


def test_refusal_and_unknown_section(client, dataset_id, mobi_syntax, fake):
    a = _analysis(client, dataset_id, mobi_syntax)
    r = client.post(f"/api/analyses/{a['id']}/full-report/draft", json={"section": "tidak_ada"})
    assert r.status_code == 422
    fake.stop_reason = "refusal"
    r = client.post(f"/api/analyses/{a['id']}/full-report/draft", json={"section": "ringkasan"})
    assert r.status_code == 422


@pytest.mark.parametrize(
    ("ant", "oai", "choice", "expected"),
    [
        ("", "", "auto", None),
        ("sk-ant-abc", "", "auto", "anthropic"),
        ("", "sk-proj-abc", "auto", "openai"),
        ("sk-proj-abc", "", "auto", "openai"),  # kunci OpenAI salah tempat tetap dikenali
        ("sk-ant-abc", "sk-proj-abc", "auto", "anthropic"),
        ("sk-ant-abc", "sk-proj-abc", "openai", "openai"),
        ("", "sk-proj-abc", "anthropic", None),
    ],
)
def test_provider_selection(monkeypatch, ant, oai, choice, expected):
    monkeypatch.setattr(
        ai_draft,
        "settings",
        replace(
            ai_draft.settings,
            anthropic_api_key=ant,
            openai_api_key=oai,
            ai_provider=choice,
            ai_model="",
        ),
    )
    assert ai_draft.provider() == expected
    if expected:
        assert ai_draft.model_name() == ai_draft.DEFAULT_MODELS[expected]


class FakeResponses:
    def __init__(self, reject_reasoning: bool = False, missing: tuple[str, ...] = ()):
        self.calls, self.reject_reasoning, self.missing = [], reject_reasoning, missing

    def create(self, **kwargs):
        import httpx
        import openai

        self.calls.append(kwargs)
        if kwargs["model"] in self.missing:
            req = httpx.Request("POST", "https://api.openai.com/v1/responses")
            raise openai.NotFoundError(
                "model not found", response=httpx.Response(404, request=req), body=None
            )
        if self.reject_reasoning and "reasoning" in kwargs:
            req = httpx.Request("POST", "https://api.openai.com/v1/responses")
            raise openai.BadRequestError(
                "Unsupported parameter: 'reasoning.effort'",
                response=httpx.Response(400, request=req),
                body=None,
            )
        return SimpleNamespace(
            output_text="Draf OpenAI.", model=kwargs["model"], status="completed"
        )


@pytest.mark.parametrize("reject", [False, True])
def test_openai_provider(client, dataset_id, mobi_syntax, monkeypatch, reject):
    fake = FakeResponses(reject_reasoning=reject)
    monkeypatch.setattr(
        ai_draft,
        "settings",
        replace(ai_draft.settings, anthropic_api_key="", openai_api_key="sk-proj-x", ai_model=""),
    )
    monkeypatch.setattr(ai_draft, "_get_openai", lambda: SimpleNamespace(responses=fake))
    a = _analysis(client, dataset_id, mobi_syntax)
    tpl = client.get("/api/models/report-template").json()
    assert tpl["ai_enabled"] is True and tpl["ai_provider"] == "openai"
    r = client.post(f"/api/analyses/{a['id']}/full-report/draft", json={"section": "ringkasan"})
    assert r.status_code == 200, r.text
    assert r.json()["text"] == "Draf OpenAI."
    call = fake.calls[-1]
    assert call["model"] == "gpt-6.3-astra" and call["store"] is False
    assert "Hasil uji hipotesis" in call["input"] and "Bahasa Indonesia" in call["instructions"]
    assert ("reasoning" in call) is (not reject)


def test_openai_model_names_and_fallback(client, dataset_id, mobi_syntax, monkeypatch):
    fake = FakeResponses(missing=("gpt-6.2-sol",))
    monkeypatch.setattr(
        ai_draft,
        "settings",
        replace(
            ai_draft.settings,
            anthropic_api_key="",
            openai_api_key="sk-proj-x",
            ai_model="",
            openai_model="gpt-6.2-sol",
            openai_fallback_models=("gpt-6.2-sol", "gpt-5.6-luna"),
        ),
    )
    monkeypatch.setattr(ai_draft, "_get_openai", lambda: SimpleNamespace(responses=fake))
    assert ai_draft.openai_models() == ["gpt-6.2-sol", "gpt-5.6-luna"]
    a = _analysis(client, dataset_id, mobi_syntax)
    r = client.post(f"/api/analyses/{a['id']}/full-report/draft", json={"section": "ringkasan"})
    assert r.status_code == 200, r.text
    assert r.json()["model"] == "gpt-5.6-luna"
    assert "model cadangan gpt-5.6-luna" in r.json()["warnings"][0]
    assert [c["model"] for c in fake.calls] == ["gpt-6.2-sol", "gpt-5.6-luna"]
    fake.missing = ("gpt-6.2-sol", "gpt-5.6-luna")
    r = client.post(f"/api/analyses/{a['id']}/full-report/draft", json={"section": "ringkasan"})
    assert r.status_code == 502 and "gpt-5.6-luna" in r.json()["error"]["messages"][0]
