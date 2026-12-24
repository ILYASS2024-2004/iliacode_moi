"""Brique 6 - Routes Memoire resumee par utilisateur et par role (etancheite ACL)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from brique6_platform.backend.memory_manager import get_memory_details, reset_memory
from brique6_platform.backend.rbac import verifier_role

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("/{user_id}/{role}")
def lire_memoire(user_id: str, role: str) -> dict[str, Any]:
    r = verifier_role(role)
    return get_memory_details(user_id, r)


@router.delete("/{user_id}/{role}")
def effacer_memoire(user_id: str, role: str) -> dict[str, Any]:
    r = verifier_role(role)
    reset_memory(user_id, r)
    return {"status": "reset_ok", "user_id": user_id, "role": r}
