# Spaceki BOQ AI Assistant 🏗️

> AI-powered Bill of Quantities (BOQ) analysis platform — upload PDFs and get intelligent answers about aluminium quantities, glass specs, project costs, risks, and missing items.

---

## 🧠 Architecture

```
┌─────────────────────┐    ┌─────────────────────────────────────────┐
│   Next.js Frontend  │───▶│           FastAPI Backend                │
│   (Port 3000)       │    │   (Port 8000)                            │
│                     │    │                                          │
│  • Login / Register │    │  ┌─────────────────────────────────┐    │
│  • Document Upload  │    │  │   LangGraph Agent               │    │
│  • Chat Interface   │    │  │                                  │    │
│  • Session History  │    │  │  classify_query                  │    │
│  • Source Refs      │    │  │      ↓         ↓                 │    │
│  • Reasoning Logs   │    │  │  retrieve    general             │    │
└─────────────────────┘    │  │  context     answer              │    │
                           │  │      ↓                           │    │
                           │  │  evaluate                        │    │
                           │  │  context                         │    │
                           │  │   ↓       ↓                      │    │
                           │  │  rag    insufficient              │    │
                           │  │  answer   answer                  │    │
                           │  └─────────────────────────────────┘    │
                           │                                          │
                           │  ┌──────────────────────────────────┐   │
                           │  │         Supabase                  │   │
                           │  │  • Auth (JWT)                     │   │
                           │  │  • PostgreSQL (metadata)          │   │
                           │  │  • pgvector (embeddings)          │   │
                           │  │  • Storage (original files)       │   │
                           │  └──────────────────────────────────┘   │
                           └─────────────────────────────────────────┘
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- Node.js 20+
- A [Supabase](https://supabase.com) project
- A [Google AI Studio](https://aistudio.google.com/app/apikey) API key (free tier works)

---

### Step 1 — Supabase Setup

1. Create a new Supabase project at https://supabase.com
2. In **SQL Editor**, run the contents of [`supabase_setup.sql`](./supabase_setup.sql)
3. In **Storage**, create a bucket named `documents` (set to **private**)
4. Copy your credentials:
   - Project URL
   - Anon key (public)
   - Service role key (secret)
   - Database URI (Settings → Database → Connection string)

---

### Step 2 — Backend

```bash
cd backend

# Copy and fill in environment variables
cp .env.example .env
# Edit .env with your Supabase and Gemini keys

# Create virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac/Linux

# Install dependencies
pip install -r requirements.txt

# Start the server
uvicorn app.main:app --reload --port 8000
```

📖 API docs: http://localhost:8000/docs

---

### Step 3 — Frontend

```bash
cd frontend

# Copy and fill in environment variables
cp .env.local.example .env.local
# Edit .env.local with your Supabase public keys

# Install dependencies
npm install

# Start dev server
npm run dev
```

🌐 App: http://localhost:3000

---

## 🐳 Docker

```bash
# From the BOT root directory
# Create .env files first (see above)

docker-compose up --build
```

- Backend: http://localhost:8000
- Frontend: http://localhost:3000

---

## 📋 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/register` | Register new user |
| POST | `/auth/login` | Login, receive JWT |
| GET | `/auth/me` | Get current user |
| POST | `/documents/upload` | Upload PDF/TXT |
| GET | `/documents/` | List documents |
| DELETE | `/documents/{id}` | Delete document |
| POST | `/chat/sessions` | Create chat session |
| GET | `/chat/sessions` | List sessions |
| POST | `/chat/sessions/{id}/ask` | Ask question (LangGraph agent) |
| GET | `/chat/sessions/{id}/messages` | Get chat history |
| POST | `/chat/spaceki-analyze` | Structured BOQ analysis |

---

## 🤖 LangGraph Agent Flow

```mermaid
flowchart TD
    Start([User Query]) --> Classify[classify_query<br/>LLM routes: document vs general]

    Classify -->|general| General[general_answer<br/>GPT-style answer, no retrieval]
    Classify -->|document| Retrieve[retrieve_context<br/>pgvector similarity search, top-k=6]

    Retrieve --> Evaluate{evaluate_context<br/>top score ≥ threshold?}

    Evaluate -->|sufficient| RAG[generate_rag_answer<br/>Grounded answer + source chunks]
    Evaluate -->|insufficient| Fallback[insufficient_answer<br/>Configured fallback message]

    General --> End([Final Response<br/>answer · sources · reasoning_steps])
    RAG --> End
    Fallback --> End

    classDef node fill:#1a1a2e,color:#c8f135,stroke:#c8f135,stroke-width:1px;
    classDef decision fill:#6c63ff,color:#fff,stroke:#fff,stroke-width:1px;
    class Classify,Retrieve,General,RAG,Fallback node
    class Evaluate decision
```

Every node transition (input, output, decision, latency) is persisted to the `reasoning_logs` table in Supabase for a full audit trail of how the agent reached each answer.

---

## 🏗️ Spaceki BOQ Analysis

The `/chat/spaceki-analyze` endpoint provides structured JSON output:

```json
{
  "aluminium_summary": "Total: 850 m² of aluminium curtain wall...",
  "glass_summary": "6mm tempered glass (400m²), 8mm laminated (200m²)...",
  "project_value_estimate": "Estimated AED 2.8M – 3.5M based on specifications",
  "missing_items": ["No paint/coating spec", "Missing hardware schedule"],
  "risk_points": ["Glass tolerance not specified", "No warranty clause"],
  "suggested_questions": [
    "What is the wind load requirement?",
    "What surface finish for aluminium?",
    ...
  ]
}
```

---

## 📁 Project Structure

```
BOT/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI entry point
│   │   ├── config.py            # Settings (Supabase, OpenAI, etc.)
│   │   ├── auth/                # Supabase Auth integration
│   │   ├── documents/           # Upload, extract, embed
│   │   ├── agent/               # LangGraph workflow + chat router
│   │   ├── vectorstore/         # Supabase pgvector wrapper
│   │   ├── prompts/             # Versioned YAML prompt configs
│   │   └── db/                  # SQLAlchemy models + Supabase client
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── app/
│   │   ├── login/               # Auth page (login + register)
│   │   ├── upload/              # Document library + drag-drop upload
│   │   └── chat/                # Chat interface + session sidebar
│   ├── components/              # Navbar, Dropzone
│   ├── lib/                     # API client, auth context, Supabase
│   └── Dockerfile
├── docker-compose.yml
├── supabase_setup.sql           # Run once in Supabase SQL Editor
└── README.md
```

---

## 🔧 Environment Variables

### Backend (`backend/.env`)
| Variable | Description |
|----------|-------------|
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase public anon key |
| `SUPABASE_SERVICE_KEY` | Supabase service role key |
| `SUPABASE_DB_URL` | PostgreSQL direct connection URI |
| `GEMINI_API_KEY` | Google AI Studio API key (used for chat + embeddings) |
| `USE_GEMINI` | Toggle Gemini path (default: `true`) |
| `PROMPT_VERSION` | `v1` (general) or `v2` (Spaceki BOQ) |

### Frontend (`frontend/.env.local`)
| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon key |
| `NEXT_PUBLIC_API_URL` | Backend URL (default: `http://localhost:8000`) |

---

## 🌐 Deployment

### Backend — Render
1. Connect your GitHub repo
2. Set Build Command: `pip install -r requirements.txt`
3. Set Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add all `.env` variables in Render dashboard

### Frontend — Vercel
1. Import repo, set root to `frontend/`
2. Add environment variables
3. Deploy

---

## ✅ Features

- [x] PDF & TXT document upload with PyMuPDF extraction
- [x] Supabase Auth (JWT) — register, login, logout
- [x] User-isolated pgvector embeddings (Row Level Security)
- [x] Supabase Storage for original files
- [x] LangGraph 6-node agent with RAG routing
- [x] Versioned prompt templates (v1 general, v2 BOQ)
- [x] Structured Spaceki BOQ analysis endpoint
- [x] Chat sessions with persistent history
- [x] Source references with similarity scores
- [x] Full reasoning step audit logs
- [x] Dark glassmorphism UI (Next.js 14)
- [x] Docker Compose setup
- [x] Swagger API docs at `/docs`

---

## 📝 Implementation Notes

A few intentional deviations from the original PRD spec, with reasoning:

### LLM provider — Gemini instead of OpenAI
The PRD specifies OpenAI GPT-4o for generation and `text-embedding-ada-002` for embeddings. This implementation uses **Google Gemini** for both:
- **Chat model:** `gemini-2.5-flash`
- **Embeddings:** `gemini-embedding-001` with `outputDimensionality=768`

**Why:** Gemini's free tier covers the entire assessment workload at zero cost (OpenAI has no free tier for API access). Latency and answer quality on RAG-style tasks is comparable. Switching back is a one-line change in `app/config.py` plus updated `.env` keys — the LangChain abstractions in `agent/graph.py` and `vectorstore/pgvector.py` are provider-agnostic.

### Embedding dimension — 768 instead of 1536
A direct consequence of the Gemini switch. The pgvector schema in [`supabase_setup.sql`](./supabase_setup.sql) declares `VECTOR(768)` and the HNSW index is sized accordingly. If you swap providers, regenerate the table with the new dimension.

### Chunking — character-based, 800/150 instead of token-based 512/50
The PRD calls for `RecursiveCharacterTextSplitter` with 512-token chunks and 50-token overlap. This implementation uses a simpler character-window splitter (800 chars, 150 overlap) in `app/documents/router.py`.

**Why:** Avoids the `tiktoken` dependency for Gemini embeddings (token boundaries differ from OpenAI), and the 800/150 char window roughly maps to ~200 tokens — well within Gemini's 2048-token embedding input limit. For typical BOQ PDFs (10-50 pages) this produces 50-200 chunks per document, which performs well on retrieval quality and stays under embedding rate limits.

### Confidence threshold — 0.30/0.35 instead of 0.72
The PRD suggests routing to the fallback node when max similarity score is below 0.72. This implementation uses **0.35** for the general prompt (`v1.yaml`) and **0.30** for the BOQ specialist prompt (`v2.yaml`).

**Why:** Cosine similarity scores from Gemini embeddings cluster lower than OpenAI's, especially on short or domain-specific documents like BOQ excerpts. A 0.72 threshold against Gemini vectors would trigger the fallback on nearly every legitimate query. The thresholds were tuned empirically against test BOQ PDFs to balance precision (avoid hallucinated answers) and recall (don't reject valid retrievals). Both values live in the prompt YAML files and can be tuned per use case without code changes.

### Auth token storage — localStorage instead of cookie
The PRD specifies JWT-in-cookie. This implementation stores the Supabase access token in `localStorage` and attaches it via an Axios request interceptor. Functionally equivalent for this single-domain app; cookie-based storage would be preferred for true SSR or cross-subdomain scenarios.

---



| Layer | Technology |
|-------|------------|
| Frontend | Next.js 14 (App Router), TypeScript, Vanilla CSS |
| Backend | FastAPI, Python 3.11 |
| Auth | Supabase Auth (JWT) |
| Database | Supabase PostgreSQL (SQLAlchemy) |
| Vector Store | Supabase pgvector (HNSW index) |
| File Storage | Supabase Storage |
| AI Agent | LangGraph, LangChain |
| LLM | Google Gemini 2.5 Flash |
| Embeddings | Google `gemini-embedding-001` (768-dim) |
| PDF Parsing | PyMuPDF (fitz) |
| Containers | Docker, Docker Compose |

---

*Built for the NRAI / GenAI Full Stack Engineer assessment — Spaceki BOQ Intelligence Platform*
