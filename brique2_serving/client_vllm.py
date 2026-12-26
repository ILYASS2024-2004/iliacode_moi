"""Brique 2 - Client HTTP securise vers le serveur vLLM Colab (reglages.json + streaming + guided_json)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx

from shared.config import CLE_ILIACODE, REGLAGES_PATH, URL_COLAB_VLLM, VLLM_MODEL_NAME

STOP_TOKEN_ID_QWEN = 151645  # <|im_end|>
_CACHE_MODELE_BASE: dict[str, str | None] = {"url": None, "model": None}


def obtenir_modele_base(url_base: str | None = None, cle_api: str | None = None) -> str:
    """Detecte automatiquement le modele de base servi par vLLM (moteur_darija_gptq sans le LoRA etroit iliacode).

    Utile pour les explications detaillees, le dialogue Darija/AR, la memoire et la boucle ReAct :
    vLLM sert simultanement le moteur Darija complet (base) et l'adaptateur LoRA 'iliacode'.
    """
    base = (url_base or URL_COLAB_VLLM).rstrip("/")
    if _CACHE_MODELE_BASE["url"] == base and _CACHE_MODELE_BASE["model"]:
        return _CACHE_MODELE_BASE["model"]
    sante = verifier_sante_vllm(url_base=base, cle_api=cle_api, timeout=2.5)
    models = sante.get("models") or []
    # Choisit le modele de base (non 'iliacode') s'il est disponible sur vLLM
    for m in models:
        if m and m != VLLM_MODEL_NAME:
            _CACHE_MODELE_BASE["url"] = base
            _CACHE_MODELE_BASE["model"] = str(m)
            return str(m)
    return VLLM_MODEL_NAME


def charger_tous_reglages() -> dict[str, dict[str, Any]]:
    """Lit brique1_nlp/reglages.json."""
    if not REGLAGES_PATH.is_file():
        return {
            "fonction": {"temperature": 0.2, "top_p": 0.95, "max_tokens": 512},
            "tests": {"temperature": 0.6, "top_p": 0.95, "max_tokens": 640},
            "explication": {"temperature": 0.7, "top_p": 0.95, "max_tokens": 512},
            "agent_outil": {"temperature": 0.1, "top_p": 0.95, "max_tokens": 512},
        }
    return json.loads(REGLAGES_PATH.read_text(encoding="utf-8"))


def charger_reglage(type_demande: str) -> dict[str, Any]:
    """Retourne le reglage temperature/top_p correspondant au type de demande."""
    tous = charger_tous_reglages()
    reg = tous.get(type_demande) or tous.get("fonction") or {"temperature": 0.2, "top_p": 0.95}
    top_p = reg.get("top_p", reg.get("p_noyau", 0.95))
    return {
        "temperature": float(reg.get("temperature", 0.2)),
        "top_p": float(top_p),
        "max_tokens": max(768, int(reg.get("max_tokens", 1024))),
    }


def construire_entetes(cle_api: str | None = None) -> dict[str, str]:
    """Construit les en-tetes HTTP avec authentification Bearer obligatoire."""
    cle = CLE_ILIACODE if cle_api is None else cle_api
    if not cle or not cle.strip():
        raise PermissionError("401 Unauthorized : CLE_ILIACODE manquante dans .env")
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cle.strip()}",
    }


def formulaire(
    messages: list[dict[str, str]],
    type_demande: str = "fonction",
    schema_json: dict[str, Any] | None = None,
    modele: str | None = None,
    max_tokens: int | None = None,
    temperature_override: float | None = None,
    stream: bool = False,
    seed: int = 0,
) -> dict[str, Any]:
    """Construit le corps JSON OpenAI-compatible pour vLLM en lisant reglages.json."""
    reg = charger_reglage(type_demande)
    corps: dict[str, Any] = {
        "model": modele or VLLM_MODEL_NAME,
        "messages": messages,
        "temperature": reg["temperature"] if temperature_override is None else float(temperature_override),
        "top_p": reg["top_p"],
        "max_tokens": reg["max_tokens"] if max_tokens is None else int(max_tokens),
        "seed": seed,
        "stream": stream,
        "stop_token_ids": [STOP_TOKEN_ID_QWEN],
    }
    if schema_json is not None:
        # Compatible vLLM guided_json + OpenAI structured outputs
        corps["guided_json"] = schema_json
        corps["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "iliacode_step", "schema": schema_json},
        }
    return corps


def demander(
    messages: list[dict[str, str]],
    type_demande: str = "fonction",
    schema_json: dict[str, Any] | None = None,
    modele: str | None = None,
    max_tokens: int | None = None,
    temperature_override: float | None = None,
    url_base: str | None = None,
    cle_api: str | None = None,
    timeout: float = 120.0,
) -> str:
    """Envoie une requete synchrone a vLLM et retourne le texte genere."""
    headers = construire_entetes(cle_api=cle_api)
    payload = formulaire(
        messages=messages,
        type_demande=type_demande,
        schema_json=schema_json,
        modele=modele,
        max_tokens=max_tokens,
        temperature_override=temperature_override,
        stream=False,
    )
    endpoint = f"{(url_base or URL_COLAB_VLLM).rstrip('/')}/chat/completions"

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(endpoint, headers=headers, json=payload)
        if resp.status_code == 401:
            raise PermissionError("401 Unauthorized : cle CLE_ILIACODE refusee par vLLM")
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"])


def demander_stream(
    messages: list[dict[str, str]],
    type_demande: str = "explication",
    schema_json: dict[str, Any] | None = None,
    modele: str | None = None,
    max_tokens: int | None = None,
    url_base: str | None = None,
    cle_api: str | None = None,
    timeout: float = 120.0,
) -> Iterator[str]:
    """Streame les morceaux de texte (SSE) depuis le serveur vLLM Colab."""
    headers = construire_entetes(cle_api=cle_api)
    payload = formulaire(
        messages=messages,
        type_demande=type_demande,
        schema_json=schema_json,
        modele=modele,
        max_tokens=max_tokens,
        stream=True,
    )
    endpoint = f"{(url_base or URL_COLAB_VLLM).rstrip('/')}/chat/completions"

    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", endpoint, headers=headers, json=payload) as resp:
            if resp.status_code == 401:
                raise PermissionError("401 Unauthorized : cle CLE_ILIACODE refusee par vLLM")
            resp.raise_for_status()
            for ligne in resp.iter_lines():
                if not ligne or not ligne.startswith("data:"):
                    continue
                brut = ligne[len("data:") :].strip()
                if brut == "[DONE]":
                    break
                try:
                    event = json.loads(brut)
                    delta = event["choices"][0].get("delta", {}).get("content", "")
                    if delta:
                        yield delta
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue


def verifier_sante_vllm(url_base: str | None = None, cle_api: str | None = None, timeout: float = 5.0) -> dict[str, Any]:
    """Verifie la joignabilite du serveur vLLM Colab (/models)."""
    base = (url_base or URL_COLAB_VLLM).rstrip("/")
    try:
        headers = construire_entetes(cle_api=cle_api)
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base}/models", headers=headers)
            if resp.status_code == 200:
                models = [m.get("id") for m in resp.json().get("data", [])]
                return {"online": True, "status_code": 200, "models": models, "url": base}
            return {"online": False, "status_code": resp.status_code, "models": [], "url": base}
    except Exception as exc:
        return {"online": False, "error": str(exc), "models": [], "url": base}
