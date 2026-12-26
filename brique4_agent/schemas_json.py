"""Brique 4 - Schemas JSON stricts (appel outil vs reponse finale) pour decodage contraint vLLM."""

from __future__ import annotations

import json
import re
from typing import Any

OUTILS_AUTORISES = (
    "lister_fichiers",
    "chercher_dans_depot",
    "lire_fichier",
    "lancer_tests",
    "analyser_code",
    "proposer_correction",
)

# Schema reduit utilise pour l'arret honnete (GenAI S6 p.25) quand max_tours est atteint
SCHEMA_REPONSE_FINALE: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "texte", "sources"],
    "properties": {
        "type": {"const": "reponse"},
        "texte": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}},
    },
}

SCHEMA_ETAPE_AGENT: dict[str, Any] = {
    "oneOf": [
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"const": "lister_fichiers"},
                "args": {
                    "type": "object",
                    "properties": {"chemin": {"type": "string"}},
                    "required": ["chemin"],
                },
            },
        },
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"const": "chercher_dans_depot"},
                "args": {
                    "type": "object",
                    "properties": {
                        "requete": {"type": "string"},
                        "top_k": {"type": "integer"},
                    },
                    "required": ["requete"],
                },
            },
        },
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"const": "lire_fichier"},
                "args": {
                    "type": "object",
                    "properties": {
                        "chemin": {"type": "string"},
                        "debut": {"type": "integer"},
                        "fin": {"type": "integer"},
                    },
                    "required": ["chemin"],
                },
            },
        },
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"const": "lancer_tests"},
                "args": {
                    "type": "object",
                    "properties": {"fichier_test": {"type": "string"}},
                    "required": ["fichier_test"],
                },
            },
        },
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"const": "analyser_code"},
                "args": {
                    "type": "object",
                    "properties": {"chemin": {"type": "string"}},
                    "required": ["chemin"],
                },
            },
        },
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"const": "proposer_correction"},
                "args": {
                    "type": "object",
                    "properties": {
                        "chemin": {"type": "string"},
                        "ancien_bloc": {"type": "string"},
                        "nouveau_bloc": {"type": "string"},
                    },
                    "required": ["chemin", "ancien_bloc", "nouveau_bloc"],
                },
            },
        },
        SCHEMA_REPONSE_FINALE,
    ]
}

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _extraire_args(obj: dict[str, Any]) -> dict[str, Any]:
    raw = obj.get("args")
    if raw is None:
        raw = obj.get("arguments", {})
    return raw if isinstance(raw, dict) else {}


def valider_decision_agent(brut: str | dict[str, Any]) -> dict[str, Any]:
    """Parse et valide strictement une etape JSON de l'Agent (outil ou reponse)."""
    if isinstance(brut, dict):
        obj = brut
    else:
        texte = (brut or "").strip()
        if texte.startswith("```"):
            texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte, flags=re.IGNORECASE | re.DOTALL).strip()
        try:
            obj = json.loads(texte)
        except json.JSONDecodeError:
            match = _JSON_BLOCK_RE.search(texte)
            if not match:
                return {"type": "reponse", "texte": texte, "sources": []}
            try:
                obj = json.loads(match.group(0))
            except json.JSONDecodeError:
                return {"type": "reponse", "texte": texte, "sources": []}

    if not isinstance(obj, dict):
        raise ValueError("La decision de l'agent doit etre un objet JSON.")

    # Variante GenAI S6 : {"outil": "...", "arguments": {...}} ou {"outil": "...", "args": {...}}
    if "outil" in obj and obj.get("outil") in OUTILS_AUTORISES and "type" not in obj:
        return {
            "type": "outil",
            "nom": str(obj["outil"]),
            "args": _extraire_args(obj),
        }

    # Variante GenAI S6 : {"reponse": "..."}
    if "reponse" in obj and "type" not in obj:
        sources = obj.get("sources", [])
        if not isinstance(sources, list):
            sources = [str(sources)]
        return {
            "type": "reponse",
            "texte": str(obj.get("reponse", "")).strip(),
            "sources": [str(s) for s in sources if str(s).strip()],
        }

    kind = obj.get("type")
    if kind == "outil":
        nom = obj.get("nom") or obj.get("outil")
        args = _extraire_args(obj)
        if nom not in OUTILS_AUTORISES:
            raise ValueError(f"Outil non autorise '{nom}'. Autorises : {OUTILS_AUTORISES}")
        return {"type": "outil", "nom": str(nom), "args": args}

    if kind == "reponse":
        texte_rep = str(obj.get("texte", obj.get("reponse", ""))).strip()
        # Si le modele a encapsule un appel d'outil JSON dans "texte", on l'execute reellement
        if any(outil in texte_rep for outil in OUTILS_AUTORISES):
            inner_match = _JSON_BLOCK_RE.search(texte_rep)
            if inner_match:
                try:
                    inner = json.loads(inner_match.group(0))
                    if isinstance(inner, dict):
                        nom_in = inner.get("nom") or inner.get("outil")
                        if nom_in in OUTILS_AUTORISES:
                            return {
                                "type": "outil",
                                "nom": str(nom_in),
                                "args": _extraire_args(inner),
                            }
                except json.JSONDecodeError:
                    pass
        sources = obj.get("sources", [])
        if not isinstance(sources, list):
            sources = [str(sources)]
        sources_clean = [str(s) for s in sources if str(s).strip()]
        return {"type": "reponse", "texte": texte_rep, "sources": sources_clean}

    raise ValueError(f"Type de decision invalide : {kind!r} (attendu 'outil' ou 'reponse').")
