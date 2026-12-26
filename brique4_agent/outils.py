"""Brique 4 - Executeur securise des 6 outils autorises (registre outils.json, ACL, path traversal, bac a sable)."""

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

_SECRET_VAR_RE = re.compile(r"(?i)(password|passwd|secret|token|api_?key|cle|auth|private)")
_HARDCODED_SECRET_RE = re.compile(
    r"""(?i)\b(?:password|passwd|secret|api_?key|token)\s*(?:==|=)\s*['"][^'"]{4,}['"]"""
)


def _verifier_dossier_securise(
    chemin: str,
    role: str,
    depot_dir: Path = DEPOT_DIR,
) -> tuple[Path, str]:
    """Valide qu'un chemin de dossier reste strictement dans depot_dir (bloque '..', absolus, symlinks)."""
    if role not in ROLES_AUTORISES:
        raise PermissionError(f"Role non autorise : {role}")
    if "\x00" in (chemin or ""):
        raise ValueError("Chemin invalide.")

    brut = (chemin or "").strip().replace("\\", "/").strip("/")
    if brut in {"", "."}:
        return depot_dir.resolve(), ""

    if brut.startswith("/") or re.match(r"^[A-Za-z]:", brut) or ".." in Path(brut).parts:
        raise PermissionError(f"Path traversal ou chemin absolu interdit : {chemin}")

    racine = depot_dir.resolve()
    cible = (racine / brut).resolve()
    try:
        rel = cible.relative_to(racine).as_posix()
    except ValueError as exc:
        raise PermissionError(f"Acces hors du depot interdit : {chemin}") from exc

    if not cible.exists() or not cible.is_dir():
        raise FileNotFoundError(f"Dossier introuvable dans le depot : {rel}")
    return cible, rel


def verifier_chemin_securise(
    chemin: str,
    role: str,
    depot_dir: Path = DEPOT_DIR,
    acl_path: Path = ACL_POLICY_PATH,
) -> tuple[Path, str]:
    """Valide qu'un chemin de fichier reste strictement dans depot_dir et respecte ACL."""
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


def _outil_lister_fichiers(args: dict[str, Any], role: str) -> dict[str, Any]:
    """Outil officiel GenAI S6 : liste les fichiers/dossiers autorises par ACL dans un dossier du depot."""
    chemin = str(args.get("chemin", args.get("dossier", "")) or "").strip()
    cible, rel = _verifier_dossier_securise(chemin, role=role)
    racine = DEPOT_DIR.resolve()
    acl = charger_acl(ACL_POLICY_PATH)

    # Si l'utilisateur cible directement un dossier interdit par ACL (ex: deploiement), refus explicite
    if rel:
        roles_dossier = roles_pour_chemin(f"{rel}/_", acl)
        if role not in roles_dossier:
            raise PermissionError(f"Acces ACL refuse pour le role '{role}' sur le dossier '{rel}/'.")

    fichiers: list[str] = []
    dossiers: list[str] = []
    masques_acl = 0

    for item in sorted(cible.iterdir(), key=lambda p: (not p.is_dir(), p.name)):
        if item.name.startswith(".") or item.name == "__pycache__":
            continue
        item_rel = item.relative_to(racine).as_posix()
        if item.is_dir():
            # Verifie qu'au moins un fichier du sous-dossier est autorise pour ce role
            autorises = [
                f for f in item.rglob("*")
                if f.is_file() and "__pycache__" not in f.parts and role in roles_pour_chemin(f.relative_to(racine).as_posix(), acl)
            ]
            if autorises:
                dossiers.append(item_rel + "/")
            else:
                masques_acl += 1
        elif item.is_file():
            if role in roles_pour_chemin(item_rel, acl):
                fichiers.append(item_rel)
            else:
                masques_acl += 1

    return {
        "statut": "ok",
        "source": f"dossier {rel or 'racine'}",
        "dossiers": dossiers,
        "fichiers": fichiers,
        "masques_acl": masques_acl,
    }


def _outil_chercher_dans_depot(args: dict[str, Any], role: str) -> dict[str, Any]:
    requete = str(args.get("requete") or args.get("query") or "").strip()
    top_k = max(1, min(10, int(args.get("top_k", 3))))
    if not requete:
        raise ValueError("Parametre 'requete' obligatoire.")
    res = search_rag(requete, role=role, top_k=top_k)
    return {"statut": "ok", **res}


def _outil_lire_fichier(args: dict[str, Any], role: str) -> dict[str, Any]:
    chemin = str(args.get("chemin") or args.get("fichier") or "")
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


def _env_sandbox_tests() -> dict[str, str]:
    """Construit un environnement minimal sans secrets/cles API pour l'execution pytest (OWASP LLM03)."""
    env_propre: dict[str, str] = {}
    for k, v in os.environ.items():
        if _SECRET_VAR_RE.search(k):
            continue
        env_propre[k] = v
    env_propre["PYTHONPATH"] = str(BASE_DIR) + os.pathsep + env_propre.get("PYTHONPATH", "")
    env_propre["PYTHONDONTWRITEBYTECODE"] = "1"
    return env_propre


_NODEID_SAFE_RE = re.compile(r"^[A-Za-z0-9_:\[\]\-.]+$")


def _outil_lancer_tests(args: dict[str, Any], role: str) -> dict[str, Any]:
    brut_test = str(args.get("fichier_test") or args.get("chemin") or "tests/test_validation.py").strip()
    timeout = min(PYTEST_TIMEOUT_S, max(1, int(args.get("timeout", PYTEST_TIMEOUT_S))))

    # Supporte la syntaxe standard pytest : "tests/test_cloture.py::test_nom" ou le dossier "tests/"
    selecteur = ""
    if "::" in brut_test:
        brut_fichier, selecteur = brut_test.split("::", 1)
        brut_fichier = brut_fichier.strip()
        selecteur = selecteur.strip()
        if not selecteur or not _NODEID_SAFE_RE.match(selecteur):
            raise ValueError(f"Selecteur de test pytest invalide : {selecteur!r}")
    else:
        brut_fichier = brut_test

    if brut_fichier.rstrip("/") in {"tests", "depot_entreprise/tests"}:
        cible_dir, rel = _verifier_dossier_securise("tests", role=role)
        cible_pytest = str(cible_dir)
    else:
        cible, rel = verifier_chemin_securise(brut_fichier, role=role)
        if not rel.startswith("tests/") or not rel.endswith(".py"):
            raise PermissionError("lancer_tests est borne strictement aux fichiers Python de tests/.")
        cible_pytest = f"{cible}::{selecteur}" if selecteur else str(cible)

    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                cible_pytest,
                "-q",
                "--tb=short",
                "--no-header",
                "-p",
                "no:cacheprovider",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(BASE_DIR),
            env=_env_sandbox_tests(),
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
        "sortie": sortie[-2500:],
    }


def _outil_analyser_code(args: dict[str, Any], role: str) -> dict[str, Any]:
    chemin = str(args.get("chemin") or args.get("fichier") or "")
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

    # Analyse statique securite (OWASP LLM10 / type Bandit B105 : secrets en dur)
    alertes_sec: list[str] = []
    for idx, ligne in enumerate(lignes, start=1):
        if _HARDCODED_SECRET_RE.search(ligne):
            alertes_sec.append(f"Ligne {idx}: possible secret/mot de passe en dur")

    return {
        "statut": "ok",
        "source": rel,
        "total_lignes": len(lignes),
        "nb_fonctions": len(fonctions),
        "nb_classes": len(classes),
        "fonctions": fonctions[:30],
        "alertes_securite": alertes_sec[:10],
    }


def _outil_proposer_correction(args: dict[str, Any], role: str) -> dict[str, Any]:
    chemin = str(args.get("chemin") or args.get("fichier") or "")
    ancien_bloc = str(args.get("ancien_bloc", ""))
    nouveau_bloc = str(args.get("nouveau_bloc", ""))
    nouveau_code = args.get("nouveau_code")
    cible, rel = verifier_chemin_securise(chemin, role=role)

    original = cible.read_text(encoding="utf-8")
    if ancien_bloc:
        if ancien_bloc not in original:
            return {
                "statut": "erreur",
                "source": rel,
                "erreur": "Le bloc 'ancien_bloc' est introuvable dans le fichier (aucune ecriture disque effectuee).",
            }
        modifie = original.replace(ancien_bloc, nouveau_bloc, 1)
    elif isinstance(nouveau_code, str) and nouveau_code.strip():
        modifie = nouveau_code
    else:
        raise ValueError("Parametre 'ancien_bloc' (ou 'nouveau_code') obligatoire pour generer un diff.")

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
    "lister_fichiers": _outil_lister_fichiers,
    "chercher_dans_depot": _outil_chercher_dans_depot,
    "lire_fichier": _outil_lire_fichier,
    "lancer_tests": _outil_lancer_tests,
    "analyser_code": _outil_analyser_code,
    "proposer_correction": _outil_proposer_correction,
}


def executer_outil(nom: str, args: dict[str, Any], role: str) -> dict[str, Any]:
    """Execute strictement l'un des 6 outils autorises avec verification ACL et gestion d'erreurs propre."""
    if nom not in OUTILS_AUTORISES:
        raise ValueError(f"Outil inconnu ou interdit : '{nom}'. Autorises : {OUTILS_AUTORISES}")
    try:
        return _DISPATCH[nom](args or {}, role)
    except PermissionError as exc:
        return {"statut": "refuse_securite", "erreur": str(exc)}
    except (FileNotFoundError, ValueError) as exc:
        return {"statut": "erreur", "erreur": str(exc)}
