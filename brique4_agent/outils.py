"""Brique 4 - Executeur securise des 5 outils autorises avec garde-fous ACL & path traversal."""

from __future__ import annotations

import ast
import difflib
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from brique3_rag.chunker import charger_acl, roles_pour_chemin
from brique3_rag.rag_service import search_rag
from brique4_agent.schemas_json import OUTILS_AUTORISES
from shared.config import ACL_POLICY_PATH, BASE_DIR, DEPOT_DIR, ROLES_AUTORISES

PYTEST_TIMEOUT_S = 10


def verifier_chemin_securise(
    chemin: str,
    role: str,
    depot_dir: Path = DEPOT_DIR,
    acl_path: Path = ACL_POLICY_PATH,
) -> tuple[Path, str]:
    """Valide qu'un chemin reste strictement dans depot_dir (bloque '..', absolus, symlinks) et respecte ACL."""
    if role not in ROLES_AUTORISES:
        raise PermissionError(f"Role non autorise : {role}")
    if not chemin or "\x00" in chemin:
        raise ValueError("Chemin invalide.")

    brut = chemin.strip().replace("\\", "/")
    if brut.startswith("/") or re.match(r"^[A-Za-z]:", brut) or ".." in Path(brut).parts:
        raise PermissionError(f"Path traversal ou chemin absolu interdit : {chemin}")

    racine = depot_dir.resolve()
    cible = (racine / brut).resolve()
    try:
        rel = cible.relative_to(racine).as_posix()
    except ValueError as exc:
        raise PermissionError(f"Acces hors du depot interdit : {chemin}") from exc

    acl = charger_acl(acl_path)
    roles_ok = roles_pour_chemin(rel, acl)
    if role not in roles_ok:
        raise PermissionError(f"Acces ACL refuse pour le role '{role}' sur '{rel}'.")

    if not cible.is_file():
        raise FileNotFoundError(f"Fichier introuvable dans le depot : {rel}")
    return cible, rel


def _outil_chercher_dans_depot(args: dict[str, Any], role: str) -> dict[str, Any]:
    requete = str(args.get("requete") or args.get("query") or "").strip()
    top_k = max(1, min(10, int(args.get("top_k", 3))))
    if not requete:
        raise ValueError("Parametre 'requete' obligatoire.")
    res = search_rag(requete, role=role, top_k=top_k)
    return {"statut": "ok", **res}


def _outil_lire_fichier(args: dict[str, Any], role: str) -> dict[str, Any]:
    chemin = str(args.get("chemin", ""))
    debut = max(1, int(args.get("debut", 1)))
    fin = max(debut, int(args.get("fin", debut + 119)))
    cible, rel = verifier_chemin_securise(chemin, role=role)

    lignes = cible.read_text(encoding="utf-8", errors="replace").splitlines()
    fin_reelle = min(len(lignes), fin)
    extrait = [f"{i:4d} | {lignes[i - 1]}" for i in range(debut, fin_reelle + 1)]
    return {
        "statut": "ok",
        "source": rel,
        "lignes": [debut, fin_reelle],
        "citation": f"{rel}:{debut}-{fin_reelle}",
        "total_lignes": len(lignes),
        "contenu": "\n".join(extrait),
    }


def _outil_lancer_tests(args: dict[str, Any], role: str) -> dict[str, Any]:
    fichier_test = str(args.get("fichier_test") or "tests/test_validation.py").strip()
    timeout = min(PYTEST_TIMEOUT_S, max(1, int(args.get("timeout", PYTEST_TIMEOUT_S))))
    cible, rel = verifier_chemin_securise(fichier_test, role=role)

    if not rel.startswith("tests/") or not rel.endswith(".py"):
        raise PermissionError("lancer_tests est borne strictement aux fichiers Python de tests/.")

    env = dict(os.environ)
    env["PYTHONPATH"] = str(BASE_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", str(cible), "-q", "--tb=short", "--no-header"],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(BASE_DIR),
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "statut": "timeout",
            "source": rel,
            "code_retour": -1,
            "sortie": f"Timeout depasse ({timeout}s) lors de l'execution de {rel}.",
        }

    sortie = (proc.stdout + "\n" + proc.stderr).strip()
    m_pass = re.search(r"(\d+)\s+passed", sortie)
    m_fail = re.search(r"(\d+)\s+failed", sortie)
    return {
        "statut": "ok" if proc.returncode == 0 else "echecs_detectes",
        "source": rel,
        "code_retour": proc.returncode,
        "nb_passes": int(m_pass.group(1)) if m_pass else 0,
        "nb_echecs": int(m_fail.group(1)) if m_fail else 0,
        "sortie": sortie[-3000:],
    }


def _outil_analyser_code(args: dict[str, Any], role: str) -> dict[str, Any]:
    chemin = str(args.get("chemin", ""))
    cible, rel = verifier_chemin_securise(chemin, role=role)
    if cible.suffix != ".py":
        raise ValueError("analyser_code s'applique uniquement aux fichiers Python (.py).")

    contenu = cible.read_text(encoding="utf-8", errors="replace")
    lignes = contenu.splitlines()
    try:
        arbre = ast.parse(contenu)
    except SyntaxError as exc:
        return {
            "statut": "erreur_syntaxe",
            "source": rel,
            "erreur": f"SyntaxError ligne {exc.lineno}: {exc.msg}",
        }

    fonctions = [
        {"nom": n.name, "debut": n.lineno, "fin": n.end_lineno or n.lineno, "docstring": bool(ast.get_docstring(n))}
        for n in ast.walk(arbre)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    classes = [n.name for n in ast.walk(arbre) if isinstance(n, ast.ClassDef)]
    return {
        "statut": "ok",
        "source": rel,
        "total_lignes": len(lignes),
        "nb_fonctions": len(fonctions),
        "nb_classes": len(classes),
        "fonctions": fonctions[:30],
    }


def _outil_proposer_correction(args: dict[str, Any], role: str) -> dict[str, Any]:
    chemin = str(args.get("chemin", ""))
    ancien_bloc = str(args.get("ancien_bloc", ""))
    nouveau_bloc = str(args.get("nouveau_bloc", ""))
    cible, rel = verifier_chemin_securise(chemin, role=role)

    if not ancien_bloc:
        raise ValueError("Parametre 'ancien_bloc' obligatoire pour generer un diff.")

    original = cible.read_text(encoding="utf-8")
    if ancien_bloc not in original:
        return {
            "statut": "erreur",
            "source": rel,
            "erreur": "Le bloc 'ancien_bloc' est introuvable dans le fichier (aucune ecriture disque effectuee).",
        }

    modifie = original.replace(ancien_bloc, nouveau_bloc, 1)
    diff_lignes = list(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            modifie.splitlines(keepends=True),
            fromfile=f"a/{rel}",
            tofile=f"b/{rel}",
            n=3,
        )
    )
    return {
        "statut": "ok",
        "source": rel,
        "disque_modifie": False,
        "diff": "".join(diff_lignes),
    }


_DISPATCH = {
    "chercher_dans_depot": _outil_chercher_dans_depot,
    "lire_fichier": _outil_lire_fichier,
    "lancer_tests": _outil_lancer_tests,
    "analyser_code": _outil_analyser_code,
    "proposer_correction": _outil_proposer_correction,
}


def executer_outil(nom: str, args: dict[str, Any], role: str) -> dict[str, Any]:
    """Execute strictement l'un des 5 outils autorises avec verification ACL et gestion d'erreurs propre."""
    if nom not in OUTILS_AUTORISES:
        raise ValueError(f"Outil inconnu ou interdit : '{nom}'. Autorises : {OUTILS_AUTORISES}")
    try:
        return _DISPATCH[nom](args or {}, role)
    except PermissionError as exc:
        return {"statut": "refuse_securite", "erreur": str(exc)}
    except (FileNotFoundError, ValueError) as exc:
        return {"statut": "erreur", "erreur": str(exc)}
