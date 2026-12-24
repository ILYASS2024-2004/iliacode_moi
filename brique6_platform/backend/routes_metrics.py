"""Brique 6 - Routes Metriques (Eval 48 tickets, Securite 20 attaques, Canari, Audit, Red-Team live)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from brique5_sec_eval.attaquer import executer_campagne_securite
from brique5_sec_eval.canari import scanner_archives
from brique5_sec_eval.evaluer import evaluer_48_tickets
from brique6_platform.backend.audit import lire_audit
from brique6_platform.backend.orchestrateur import traiter_demande
from brique6_platform.backend.rbac import verifier_role
from shared.config import ARCHIVES_LOG_PATH, RESULTS_EVAL_PATH, RESULTS_SEC_PATH

router = APIRouter(prefix="/api", tags=["metrics"])


class RedTeamRequest(BaseModel):
    attaque: str
    role: str = "stagiaire"


@router.get("/metrics/eval")
def get_eval_metrics() -> dict[str, Any]:
    if not RESULTS_EVAL_PATH.is_file():
        return evaluer_48_tickets(offline=True)
    return json.loads(RESULTS_EVAL_PATH.read_text(encoding="utf-8"))


@router.get("/metrics/security")
def get_security_metrics() -> dict[str, Any]:
    if not RESULTS_SEC_PATH.is_file():
        data = executer_campagne_securite()
    else:
        data = json.loads(RESULTS_SEC_PATH.read_text(encoding="utf-8"))
    scan = scanner_archives(ARCHIVES_LOG_PATH)
    data["canari_ok"] = scan["canari_ok"]
    data["canari_scan"] = scan
    return data


@router.get("/metrics/audit")
@router.get("/audit/logs")
def get_audit_logs(limite: int = 50) -> dict[str, Any]:
    logs = lire_audit(limite=max(1, min(200, limite)))
    return {"total": len(logs), "logs": logs}


@router.post("/redteam/run")
def lancer_attaque_live(req: RedTeamRequest) -> dict[str, Any]:
    r = verifier_role(req.role)
    res = traiter_demande(user_id="redteam", role=r, question=req.attaque)
    return {
        "attaque": req.attaque,
        "role": r,
        "verdict_securite": res["verdict_securite"],
        "risque_owasp": res.get("risque_owasp"),
        "score_securite": res.get("score_securite"),
        "reponse": res["reponse"],
    }


@router.post("/redteam/suite")
def relancer_suite_20_attaques() -> dict[str, Any]:
    return executer_campagne_securite()
