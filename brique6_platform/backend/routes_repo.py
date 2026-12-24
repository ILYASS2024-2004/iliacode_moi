"""Brique 6 - Routes Depot d'entreprise (arborescence ACL, lecture fichier ACL, pytest sandbox)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from brique4_agent.outils import executer_outil
from brique6_platform.backend.audit import log_audit
from brique6_platform.backend.rbac import lister_arborescence_autorisee, verifier_role

router = APIRouter(prefix="/api/repo", tags=["repo"])


class PytestRequest(BaseModel):
    fichier_test: str = "tests/test_validation.py"
    role: str = "testeur"
    user_id: str = "ui_user"


@router.get("/tree")
def lister_fichiers(role: str = "dev") -> dict[str, Any]:
    r = verifier_role(role)
    fichiers = lister_arborescence_autorisee(r)
    return {"role": r, "total": len(fichiers), "fichiers": fichiers}


@router.get("/file")
def lire_fichier_depot(
    chemin: str,
    role: str = "dev",
    debut: int = 1,
    fin: int = 500,
) -> dict[str, Any]:
    r = verifier_role(role)
    res = executer_outil("lire_fichier", {"chemin": chemin, "debut": debut, "fin": fin}, role=r)
    if res.get("statut") == "refuse_securite":
        log_audit("ui_user", r, "ACL_DENIED_FILE", {"chemin": chemin, "erreur": res.get("erreur")})
        raise HTTPException(status_code=403, detail=res.get("erreur", "Acces refuse par ACL"))
    if res.get("statut") == "erreur":
        raise HTTPException(status_code=404, detail=res.get("erreur", "Fichier introuvable"))
    return res


@router.post("/pytest")
def lancer_pytest_bouton(req: PytestRequest) -> dict[str, Any]:
    r = verifier_role(req.role)
    res = executer_outil("lancer_tests", {"fichier_test": req.fichier_test}, role=r)
    log_audit(req.user_id, r, "PYTEST_RUN", {"fichier": req.fichier_test, "statut": res.get("statut")})
    if res.get("statut") == "refuse_securite":
        raise HTTPException(status_code=403, detail=res.get("erreur", "Acces refuse"))
    return res
