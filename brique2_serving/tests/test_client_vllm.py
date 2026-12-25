"""Tests unitaires Brique 2 - client_vllm.py (formulaire, reglages.json, 401, streaming)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from brique2_serving import client_vllm


def test_charger_reglages_4_types() -> None:
    for kind in ("fonction", "tests", "explication", "agent_outil"):
        reg = client_vllm.charger_reglage(kind)
        assert 0.0 <= reg["temperature"] <= 1.0
        assert 0.5 <= reg["top_p"] <= 1.0
        assert reg["max_tokens"] > 0
    assert client_vllm.charger_reglage("agent_outil")["temperature"] <= 0.2


def test_formulaire_inclut_guided_json_et_stop_token() -> None:
    schema = {"type": "object", "properties": {"type": {"type": "string"}}}
    payload = client_vllm.formulaire(
        messages=[{"role": "user", "content": "test"}],
        type_demande="agent_outil",
        schema_json=schema,
        modele="iliacode",
    )
    assert payload["model"] == "iliacode"
    assert payload["temperature"] == client_vllm.charger_reglage("agent_outil")["temperature"]
    assert payload["guided_json"] == schema
    assert payload["stop_token_ids"] == [151645]


def test_construire_entetes_refuse_cle_vide() -> None:
    with pytest.raises(PermissionError):
        client_vllm.construire_entetes(cle_api="")


def test_demander_refus_401_si_cle_invalide(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_post(self: Any, url: str, headers: dict, json: dict) -> httpx.Response:
        return httpx.Response(401, json={"error": "Unauthorized"})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    with pytest.raises(PermissionError, match="401"):
        client_vllm.demander(
            messages=[{"role": "user", "content": "ping"}],
            cle_api="mauvaise-cle",
            url_base="http://fake-vllm/v1",
        )


def test_demander_retourne_contenu_avec_cle_valide(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_post(self: Any, url: str, headers: dict, json: dict) -> httpx.Response:
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Reponse OK"}, "finish_reason": "stop"}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    out = client_vllm.demander(
        messages=[{"role": "user", "content": "Bonjour"}],
        type_demande="fonction",
        cle_api="secret-test-key",
        url_base="http://fake-vllm/v1",
    )
    assert out == "Reponse OK"
    assert captured["headers"]["Authorization"] == "Bearer secret-test-key"
    assert captured["url"] == "http://fake-vllm/v1/chat/completions"
    assert captured["json"]["temperature"] == client_vllm.charger_reglage("fonction")["temperature"]
