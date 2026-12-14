# Neuron Service Tech

**A 24/7 support assistant that answers guest questions from your own documents, and tells you what it couldn't answer.**

📄 **Thesis:** [Read the project thesis (Google Docs)](https://docs.google.com/document/d/1X1hBNRJgiy6AmKZxVfVExkqBJCNZtjqS/edit?usp=sharing&ouid=110177576804533433394&rtpof=true&sd=true)

Upload a guest guide, house rules or an FAQ, and guests can ask *"what's the Wi-Fi password?"* or *"¿se permiten mascotas?"* at any hour. Every answer is grounded in your documents and shows its source. Questions the documents don't cover are logged as **knowledge gaps** for the admin.

The demo tenant is **Villa Santa Teresa**, a holiday villa in Costa Rica. Its guest guide is seeded automatically.

➡️ The full use case (actors, flows, requirements, metrics) is in **[USECASE.md](USECASE.md)**.

## Features

| Guests | Admin |
|---|---|
| Sign up and chat in any language | **Insights**: answer rate, knowledge gaps, 👎 answers |
| Streaming answers with source chips | **Knowledge base**: drag-and-drop PDF/TXT/MD, preview what the AI reads, delete |
| Multiple saved conversations | **Assistant**: name, business name, welcome message, extra instructions |
| Follow-ups understood ("and checkout?") | **Users**: list users, promote or demote admins |
| 👍 / 👎 feedback on answers | |

## How it works

```
question ──► rewrite follow-up into a standalone question (LLM, only when there is history)
         ──► BM25 search over document chunks  ──► top 4 passages
         ──► LLM answers ONLY from those passages, streamed over SSE
         ──► saved with sources; "I don't have that information…" ⇒ logged as a knowledge gap
```

- **Backend:** FastAPI, SQLAlchemy (SQLite or Postgres), bcrypt + JWT, pypdf, httpx
- **LLM:** any OpenAI-compatible API. Defaults to **Groq** (`llama-3.1-8b-instant`) or **local Ollama** (`llama3.2`, 3B, about 2 GB)
- **Retrieval:** BM25, built in. No embedding model or vector DB, so it fits a 512 MB free instance
- **Frontend:** React 19 + Vite, served by FastAPI from the same origin (one container)

## Run locally

**Prerequisites:** Python 3.11+, Node 20.19+, and either a [Groq API key](https://console.groq.com/keys) or [Ollama](https://ollama.com).

```bash
cp .env.example .env          # set GROQ_API_KEY, or LLM_PROVIDER=ollama; set ADMIN_EMAIL/ADMIN_PASSWORD
# local model option:
ollama pull llama3.2

# backend (http://localhost:8000, API docs at /docs)
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload

# frontend (http://localhost:5173, proxies /api to :8000)
cd ../frontend
npm install
npm run dev
```

Sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` to reach the admin console, or register as a guest.

### Tests

```bash
cd backend && pytest -q        # LLM is mocked; no key or Ollama needed
```

### Docker

```bash
docker build -t neuron-service-tech .
docker run -p 8000:8000 --env-file .env neuron-service-tech
# with Ollama on the host:
docker run -p 8000:8000 -e LLM_PROVIDER=ollama -e LLM_BASE_URL=http://host.docker.internal:11434/v1 \
  -e ADMIN_EMAIL=admin@example.com -e ADMIN_PASSWORD=change-me-please neuron-service-tech
```

## Deploy (Vercel + Neon, free, no card)

The site and API run on Vercel. Data is stored in a Neon Postgres database. Both free plans need no payment details.

1. **Database:** sign up at [neon.tech](https://neon.tech) with GitHub and create a project. Copy its **connection string** (`postgresql://…`).
2. **App:** sign up at [vercel.com](https://vercel.com) with GitHub. Choose **Add New → Project**, import this repo, and leave the build settings alone ([`vercel.json`](vercel.json) handles them).
3. Under **Environment Variables**, add:
   - `DATABASE_URL`: the Neon connection string
   - `GROQ_API_KEY`
   - `ADMIN_EMAIL`
   - `ADMIN_PASSWORD`
   - `SECRET_KEY`: a long random string
4. Click **Deploy**.

`DATABASE_URL` is required on Vercel. Without it the app falls back to SQLite in `/tmp`, which each serverless instance has separately and loses often.

## Deploy (Render)

Note: Render asks for a card to use Blueprints. Creating a **New → Web Service** (runtime Docker, instance type Free) by hand may avoid that.

1. Fork or push this repo to GitHub.
2. In Render, choose **New → Blueprint**, pick the repo, and Render reads [`render.yaml`](render.yaml).
3. Fill in `GROQ_API_KEY`, `ADMIN_EMAIL` and `ADMIN_PASSWORD`. `SECRET_KEY` is generated for you.
4. Optional but recommended: set `DATABASE_URL` to a free Postgres database (e.g. [Neon](https://neon.tech)). Without it, the app uses SQLite on Render's ephemeral disk, so **accounts and uploads reset when the instance restarts**. The demo guide is re-seeded automatically.

The same image runs on any container host (Fly.io, Railway, Cloud Run, a VPS). It listens on `$PORT`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | none | Enables Groq. If set, the provider defaults to `groq` |
| `LLM_PROVIDER` | `groq` if a key is set, else `ollama` | `groq`, `ollama`, or `openai` (any compatible URL) |
| `LLM_MODEL` | `llama-3.1-8b-instant` / `llama3.2` | Model name |
| `LLM_BASE_URL` | provider default | Override the endpoint (e.g. Ollama in Docker) |
| `LLM_API_KEY` | none | Key for a custom `openai`-compatible provider |
| `SECRET_KEY` | random per boot | JWT signing key. **Set it in production** |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | none | Admin account created at startup |
| `DATABASE_URL` | SQLite in `backend/data/` | `postgresql://…` for persistence |
| `SEED_DEMO` | `true` | Seed the Villa Santa Teresa guide when the KB is empty |
| `MAX_UPLOAD_MB` | `10` | Upload size limit |
| `CORS_ORIGINS` | none | Comma-separated, only if the frontend is hosted on another origin |

## API overview

| Method | Path | Auth |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | none |
| GET | `/api/auth/me`, `/api/conversations`, `/api/conversations/{id}/messages` | user |
| POST | `/api/chat` (SSE stream) | user |
| POST | `/api/messages/{id}/feedback` | user |
| GET/POST/DELETE | `/api/admin/documents…` | admin |
| GET/PUT | `/api/admin/settings` | admin |
| GET/PATCH | `/api/admin/users…` | admin |
| GET | `/api/admin/insights` | admin |
| GET | `/api/health`, `/api/public/config` | none |

Interactive docs are at `/docs`.

## Project layout

```
backend/
  app/
    main.py         app, startup (tables, admin, demo seed), SPA serving
    config.py       environment configuration
    db.py           SQLAlchemy models
    security.py     bcrypt, JWT, auth dependencies
    rag.py          PDF/text extraction, chunking, BM25 index
    llm.py          OpenAI-compatible client (Groq / Ollama), streaming
    assistant.py    persona settings, prompts, question rewriting, gap detection
    routers/        auth, chat, admin
  seed/             demo document(s)
  tests/
frontend/src/
  pages/            Landing, AuthPage, Chat, Admin
  components/       TopBar, Markdown
Dockerfile · render.yaml · USECASE.md
```

## Limitations

- One business per deployment (no multi-tenancy).
- Scanned PDFs without a text layer are rejected (no OCR).
- Lexical (BM25) retrieval matches on words. The question rewriting step covers most paraphrases, but heavy synonym use can miss. Swapping in embeddings is isolated to `rag.py`.
