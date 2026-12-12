"""Draf narasi Laporan Model oleh AI, dengan klien Claude tiruan (tanpa panggilan jaringan)."""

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
    r = client.post(f"/api/analyses/{a['id']}/model-report/draft", json={"section": "abstrak"})
    assert r.status_code == 503


def test_draft_sends_summary_not_raw_data(client, dataset_id, mobi_syntax, fake):
    a = _analysis(client, dataset_id, mobi_syntax)
    assert client.get("/api/models/report-template").json()["ai_enabled"] is True
    info = {
        "title": "Model Uji",
        "constructs": [{"code": "Image", "name": "Citra perusahaan"}],
        "sections": {"latar_belakang": "Latar belakang dari peneliti."},
    }
    r = client.post(
        f"/api/analyses/{a['id']}/model-report/draft",
        json={"section": "abstrak", "instruction": "maksimal 200 kata", "info": info},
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
        "Latar belakang dari peneliti.",
        "Hasil uji hipotesis",
        "maksimal 200 kata",
        "Abstraksi",
    ]:
        assert expected in prompt, expected
    # Bahan AI hanya ringkasan tingkat konstruk: tidak ada data indikator per responden.
    assert "IMAG1" not in prompt and "CUSA1" not in prompt


def test_refusal_and_unknown_section(client, dataset_id, mobi_syntax, fake):
    a = _analysis(client, dataset_id, mobi_syntax)
    r = client.post(f"/api/analyses/{a['id']}/model-report/draft", json={"section": "tidak_ada"})
    assert r.status_code == 422
    fake.stop_reason = "refusal"
    r = client.post(f"/api/analyses/{a['id']}/model-report/draft", json={"section": "abstrak"})
    assert r.status_code == 422
