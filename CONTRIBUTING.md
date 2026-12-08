# Contributing

Thanks for your interest in improving ResearchRAG!

## Dev setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload
```

## Workflow

1. Create a branch: `git checkout -b feature/hybrid-retrieval`
2. Make your change, and add or update tests in `tests/`
3. Run `ruff format app tests scripts && ruff check app tests scripts && pytest -q`
4. Open a pull request describing **what** changed and **why**. CI must pass.

## Conventions

- Business rules about *who can access what* belong in `app/deps.py`, not scattered through routers.
- Every new endpoint that reads papers must go through `ensure_profile_access` or `accessible_profile_ids`, **and** add a test that a user from another profile is denied.
- New model providers implement the small `Embedder` protocol (`app/rag/embeddings.py`) or extend `generate_answer` (`app/rag/llm.py`).
- Keep the frontend dependency-free (no build step).
- Commit messages: imperative mood, e.g. `Add cross-encoder re-ranking`.
