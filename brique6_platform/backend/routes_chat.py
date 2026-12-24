"""Brique 6 - Routes Chat (POST /api/chat & POST /api/chat/stream SSE + BackgroundTasks memoire)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from brique6_platform.backend.memory_manager import update_memory_async
from brique6_platform.backend.orchestrateur import traiter_demande
from brique6_platform.backend.rbac import verifier_role

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    user_id: str = Field(default="user_1")
    role: str = Field(default="dev")
    question: str = Field(min_length=1)
    type_demande: str | None = Field(default=None)
    historique: list[dict[str, str]] = Field(default_factory=list)


@router.post("")
def chat_json(req: ChatRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Endpoint JSON direct avec mise a jour asynchrone du resume memoire."""
    role = verifier_role(req.role)
    resultat = traiter_demande(
        user_id=req.user_id,
        role=role,
        question=req.question,
        type_demande=req.type_demande,
        historique=req.historique,
    )
    if resultat["verdict_securite"] == "SAFE":
        background_tasks.add_task(
            update_memory_async, req.user_id, role, req.question, resultat["reponse"]
        )
    return resultat


@router.post("/stream")
async def chat_stream(req: ChatRequest, background_tasks: BackgroundTasks) -> StreamingResponse:
    """Endpoint SSE temps reel (evenements tool + tokens + done) + Rolling Summary en arriere-plan."""
    role = verifier_role(req.role)
    evenements_agent: list[dict[str, Any]] = []

    resultat = await asyncio.to_thread(
        traiter_demande,
        req.user_id,
        role,
        req.question,
        req.type_demande,
        req.historique,
        evenements_agent.append,
    )

    if resultat["verdict_securite"] == "SAFE":
        background_tasks.add_task(
            update_memory_async, req.user_id, role, req.question, resultat["reponse"]
        )

    async def event_generator():
        yield f"event: meta\ndata: {json.dumps({'verdict_securite': resultat['verdict_securite'], 'type_demande_detecte': resultat['type_demande_detecte'], 'reglage_utilise': resultat['reglage_utilise'], 'secrets_masques': resultat['secrets_masques']}, ensure_ascii=False)}\n\n"

        for ev in evenements_agent:
            yield f"event: agent\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

        # Streaming fluide de la reponse par morceaux
        mots = resultat["reponse"].split(" ")
        for idx, mot in enumerate(mots):
            morceau = mot + (" " if idx < len(mots) - 1 else "")
            yield f"event: token\ndata: {json.dumps({'delta': morceau}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.005)

        yield f"event: done\ndata: {json.dumps(resultat, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
