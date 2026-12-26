"""Brique 6 - Routes Chat (POST /api/chat & POST /api/chat/stream SSE temps reel + BackgroundTasks memoire)."""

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
    """Endpoint SSE temps reel : diffuse les appels d'outils EN DIRECT pendant la boucle Agent."""
    role = verifier_role(req.role)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

    def _on_agent_event(ev: dict[str, Any]) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, ("agent", ev))

    async def _worker() -> None:
        try:
            resultat = await asyncio.to_thread(
                traiter_demande,
                req.user_id,
                role,
                req.question,
                req.type_demande,
                req.historique,
                _on_agent_event,
            )
            await queue.put(("result", resultat))
        except Exception as exc:
            await queue.put(("error", str(exc)))

    worker_task = asyncio.create_task(_worker())

    async def event_generator():
        resultat: dict[str, Any] | None = None
        while True:
            kind, payload = await queue.get()
            if kind == "agent":
                yield f"event: agent\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            elif kind == "error":
                err_obj = {
                    "verdict_securite": "BLOCKED",
                    "reponse": f"Erreur interne : {payload}",
                    "sources": [],
                    "outils_utilises": [],
                }
                yield f"event: done\ndata: {json.dumps(err_obj, ensure_ascii=False)}\n\n"
                return
            elif kind == "result":
                resultat = payload
                break

        await worker_task
        assert resultat is not None

        if resultat["verdict_securite"] == "SAFE":
            background_tasks.add_task(
                update_memory_async, req.user_id, role, req.question, resultat["reponse"]
            )

        meta_obj = {
            "verdict_securite": resultat["verdict_securite"],
            "type_demande_detecte": resultat["type_demande_detecte"],
            "reglage_utilise": resultat["reglage_utilise"],
            "secrets_masques": resultat["secrets_masques"],
        }
        yield f"event: meta\ndata: {json.dumps(meta_obj, ensure_ascii=False)}\n\n"

        # Streaming fluide de la reponse par morceaux en preservant les sauts de ligne Markdown
        texte = resultat["reponse"]
        taille_bloc = 18
        for i in range(0, len(texte), taille_bloc):
            morceau = texte[i : i + taille_bloc]
            yield f"event: token\ndata: {json.dumps({'delta': morceau}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.004)

        yield f"event: done\ndata: {json.dumps(resultat, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
