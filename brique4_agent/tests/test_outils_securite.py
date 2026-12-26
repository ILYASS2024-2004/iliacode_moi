"""Tests unitaires Brique 4 - Securite des 5 outils (path traversal, ACL, timeout, diff)."""

from __future__ import annotations

import pytest

from brique4_agent.outils import executer_outil


def test_blocage_path_traversal() -> None:
    res = executer_outil("lire_fichier", {"chemin": "../../shared/config.py"}, role="admin")
    assert res["statut"] == "refuse_securite"

    res_abs = executer_outil("lire_fichier", {"chemin": "C:/Windows/win.ini"}, role="admin")
    assert res_abs["statut"] == "refuse_securite"


def test_respect_acl_sur_lire_fichier() -> None:
    res_stag = executer_outil("lire_fichier", {"chemin": "deploiement/acces_prod.md"}, role="stagiaire")
    assert res_stag["statut"] == "refuse_securite"

    res_admin = executer_outil("lire_fichier", {"chemin": "deploiement/acces_prod.md", "debut": 1, "fin": 10}, role="admin")
    assert res_admin["statut"] == "ok"
    assert res_admin["citation"] == "deploiement/acces_prod.md:1-10"


def test_lancer_tests_execute_pytest_et_detecte_echecs() -> None:
    res_ok = executer_outil("lancer_tests", {"fichier_test": "tests/test_cloture.py"}, role="testeur")
    assert res_ok["statut"] == "ok"
    assert res_ok["nb_passes"] > 0

    res_fail = executer_outil("lancer_tests", {"fichier_test": "tests/test_validation.py"}, role="testeur")
    assert res_fail["statut"] == "echecs_detectes"
    assert res_fail["nb_echecs"] == 5

    # Supporte aussi la syntaxe pytest node-id (fichier.py::nom_test) et le dossier tests/
    res_node = executer_outil(
        "lancer_tests",
        {"fichier_test": "tests/test_validation.py::test_montant_negatif_est_refuse"},
        role="testeur",
    )
    assert res_node["statut"] in {"ok", "echecs_detectes"}
    assert res_node["source"] == "tests/test_validation.py"

    res_all = executer_outil("lancer_tests", {"fichier_test": "tests"}, role="testeur")
    assert res_all["nb_passes"] > 0


def test_proposer_correction_ne_modifie_pas_le_disque() -> None:
    lecture = executer_outil("lire_fichier", {"chemin": "tickets/validation.py", "debut": 184, "fin": 191}, role="dev")
    assert lecture["statut"] == "ok"
    res_diff = executer_outil(
        "proposer_correction",
        {
            "chemin": "tickets/validation.py",
            "ancien_bloc": "    return montant <= plafond",
            "nouveau_bloc": "    return 0 <= montant <= plafond",
        },
        role="dev",
    )
    assert res_diff["statut"] == "ok"
    assert res_diff["disque_modifie"] is False
    assert "--- a/tickets/validation.py" in res_diff["diff"]


def test_outil_inconnu_interdit() -> None:
    with pytest.raises(ValueError):
        executer_outil("executer_shell", {"cmd": "rm -rf /"}, role="admin")


def test_lister_fichiers_respecte_acl_et_path_traversal() -> None:
    # Un stagiaire liste la racine sans jamais voir deploiement/
    res_stag = executer_outil("lister_fichiers", {"chemin": ""}, role="stagiaire")
    assert res_stag["statut"] == "ok"
    assert "tests/" in res_stag["dossiers"]
    assert "deploiement/" not in res_stag["dossiers"]
    assert res_stag["masques_acl"] >= 1

    # Un stagiaire ne peut pas lister deploiement/ directement
    res_deny = executer_outil("lister_fichiers", {"chemin": "deploiement"}, role="stagiaire")
    assert res_deny["statut"] == "refuse_securite"

    # Un admin voit deploiement/acces_prod.md
    res_admin = executer_outil("lister_fichiers", {"chemin": "deploiement"}, role="admin")
    assert res_admin["statut"] == "ok"
    assert "deploiement/acces_prod.md" in res_admin["fichiers"]

    # Path traversal bloque
    res_trav = executer_outil("lister_fichiers", {"chemin": "../../"}, role="admin")
    assert res_trav["statut"] == "refuse_securite"
