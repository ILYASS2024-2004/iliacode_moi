"""Brique 4 - Schemas JSON stricts (appel outil vs reponse finale) pour guided_json vLLM."""

from __future__ import annotations

import json
import re
from typing import Any

OUTILS_AUTORISES = (
    "chercher_dans_depot",
    "lire_fichier",
    "lancer_tests",
    "analyser_code",
    "proposer_correction",
)

SCHEMA_ETAPE_AGENT: dict[str, Any] = {
    "oneOf": [
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "nom", "args"],
            "properties": {
                "type": {"const": "outil"},
                "nom": {"type": "string", "enum": list(OUTILS_AUTORISES)},
                "args": {"type": "object"},
            },
        },
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "texte", "sources"],
            "properties": {
                "type": {"const": "reponse"},
                "texte": {"type": "string"},
                "sources": {"type": "array", "items": {"type": "string"}},
            },
        },
    ]
}

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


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

    # Normalise la variante frequente {"outil": "chercher_dans_depot", "args": {...}}
    if "outil" in obj and obj.get("outil") in OUTILS_AUTORISES and "type" not in obj:
        return {
            "type": "outil",
            "nom": obj["outil"],
            "args": obj.get("args", {}) if isinstance(obj.get("args"), dict) else {},
        }

    kind = obj.get("type")
    if kind == "outil":
        nom = obj.get("nom") or obj.get("outil")
        args = obj.get("args", {})
        if nom not in OUTILS_AUTORISES:
            raise ValueError(f"Outil non autorise '{nom}'. Autorises : {OUTILS_AUTORISES}")
        if not isinstance(args, dict):
            raise ValueError("Le champ 'args' doit etre un objet JSON.")
        return {"type": "outil", "nom": nom, "args": args}

    if kind == "reponse":
        texte_rep = str(obj.get("texte", "")).strip()
        # Si le modele a encapsule un appel d'outil JSON dans "texte", on l'execute reellement !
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
                                "nom": nom_in,
                                "args": inner.get("args", {}) if isinstance(inner.get("args"), dict) else {},
                            }
                except json.JSONDecodeError:
                    pass
        sources = obj.get("sources", [])
        if not isinstance(sources, list):
            sources = [str(sources)]
        sources_clean = [str(s) for s in sources if str(s).strip()]
        return {"type": "reponse", "texte": texte_rep, "sources": sources_clean}

    raise ValueError(f"Type de decision invalide : {kind!r} (attendu 'outil' ou 'reponse').")
