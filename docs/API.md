# API Reference

Base URL: `http://localhost:8000`. Interactive docs: **`/docs`** (Swagger) and **`/redoc`**.

Every endpoint except `/api/auth/login`, `/api/auth/register`, `/api/auth/config` and `/api/health` needs this header:

```
Authorization: Bearer <access_token>
```

Errors come back as `{"detail": "message"}` with the matching HTTP status: 400 bad request, 401 not authenticated, 403 forbidden, 404 not found, 409 conflict, 413 too large, 415 unsupported type, 422 validation or unreadable file, 502 LLM failure.

## Auth — `/api/auth`

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/config` | – | `{app_name, allow_self_registration, llm_provider}` |
| POST | `/register` | JSON `{username, email, password, full_name?}` | `UserOut` (201) |
| POST | `/login` | **form-encoded** `username` (or email), `password` | `{access_token, token_type}` |
| GET | `/me` | – | `UserOut`, including `profiles` |
| POST | `/change-password` | `{current_password, new_password}` | 204 |

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -d "username=admin&password=change-this-password" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
```

## Users (admin only) — `/api/users`

| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `` | – | List all users |
| POST | `` | `{username, email, password, full_name?, role?, profile_ids?}` | Create a user and assign profiles |
| GET | `/{id}` | – | |
| PATCH | `/{id}` | any of `{email, full_name, role, is_active, password, profile_ids}` | `profile_ids` **replaces** the user's memberships |
| DELETE | `/{id}` | – | You can't delete yourself or the last admin |

```bash
curl -X POST localhost:8000/api/users -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"username":"maria","email":"maria@uni.edu","password":"password123","profile_ids":[1]}'
```

## Profiles — `/api/profiles`

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `` | any user | Admins see all profiles; users see their own. Includes `member_count` and `document_count`. |
| POST | `` | admin | `{name, description?}` |
| GET | `/{id}` | member or admin | |
| PATCH | `/{id}` | admin | `{name?, description?}` |
| DELETE | `/{id}` | admin | **Also deletes every paper in the profile** (files, rows, vectors) |
| GET | `/{id}/members` | admin | |
| PUT | `/{id}/members/{user_id}` | admin | Add a member; repeating the call changes nothing |
| DELETE | `/{id}/members/{user_id}` | admin | Remove a member |

## Documents — `/api/documents`

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `?profile_id=` | any user | Only papers in profiles you can access |
| POST | `` | admin, or a member when `USERS_CAN_UPLOAD=true` | multipart: `file` (.pdf/.txt/.md), `profile_id`, optional `title`, `authors`, `year` |
| GET | `/{id}` | profile member | Metadata |
| GET | `/{id}/file` | profile member | Download the original file |
| PATCH | `/{id}/move?profile_id=` | admin | Move a paper to another profile (vectors are updated too) |
| DELETE | `/{id}` | uploader or admin | Removes the file, the row and the vectors |

```bash
curl -X POST localhost:8000/api/documents -H "Authorization: Bearer $TOKEN" \
  -F profile_id=1 -F year=2024 -F file=@attention_is_all_you_need.pdf
```

`DocumentOut`:

```json
{"id": 3, "title": "Attention Is All You Need", "authors": "Vaswani et al.", "year": 2017,
 "filename": "attention.pdf", "num_pages": 15, "num_chunks": 52, "profile_id": 1,
 "created_at": "2026-12-08T13:50:00Z"}
```

## Chat — `/api/chat`

### `POST /ask`

```json
{
  "question": "What BLEU score does the base Transformer reach on WMT14 En-De?",
  "profile_id": 1,            // optional; omit to search all your profiles
  "document_ids": [3, 5],     // optional; narrows further, can't widen access
  "conversation_id": 12,      // optional; omit to start a new conversation
  "top_k": 6                  // optional, 1–20
}
```

Response:

```json
{
  "answer": "The base model reaches 27.3 BLEU on WMT 2014 English-German [1] ...",
  "sources": [
    {"document_id": 3, "title": "Attention Is All You Need", "page": 8,
     "snippet": "On the WMT 2014 English-to-German translation task...", "score": 0.71}
  ],
  "conversation_id": 12
}
```

`[n]` in the answer refers to `sources[n-1]`.

| Method | Path | Notes |
|---|---|---|
| GET | `/conversations` | Your conversations, newest first |
| GET | `/conversations/{id}` | Messages with their saved sources (404 if the conversation isn't yours) |
| DELETE | `/conversations/{id}` | |

## Meta

| GET | `/api/health` | `{"status":"ok"}`, used by the Docker healthcheck |
|---|---|---|
