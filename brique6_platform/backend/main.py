"""Brique 6 - Point d'entree principal FastAPI (ILIACode API)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from brique2_serving.client_vllm import verifier_sante_vllm
from brique4_agent.prompt_systeme import charger_registre_outils
from brique6_platform.backend import routes_chat, routes_memory, routes_metrics, routes_repo
from shared.config import (
    BASE_DIR,
    DATA_INDEX_DIR,
    ROLES_AUTORISES,
    TYPES_DEMANDE,
    URL_COLAB_VLLM,
    USE_MOCKS,
    ensure_runtime_dirs,
)

ensure_runtime_dirs()

app = FastAPI(
    title="ILIACode Platform API",
    description="API souveraine ILIACode (B1 NLP + B2 vLLM GPTQ + B3 RAG ACL + B4 Agent + B5 OWASP + B6 Plateforme)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_chat.router)
app.include_router(routes_memory.router)
app.include_router(routes_repo.router)
app.include_router(routes_metrics.router)


@app.middleware("http")
async def _csp_security_headers(request: Request, call_next):
    """OWASP LLM10 (GenAI S7-8 p.31) : interdit le chargement d'images externes depuis la sortie LLM."""
    response = await call_next(request)
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; connect-src 'self' http://127.0.0.1:* http://localhost:*; "
        "object-src 'none'; base-uri 'self'",
    )
    return response


@app.get("/api/health")
def health(check_vllm: bool = False) -> dict:
    vllm_status = verifier_sante_vllm(timeout=2.0) if check_vllm else {"online": None, "url": URL_COLAB_VLLM}
    return {
        "status": "ok",
        "colab_url": URL_COLAB_VLLM,
        "use_mocks": USE_MOCKS,
        "index_rag_pret": (DATA_INDEX_DIR / "chunks_metadata.json").is_file(),
        "roles": list(ROLES_AUTORISES),
        "types_demande": list(TYPES_DEMANDE),
        "outils": [o.get("name") for o in charger_registre_outils()],
        "vllm": vllm_status,
    }


# Sert automatiquement le Frontend React compile (dist/) sur le meme port (ideal pour 1 seul tunnel Colab)
_FRONTEND_DIST = BASE_DIR / "brique6_platform" / "frontend" / "dist"
if (_FRONTEND_DIST / "index.html").is_file():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
