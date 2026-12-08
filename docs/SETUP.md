# Setup & Configuration

## Requirements

- Python **3.11+** (tested on 3.11, 3.12 and 3.13)
- About 1 GB of disk for dependencies, plus your papers
- Optional: Docker 24+, an OpenAI API key, or [Ollama](https://ollama.com) for local LLMs

## 1. Local install

```bash
git clone https://github.com/YOUR-USERNAME/research-rag.git
cd research-rag
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set at least these two values:

```ini
JWT_SECRET=<output of: python -c "import secrets; print(secrets.token_urlsafe(48))">
ADMIN_PASSWORD=<a strong password>
```

Start the server:

```bash
uvicorn app.main:app --reload --port 8000
```

- App: http://localhost:8000
- Interactive API docs (Swagger): http://localhost:8000/docs

On first start the app creates the `ADMIN_USERNAME` account if no admin exists yet. The first question or upload with the default embedder downloads the MiniLM model (~80 MB), once.

### Demo data

```bash
python -m scripts.seed_demo
```

This creates the profiles **NLP Lab** and **Plant Biology**, the users `nlp_student` and `bio_student` (password `password123`), and indexes the two sample papers in `samples/`. It's safe to run more than once.

### Create or recover an admin from the CLI

```bash
python -m scripts.create_admin alice alice@uni.edu
# prompts for a password; promotes the user if they already exist
```

## 2. Docker

```bash
cp .env.example .env      # edit secrets
docker compose up -d --build
docker compose logs -f app
```

Data is kept in the `rag-data` volume. To seed demo data inside the container:

```bash
docker compose exec app python -m scripts.seed_demo
```

### Local LLM with Ollama (free and private)

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull llama3.1:8b
```

Then set these in `.env` and run `docker compose up -d` again:

```ini
LLM_PROVIDER=openai
LLM_BASE_URL=http://ollama:11434/v1      # use http://localhost:11434/v1 when running without Docker
LLM_MODEL=llama3.1:8b
LLM_API_KEY=
```

## 3. Configuration reference

Every setting can come from the environment or from `.env`. Names are case-insensitive.

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `ResearchRAG` | Shown in the API docs |
| `DATA_DIR` | `./data` | Holds `app.db`, `uploads/` and `chroma/`. Back this folder up. |
| `ALLOW_SELF_REGISTRATION` | `true` | If `false`, only admins can create accounts and the "Create one" link is hidden |
| `USERS_CAN_UPLOAD` | `true` | If `false`, only admins can upload papers |
| `JWT_SECRET` | *(placeholder)* | **Must change.** Signs login tokens. |
| `JWT_ALGORITHM` | `HS256` | |
| `ACCESS_TOKEN_MINUTES` | `480` | How long a login lasts (8 hours) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` / `ADMIN_EMAIL` | `admin` / `admin123` / `admin@example.com` | Bootstrap admin, only used when no admin exists |
| `EMBEDDING_PROVIDER` | `default` | `default` (local MiniLM), `openai`, or `hash` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Used when `EMBEDDING_PROVIDER=openai` (e.g. `nomic-embed-text` on Ollama) |
| `CHUNK_SIZE` | `1000` | Characters per chunk |
| `CHUNK_OVERLAP` | `200` | Characters shared between neighbouring chunks |
| `TOP_K` | `5` | Chunks retrieved per question (a request can override with 1–20) |
| `MAX_UPLOAD_MB` | `25` | Upload size limit |
| `LLM_PROVIDER` | `none` | `none` (extractive) or `openai` (any OpenAI-compatible API) |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Also used for `openai` embeddings |
| `LLM_API_KEY` | *(empty)* | Leave empty for Ollama |
| `LLM_MODEL` | `gpt-4o-mini` | |
| `LLM_TEMPERATURE` | `0.1` | Keep it low for factual answers |

> **Changing `EMBEDDING_PROVIDER` or `EMBEDDING_MODEL`** creates or uses a different vector collection. Delete and re-upload papers (or wipe `DATA_DIR/chroma`) so every paper is indexed with the same model.

### Provider recipes

| Goal | Settings |
|---|---|
| Fully offline, no cost | `EMBEDDING_PROVIDER=default`, `LLM_PROVIDER=none` |
| Best quality | `EMBEDDING_PROVIDER=openai`, `EMBEDDING_MODEL=text-embedding-3-small`, `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-4o-mini` (or larger) |
| Private, local LLM | `EMBEDDING_PROVIDER=default`, `LLM_PROVIDER=openai`, `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=llama3.1:8b` |
| Groq (fast, free tier) | `LLM_PROVIDER=openai`, `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_API_KEY=gsk_...`, `LLM_MODEL=llama-3.1-8b-instant` |

## 4. Development

```bash
pip install -r requirements-dev.txt
pytest -q
ruff check app tests scripts
ruff format app tests scripts
```

The tests set `EMBEDDING_PROVIDER=hash` and `LLM_PROVIDER=none` and use a temporary `DATA_DIR`, so they need no network and never touch your real data.

## 5. Publishing to GitHub

```bash
cd research-rag
git init
git add .
git commit -m "Initial commit: ResearchRAG multi-user RAG paper Q&A"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/research-rag.git
git push -u origin main
```

Then:

1. Replace `YOUR-USERNAME` in `README.md` (the CI badge and clone URLs).
2. On the GitHub repo page, add a description and topics: `rag`, `fastapi`, `llm`, `chromadb`, `retrieval-augmented-generation`, `rbac`, `research-papers`.
3. Check that the **Actions** tab shows the CI workflow passing.

`.env`, `data/` and uploaded papers are already in `.gitignore`, so they are never committed.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `No extractable text found` on upload | The PDF is a scanned image. Run `ocrmypdf input.pdf output.pdf` and upload the output. |
| First question is slow | The default embedder downloads its model on first use. Later questions are fast. |
| `Language model request failed: 401` | Wrong `LLM_API_KEY`, or a missing `/v1` in `LLM_BASE_URL`. |
| `Connection refused` with Ollama | Start Ollama (`ollama serve`) and pull the model. In Docker, use `http://ollama:11434/v1`. |
| A user gets "not assigned to any profile" | An admin must add them to at least one profile: Admin → Edit user → tick profiles. |
| Locked out of admin | `python -m scripts.create_admin <username> <email>` |
| Bad answers after switching embedding model | Re-index: delete the papers and upload them again. |
