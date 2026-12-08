# Architecture

## 1. Overview

ResearchRAG is a single FastAPI service that serves both the REST API and a static, build-free web UI. It stores relational data in SQLite (users, profiles, paper metadata, conversations) and vector data in ChromaDB (paper chunks plus embeddings). Uploaded files are kept on disk under `DATA_DIR/uploads`.

```mermaid
flowchart TB
    subgraph Client
        UI[index.html + app.js]
    end
    subgraph Server[FastAPI process]
        R1[/api/auth/]
        R2[/api/users/ (admin)/]
        R3[/api/profiles/]
        R4[/api/documents/]
        R5[/api/chat/]
        DEPS[deps.py<br/>get_current_user · require_admin<br/>ensure_profile_access]
        PIPE[rag/pipeline.py]
    end
    subgraph Storage[DATA_DIR]
        SQL[(app.db — SQLite)]
        CH[(chroma/ — ChromaDB)]
        FS[uploads/ — original files]
    end
    EXT[(Optional external<br/>OpenAI-compatible API<br/>or local Ollama)]

    UI -->|Bearer JWT| R1 & R2 & R3 & R4 & R5
    R1 & R2 & R3 & R4 & R5 --> DEPS --> SQL
    R4 --> PIPE --> CH
    R4 --> FS
    R5 --> PIPE
    PIPE -.-> EXT
```

## 2. Data model

```mermaid
erDiagram
    USER ||--o{ CONVERSATION : owns
    USER }o--o{ PROFILE : "member of (user_profiles)"
    PROFILE ||--o{ DOCUMENT : contains
    CONVERSATION ||--o{ MESSAGE : has
    USER {
        int id PK
        string username UK
        string email UK
        string hashed_password
        string role "admin | user"
        bool is_active
    }
    PROFILE {
        int id PK
        string name UK
        text description
    }
    DOCUMENT {
        int id PK
        string title
        string authors
        int year
        string stored_path
        int num_pages
        int num_chunks
        int profile_id FK
        int uploaded_by FK
    }
    CONVERSATION {
        int id PK
        int user_id FK
        int profile_id FK "nullable = all profiles"
        string title
    }
    MESSAGE {
        int id PK
        int conversation_id FK
        string role "user | assistant"
        text content
        text sources_json
    }
```

Each ChromaDB record has the ID `doc{document_id}_c{chunk_index}` and stores this metadata:

| key | purpose |
|---|---|
| `document_id` | links back to the SQL row; used for deletes and per-paper filters |
| `profile_id` | **the access-control key** that every query filters on |
| `title` | shown in citations without an extra SQL lookup |
| `page` | 1-based page number for citations |

## 3. Access control

**Rule:** a non-admin user can read a paper only if the paper's `profile_id` is one of the user's profiles. Admins can read everything.

The rule is enforced in three layers:

1. **Endpoint guards** (`deps.py`)
   - `require_admin` protects every `/api/users/*` route and profile create, update, delete and membership routes.
   - `ensure_profile_access(user, profile_id)` runs before listing, uploading, downloading or deleting papers, and before a scoped chat.
2. **Query filters.** `GET /api/documents` only returns rows whose `profile_id` is in `accessible_profile_ids(user)`.
3. **Retrieval filter.** `VectorStore.search()` *always* sends ChromaDB a `where={"profile_id": {"$in": allowed}}` clause. If the user also passes `document_ids`, that clause is combined with an `$and`, so it can narrow results but never widen them. The LLM therefore never sees passages the user isn't allowed to read. This is covered by `test_document_ids_filter_cannot_bypass_profiles`.

Other rules:

- Conversations are private to their owner. Another user's conversation returns 404 rather than 403, so its existence isn't revealed.
- The system always keeps at least one active admin. Demoting, disabling or deleting the last one is rejected.
- Self-registration always creates `role=user` with **no** profiles. An admin must grant access.

## 4. RAG pipeline

### 4.1 Ingestion (`POST /api/documents`)

```mermaid
sequenceDiagram
    participant UI
    participant API as documents router
    participant ING as ingest.py
    participant EMB as embeddings.py
    participant VS as ChromaDB
    UI->>API: multipart (file, profile_id, title?)
    API->>API: auth + profile access, type/size/magic-byte checks
    API->>API: save to uploads/<uuid>.pdf
    API->>ING: parse_pdf() → pages[], title/author guess
    API->>API: INSERT documents row
    API->>ING: chunk_pages(pages, 1000, 200)
    ING-->>API: [Chunk(text, page, index)]
    API->>EMB: embed(chunk texts)
    API->>VS: add(ids, embeddings, metadata{document_id, profile_id, page, title})
    API-->>UI: DocumentOut (pages, chunks)
```

- **Parsing.** `pypdf` extracts text page by page. Cleaning re-joins words hyphenated across lines and collapses whitespace. The title comes from PDF metadata, or else the first 10–200 character line on page 1.
- **Chunking.** Pages are chunked separately so every chunk keeps an exact page number. Chunks are about 1,000 characters with 200 characters of overlap, and each one ends at a sentence boundary when one exists in the second half of the window. Fragments under 30 characters, such as page numbers and running headers, are dropped.
- **Failure handling.** Unreadable files return 422 and the stored file is removed. Indexing errors roll back the SQL row, the vectors and the file. A PDF with no extractable text (a scanned image) is rejected with a hint to run OCR.

### 4.2 Question answering (`POST /api/chat/ask`)

1. Work out the allowed profile IDs: the requested profile, after an access check, or all of the user's profiles.
2. Load or create the conversation. Earlier turns become `history`.
3. **Retrieve** the top-k chunks (default 5) by cosine similarity, filtered by profile.
4. **Generate** an answer:
   - `openai` provider: system prompt (answer only from the context, cite with `[n]`, flag disagreements between papers) + the last 6 history messages + numbered context passages + question.
   - `none` provider: an extractive answer. Sentences from the retrieved chunks are scored by question-term overlap plus a small retrieval-score boost, and the top 4 are returned with citations.
5. Save the user and assistant messages, including the source list as JSON, and return the answer, sources and conversation ID.

### 4.3 Embedding providers

| Provider | Model | Pros | Cons |
|---|---|---|---|
| `default` | all-MiniLM-L6-v2 (ONNX, bundled with Chroma) | Free, private, CPU-only | ~80 MB one-time download; English-centric |
| `openai` | `EMBEDDING_MODEL` via `/embeddings` | Higher quality; works with Ollama (`nomic-embed-text`) | Needs an API key or a local server |
| `hash` | Feature hashing of unigrams + bigrams | Zero dependencies, deterministic, offline | Lexical only; for tests and demos |

Each provider writes to its own Chroma collection (`paper_chunks_<provider>`), because vector dimensions differ between models. **If you change provider, re-upload your papers.**

## 5. Design decisions

| Decision | Why |
|---|---|
| **FastAPI + SQLite + Chroma in one process** | Easy to run on a laptop or a small VM; the setup is just `pip install`. SQLAlchemy and the vector-store wrapper keep a later move to Postgres/pgvector contained. |
| **Profile-based RBAC rather than per-document ACLs** | Matches how labs and teams share literature and keeps admin work manageable. Per-document sharing could be added through a join table. |
| **Filter at retrieval time** | Filtering *after* retrieval can leak through the LLM context, and can also return fewer than k results. Filtering in the vector query is both safer and more accurate. |
| **Page-level chunking** | Citations with exact page numbers are what researchers need to verify a claim. |
| **OpenAI-compatible HTTP client instead of vendor SDKs** | One code path covers OpenAI, Ollama, Groq, Together and LM Studio, with fewer dependencies. |
| **Extractive fallback** | The app works and can be demonstrated with no API key and no cost. It also makes the tests deterministic. |
| **Vanilla JS frontend** | No Node toolchain and no build step; the backend serves the UI. |
| **Synchronous ingestion** | Simple and fine for papers up to about 100 pages. A background queue is on the roadmap. |

## 6. Known limitations

- Tables, figures and equations are only captured as far as `pypdf` extracts their text.
- Scanned PDFs need OCR first (for example `ocrmypdf in.pdf out.pdf`).
- SQLite and embedded Chroma assume a single server instance.
- JWTs are stateless, so a token for a disabled user is rejected on its next request (the user's `is_active` is checked on every call), but there is no token blacklist for logouts.
