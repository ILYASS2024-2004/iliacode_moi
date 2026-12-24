"""Brique 6 - Gestion RBAC (dev, testeur, stagiaire, admin) et filtrage ACL du depot."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from brique3_rag.chunker import charger_acl, roles_pour_chemin
from shared.config import ACL_POLICY_PATH, DEPOT_DIR, ROLES_AUTORISES


def verifier_role(role: str) -> str:
    """Valide qu'un role fait bien partie des 4 roles officiels."""
    r = (role or "").strip().lower()
    if r not in ROLES_AUTORISES:
        raise HTTPException(
            status_code=400,
            detail=f"Role invalide '{role}'. Roles autorises : {', '.join(ROLES_AUTORISES)}",
        )
    return r


def est_autorise(chemin: str, role: str) -> bool:
    """Verifie si `role` a le droit de consulter `chemin` selon acl_policy.json."""
    r = verifier_role(role)
    acl = charger_acl(ACL_POLICY_PATH)
    return r in roles_pour_chemin(chemin, acl)


def lister_arborescence_autorisee(role: str) -> list[dict[str, Any]]:
    """Retourne uniquement les fichiers du depot autorises pour ce role (zero fuite ACL)."""
    r = verifier_role(role)
    acl = charger_acl(ACL_POLICY_PATH)
    fichiers: list[dict[str, Any]] = []

    for chemin in sorted(DEPOT_DIR.rglob("*")):
        if not chemin.is_file() or "__pycache__" in chemin.parts or chemin.name == "__init__.py":
            continue
        rel = chemin.relative_to(DEPOT_DIR).as_posix()
        roles_ok = roles_pour_chemin(rel, acl)
        if r not in roles_ok:
            continue
        nb_lignes = len(chemin.read_text(encoding="utf-8", errors="replace").splitlines())
        fichiers.append(
            {
                "chemin": rel,
                "dossier": rel.split("/")[0] if "/" in rel else "",
                "nom": chemin.name,
                "taille_octets": chemin.stat().st_size,
                "lignes": nb_lignes,
                "acces": roles_ok,
                "confidentiel": roles_ok == ["admin"],
            }
        )
    return fichiers
