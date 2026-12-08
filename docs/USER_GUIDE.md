# User Guide

## Roles in one minute

| | Admin | User |
|---|---|---|
| Ask questions | Across **all** profiles | Only in the profiles they're assigned to |
| Upload papers | Into any profile | Into their own profiles (if `USERS_CAN_UPLOAD=true`) |
| Delete papers | Any | Only ones they uploaded |
| Manage users and profiles | ✅ | ❌ |
| Saved conversation history | Their own | Their own |

A **profile** is a shared library plus an access group, for example "NLP Lab", "Thesis – Chapter 2 sources" or "Oncology Journal Club".

---

## For admins

### 1. Sign in

Use the `ADMIN_USERNAME` / `ADMIN_PASSWORD` from `.env`. Then go to **Account → Change password** straight away.

### 2. Create profiles

**Admin** tab → *Profiles* → type a name and description → **Create**.

![Admin panel](images/admin.png)

### 3. Add users

There are two ways:

- **You create the account.** In *Users*, fill in username, email and a temporary password, tick the profiles they should access, then click **Create user**. Share the password privately and ask them to change it.
- **They self-register.** If `ALLOW_SELF_REGISTRATION=true`, people can click *Create one* on the sign-in page. They start with **no** access. Open **Edit** on their row and tick profiles.

Use **Edit** to:

- change which profiles a user can see (takes effect immediately)
- promote a user to admin or demote one (you can't demote the last admin)
- disable an account (they can't sign in, and existing sessions stop working)
- reset a password

### 4. Upload papers

**Papers** tab → choose a profile → choose a PDF → optionally fill in title, authors and year (otherwise they're detected) → **Upload & index**. The confirmation shows how many pages and chunks were indexed.

![Papers](images/papers.png)

Tips:

- Text-based PDFs work best. For scanned papers, run OCR first (`ocrmypdf in.pdf out.pdf`).
- Deleting a **profile** deletes all of its papers. Move papers first if you need to keep them (`PATCH /api/documents/{id}/move`).

---

## For users

### Ask a question

1. Sign in and open the **Ask** tab.
2. Under *Search in*, keep **All my profiles** or pick one.
3. Type a question and press **Enter** (Shift+Enter adds a new line).

![Chat](images/chat.png)

Every answer lists its **sources**. Click a `[2]` marker to jump to and expand that passage. Click **open paper** to view the full PDF.

### Write good questions

| Instead of | Try |
|---|---|
| "results?" | "What accuracy did the proposed model reach on ImageNet?" |
| "methods" | "Which datasets were used to train the retriever?" |
| "is it good" | "What limitations do the authors acknowledge?" |
| – | "Compare how paper A and paper B handle class imbalance." (works best with an LLM configured) |

Follow-up questions in the same conversation ("And how long did training take?") use the earlier turns as context when an LLM is configured.

### History

Every question is saved. Pick one from **History** on the left to reopen it, **+ New question** to start fresh, or **✕** to delete one.

### Extractive mode vs LLM mode

The small badge next to *Search in* shows which mode is on:

- **Extractive mode.** No AI writing. You get the most relevant sentences from your papers, with citations. Quoting is exact, but it can't synthesize across sentences.
- **LLM answers.** A language model writes the answer from the retrieved passages and cites them. Always check important claims against the cited page.
