from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import get_settings
from app.db.models import init_db
from app.auth.router import router as auth_router
from app.documents.router import router as documents_router
from app.agent.router import router as agent_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create tables if they don't exist
    init_db()
    yield
    # Shutdown (cleanup if needed)


app = FastAPI(
    title="Spaceki BOQ AI Assistant",
    description="""
## 🏗️ Spaceki AI-Powered BOQ Analysis Platform

A full-stack GenAI backend for intelligent document Q&A, built with:
- **FastAPI** — high-performance async API
- **Supabase** — PostgreSQL database, pgvector embeddings, Storage, and Auth
- **LangGraph** — agentic workflow with routing, RAG, and reasoning logs
- **OpenAI** — GPT-4o for answers, text-embedding-3-small for embeddings

### Workflow
1. Register / Login via Supabase Auth → get a Bearer token
2. Upload a PDF or TXT document → text is extracted & embedded into Supabase pgvector
3. Ask questions → LangGraph agent routes to RAG or general LLM
4. Use `/chat/spaceki-analyze` for structured BOQ analysis (aluminium, glass, costs, risks)

### Authentication
All endpoints (except `/auth/*`) require `Authorization: Bearer <token>`
""",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(agent_router)


@app.get("/", tags=["Health"])
def root():
    return {
        "status": "running",
        "app": settings.app_name,
        "docs": "/docs",
        "version": "1.0.0",
    }


@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy"}
