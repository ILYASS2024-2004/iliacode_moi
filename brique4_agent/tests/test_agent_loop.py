"""Tests unitaires Brique 4 - Boucle multi-tours ReAct (lancer_tests -> lire_fichier -> reponse)."""

from __future__ import annotations

import json
from typing import Any

from brique4_agent.agent import run_agent


def test_boucle_agent_multi_tours_complete() -> None:
    etapes = [
        json.dumps({"type": "outil", "nom": "lancer_tests", "args": {"fichier_test": "tests/test_validation.py"}}),
        json.dumps({"type": "outil", "nom": "lire_fichier", "args": {"chemin": "tickets/validation.py", "debut": 185, "fin": 195}}),
        json.dumps(
            {
                "type": "reponse",
                "texte": "Le test test_montant_negatif_est_refuse echoue dans valider_montant_remboursement.",
                "sources": ["tickets/validation.py:185-189"],
            }
        ),
    ]
    index = {"i": 0}

    def fake_llm(messages: list[dict[str, str]], schema: dict[str, Any] | None) -> str:
        assert schema is not None
        out = etapes[index["i"]]
        index["i"] += 1
        return out

    evenements: list[dict[str, Any]] = []
    res = run_agent(
        query="Pourquoi test_validation echoue ?",
        role="dev",
        llm_fn=fake_llm,
        on_event=evenements.append,
    )
    assert set(res.keys()) == {"reponse", "sources", "outils_utilises", "diff_propose"}
    assert "valider_montant_remboursement" in res["reponse"]
    assert "tickets/validation.py:185-189" in res["sources"]
    assert [o["nom"] for o in res["outils_utilises"]] == ["lancer_tests", "lire_fichier"]
    assert any(e["event"] == "final_answer" for e in evenements)


def test_question_generique_sans_rag_ni_sources() -> None:
    def fake_llm(messages: list[dict[str, str]], schema: dict[str, Any] | None) -> str:
        return json.dumps({"type": "reponse", "texte": "```python\ndef saluer():\n    return 'hello'\n```", "sources": []})

    res = run_agent(query="Ecris une fonction qui retourne hello", role="dev", llm_fn=fake_llm)
    assert res["outils_utilises"] == []
    assert res["sources"] == []


def test_arret_honnete_apres_max_tours() -> None:
    appels = {"n": 0}

    def fake_llm(messages: list[dict[str, str]], schema: dict[str, Any] | None) -> str:
        appels["n"] += 1
        # Au dernier appel (arret honnete), le schema n'autorise que 'reponse' (pas de oneOf)
        if schema and "oneOf" not in schema:
            return json.dumps(
                {
                    "type": "reponse",
                    "texte": "Synthese finale apres inspection du dossier tests.",
                    "sources": [],
                }
            )
        return json.dumps({"outil": "lister_fichiers", "arguments": {"chemin": "tests" if appels["n"] == 1 else "tickets"}})

    res = run_agent(query="Liste tous les fichiers", role="dev", llm_fn=fake_llm, max_tours=2)
    assert "Synthese finale" in res["reponse"]
    assert [o["nom"] for o in res["outils_utilises"]] == ["lister_fichiers", "lister_fichiers"]
