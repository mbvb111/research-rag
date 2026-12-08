# ResearchRAG — Multi-User Research Paper Q&A with Retrieval-Augmented Generation

[![CI](https://github.com/YOUR-USERNAME/research-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR-USERNAME/research-rag/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20|%203.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688)
![License](https://img.shields.io/badge/license-MIT-green)

ResearchRAG is a self-hosted web app for asking questions about research papers. You upload PDFs, and it answers with **citations to the exact paper and page**. It has **user accounts, an admin role and profile-based access control**: an admin creates *profiles* (for example "NLP Lab" or "Plant Biology"), assigns users to them, and each user can only search the papers in their own profiles.

The access rule is enforced in the retrieval step, not only in the UI. The vector search filters by the user's profiles, so papers from other profiles can never reach the language model's context.

![Chat screen](docs/images/chat.png)

---

## Features

| Area | What it does |
|---|---|
| **Authentication** | Register and sign in with username or email. Passwords are hashed with bcrypt and sessions use JWT bearer tokens. Users can change their own password. |
| **Roles** | `admin` and `user`. The first admin is created automatically from `.env` on first start. |
| **Admin panel** | Create, edit, disable and delete users. Create profiles, assign users to profiles, reset passwords and promote users to admin. |
| **Profiles (access groups)** | Each paper belongs to one profile. Users can belong to many profiles and only see and search papers in those profiles. |
| **Paper ingestion** | Upload PDF, TXT or MD files. Title and authors are detected automatically. Text is split into page-aware chunks with overlap, then embedded and indexed in ChromaDB. |
| **RAG Q&A** | Ask in natural language and get an answer with `[1]`, `[2]` citations. Each source shows the paper title, page, snippet and relevance score. You can scope a question to one profile. |
| **Saved conversations** | Every question and answer is saved per user. You can reopen past conversations and ask follow-ups that use earlier context. |
| **Pluggable models** | Embeddings run locally by default (MiniLM via ONNX, no API key) or through any OpenAI-compatible API. Answers come from any OpenAI-compatible LLM (OpenAI, **Ollama**, Groq, LM Studio) or from an offline **extractive** mode. |
| **Engineering** | 24 automated tests, Ruff linting, GitHub Actions CI, Dockerfile and docker-compose (with an optional Ollama service), and OpenAPI docs at `/docs`. |

## Architecture at a glance

```mermaid
flowchart LR
    U[Browser UI<br/>vanilla JS] -- JWT --> API[FastAPI]
    API --> AUTH[Auth & RBAC<br/>bcrypt + JWT]
    API --> DB[(SQLite<br/>users, profiles,<br/>papers, chats)]
    API --> ING[Ingestion<br/>pypdf → chunks]
    ING --> EMB[Embeddings<br/>MiniLM / OpenAI]
    EMB --> VS[(ChromaDB<br/>vectors + profile_id)]
    API --> RET[Retriever<br/>filter: user's profiles]
    RET --> VS
    RET --> LLM[LLM<br/>OpenAI-compatible<br/>or extractive]
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full design.

## Quick start

### Option A: Local Python

```bash
git clone https://github.com/YOUR-USERNAME/research-rag.git
cd research-rag
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then edit JWT_SECRET and ADMIN_PASSWORD
uvicorn app.main:app --reload
```

Open http://localhost:8000 and sign in with the `ADMIN_USERNAME` / `ADMIN_PASSWORD` from `.env`.

To load demo profiles, users and sample papers:

```bash
python -m scripts.seed_demo
# Log in as nlp_student / password123  or  bio_student / password123
```

### Option B: Docker

```bash
cp .env.example .env        # edit secrets
docker compose up -d --build
```

### Turning on generated answers (optional)

Out of the box, `LLM_PROVIDER=none` gives **extractive** answers: the most relevant sentences, with citations. This needs no API key. For fluent, synthesized answers, point the app at any OpenAI-compatible endpoint:

```ini
# OpenAI
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini

# or free and local with Ollama
LLM_PROVIDER=openai
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1:8b
```

More options are in [docs/SETUP.md](docs/SETUP.md).

## Using it

1. **Admin** → *Admin* tab → create profiles such as `NLP Lab`.
2. Create users and tick the profiles they can access, or let people self-register and assign them later.
3. *Papers* tab → choose a profile → upload PDFs.
4. Users sign in → *Ask* tab → ask questions. Click a `[n]` citation to expand its source passage, or open the paper.

Step-by-step screens are in [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Project structure

```
research-rag/
├── app/
│   ├── main.py              # FastAPI app, startup, admin bootstrap
│   ├── config.py            # Settings from environment / .env
│   ├── database.py          # SQLAlchemy engine & sessions
│   ├── models.py            # User, Profile, Document, Conversation, Message
│   ├── schemas.py           # Pydantic request/response models
│   ├── security.py          # bcrypt hashing, JWT
│   ├── deps.py              # current-user, admin guard, profile access checks
│   ├── routers/             # auth, users (admin), profiles, documents, chat
│   ├── rag/
│   │   ├── ingest.py        # PDF/text parsing + page-aware chunking
│   │   ├── embeddings.py    # default (MiniLM ONNX) | openai | hash
│   │   ├── vectorstore.py   # ChromaDB with profile-filtered search
│   │   ├── llm.py           # prompt, OpenAI-compatible client, extractive fallback
│   │   └── pipeline.py      # ingest_file(), answer_question()
│   └── static/              # index.html, app.js, styles.css (no build step)
├── scripts/                 # seed_demo.py, create_admin.py
├── samples/                 # two synthetic sample papers
├── tests/                   # pytest suite (auth, RBAC, RAG, isolation)
├── docs/                    # architecture, API, setup, user guide, security
├── Dockerfile, docker-compose.yml, .github/workflows/ci.yml
└── requirements.txt, requirements-dev.txt, .env.example
```

## Running tests

```bash
pip install -r requirements-dev.txt
pytest -q          # 24 tests; runs fully offline (hash embeddings + extractive mode)
ruff check app tests scripts
```

The tests cover registration and login, admin-only endpoints, disabled accounts, last-admin protection, upload validation, citation page numbers, conversation privacy and **cross-profile isolation**. One test checks that a user who passes another profile's `document_ids` still gets nothing back.

## Documentation

| Doc | Contents |
|---|---|
| [docs/SETUP.md](docs/SETUP.md) | Installation, every configuration variable, OpenAI/Ollama setup, Docker, troubleshooting |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Admin and user walkthroughs with screenshots |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data model, RAG pipeline, access-control design, design decisions |
| [docs/API.md](docs/API.md) | REST endpoint reference with curl examples |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model, what is and isn't protected, production checklist |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Dev workflow and conventions |

## Roadmap

- [ ] Hybrid retrieval (BM25 + dense) with reciprocal rank fusion
- [ ] Cross-encoder re-ranking
- [ ] Streaming answers (server-sent events)
- [ ] Table and figure extraction, OCR for scanned PDFs
- [ ] Background ingestion queue for large uploads
- [ ] RAG evaluation harness (faithfulness, answer relevance) on a labelled question set
- [ ] PostgreSQL + pgvector option for multi-instance deployments

## License

MIT. See [LICENSE](LICENSE).
