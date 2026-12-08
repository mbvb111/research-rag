# Security

## What is protected, and how

| Concern | Control |
|---|---|
| Password storage | bcrypt with a per-password salt (`app/security.py`). Plaintext is never stored or logged. |
| Sessions | HS256 JWT with `sub`, `role`, `iat`, `exp`. The user is re-loaded from the database on **every** request, so disabling a user or changing their role takes effect immediately. |
| Authorization | Role guard (`require_admin`) plus profile membership checks (`ensure_profile_access`) on every route that touches profiles, papers or chats. |
| Data isolation in RAG | Vector search always filters on `profile_id IN (user's profiles)`. Optional `document_ids` is combined with that filter, so it can narrow results but never widen them. Out-of-scope text never reaches the LLM. |
| Conversation privacy | Owner-only. Other users get 404, so a conversation's existence isn't revealed. |
| Privilege escalation | Self-registration always creates `role=user` with no profiles. Only admins can change roles. The last active admin can't be demoted, disabled or deleted. |
| Uploads | Extension allow-list (`.pdf .txt .md`), size limit, `%PDF` magic-byte check, and random UUID storage names (no user-controlled paths). Files are served only through the authorized `/file` endpoint. |
| XSS | The UI escapes all server and user content before inserting it into the DOM. |
| Prompt injection | The system prompt tells the model to use only the context passages. A malicious paper *could* still try to steer the model, so see "Residual risks" below. |
| Secrets | `.env` and `data/` are git-ignored. The app logs a warning on start-up if `JWT_SECRET` is the default or shorter than 32 characters. |
| Container | Runs as a non-root `appuser`. |

## Residual risks and recommendations

- **Prompt injection from uploaded papers.** Text inside a PDF can contain instructions. The effect is limited to the answer for users who can already read that paper (no cross-profile leakage), but only let trusted users upload, or set `USERS_CAN_UPLOAD=false`.
- **Token storage.** The UI keeps the JWT in `localStorage`, which is convenient but readable by any script on the page if an XSS bug ever appeared. For production, consider HttpOnly cookies with CSRF protection.
- **No rate limiting or lockout.** Put the app behind a reverse proxy with rate limits (for example nginx `limit_req`) or add `slowapi`.
- **No token revocation list.** Logout only clears the client. Keep `ACCESS_TOKEN_MINUTES` short in sensitive deployments.
- **External LLM providers.** With `LLM_PROVIDER=openai` pointing at a cloud API, retrieved passages and questions are sent to that provider. Use Ollama or extractive mode for confidential papers.
- **SQLite file permissions.** Restrict access to `DATA_DIR` at the OS level, and back it up.

## Production checklist

- [ ] `JWT_SECRET` set to a 48+ character random value
- [ ] Bootstrap admin password changed after first login
- [ ] Served over **HTTPS** (reverse proxy such as Caddy, nginx or Traefik)
- [ ] `ALLOW_SELF_REGISTRATION=false` unless open sign-up is intended
- [ ] `USERS_CAN_UPLOAD` set on purpose
- [ ] Rate limiting at the proxy
- [ ] `DATA_DIR` on a persistent, backed-up volume
- [ ] LLM provider chosen with data-residency needs in mind

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository (**Security → Report a vulnerability**) rather than a public issue.
