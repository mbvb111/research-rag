"""End-to-end: admin creates profiles + users, uploads papers, and RAG respects access."""

import io

import pytest
from pypdf import PdfWriter

from app.rag.ingest import chunk_pages
from tests.conftest import login

NLP_PAPER = """Attention-Based Transformers for Low-Resource Translation
We propose a transformer architecture that relies entirely on self-attention for machine translation.
Our model achieves a BLEU score of 31.4 on the low-resource Nepali-English benchmark, outperforming recurrent baselines by 4.2 points.
Training used 8 GPUs for three days with a learning rate warmup of 4000 steps.
\f
Limitations. The model struggles with very long sentences and rare morphological forms.
Future work will explore subword regularization and back-translation."""

BIO_PAPER = """CRISPR Screening of Drought Tolerance Genes in Maize
We performed a genome-wide CRISPR knockout screen across 1,200 maize lines.
The gene ZmDRT1 was identified as a key regulator of drought tolerance, increasing yield by 18 percent under water stress.
Field trials were conducted in Kearney, Nebraska over two growing seasons."""


@pytest.fixture(scope="module")
def setup(client, admin_headers):
    nlp = client.post("/api/profiles", headers=admin_headers, json={"name": "NLP Lab", "description": "NLP"}).json()
    bio = client.post("/api/profiles", headers=admin_headers, json={"name": "Plant Bio"}).json()

    client.post(
        "/api/users",
        headers=admin_headers,
        json={"username": "nlp_user", "email": "n@uni.edu", "password": "password123", "profile_ids": [nlp["id"]]},
    )
    client.post(
        "/api/users",
        headers=admin_headers,
        json={"username": "bio_user", "email": "b@uni.edu", "password": "password123", "profile_ids": [bio["id"]]},
    )

    def upload(pid, name, text):
        r = client.post(
            "/api/documents",
            headers=admin_headers,
            data={"profile_id": str(pid), "year": "2025"},
            files={"file": (name, text.encode(), "text/plain")},
        )
        assert r.status_code == 201, r.text
        return r.json()

    nlp_doc = upload(nlp["id"], "transformers.txt", NLP_PAPER)
    bio_doc = upload(bio["id"], "crispr.txt", BIO_PAPER)
    return {"nlp": nlp, "bio": bio, "nlp_doc": nlp_doc, "bio_doc": bio_doc}


def test_upload_metadata(setup):
    d = setup["nlp_doc"]
    assert d["title"].startswith("Attention-Based Transformers")
    assert d["num_pages"] == 2 and d["num_chunks"] >= 2


def test_user_sees_only_own_profiles_and_docs(client, setup):
    h = login(client, "nlp_user", "password123")
    names = [p["name"] for p in client.get("/api/profiles", headers=h).json()]
    assert names == ["NLP Lab"]
    docs = client.get("/api/documents", headers=h).json()
    assert [d["id"] for d in docs] == [setup["nlp_doc"]["id"]]
    assert client.get(f"/api/documents/{setup['bio_doc']['id']}", headers=h).status_code == 403
    assert client.get(f"/api/documents/{setup['bio_doc']['id']}/file", headers=h).status_code == 403


def test_rag_answers_with_citations(client, setup):
    h = login(client, "nlp_user", "password123")
    r = client.post("/api/chat/ask", headers=h, json={"question": "What BLEU score did the transformer achieve?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "31.4" in body["answer"]
    assert body["sources"] and all(s["document_id"] == setup["nlp_doc"]["id"] for s in body["sources"])
    assert body["sources"][0]["page"] == 1


def test_rag_never_leaks_other_profiles(client, setup):
    h = login(client, "nlp_user", "password123")
    body = client.post(
        "/api/chat/ask", headers=h, json={"question": "Which gene regulates drought tolerance in maize?"}
    ).json()
    assert "ZmDRT1" not in body["answer"]
    assert all(s["document_id"] != setup["bio_doc"]["id"] for s in body["sources"])


def test_cannot_query_foreign_profile(client, setup):
    h = login(client, "nlp_user", "password123")
    r = client.post("/api/chat/ask", headers=h, json={"question": "drought genes?", "profile_id": setup["bio"]["id"]})
    assert r.status_code == 403


def test_document_ids_filter_cannot_bypass_profiles(client, setup):
    h = login(client, "nlp_user", "password123")
    body = client.post(
        "/api/chat/ask",
        headers=h,
        json={"question": "drought tolerance gene", "document_ids": [setup["bio_doc"]["id"]]},
    ).json()
    assert body["sources"] == []


def test_admin_assigns_user_to_second_profile(client, admin_headers, setup):
    users = client.get("/api/users", headers=admin_headers).json()
    nlp_user = next(u for u in users if u["username"] == "nlp_user")
    r = client.put(f"/api/profiles/{setup['bio']['id']}/members/{nlp_user['id']}", headers=admin_headers)
    assert r.status_code == 204
    h = login(client, "nlp_user", "password123")
    body = client.post("/api/chat/ask", headers=h, json={"question": "Which gene regulates drought tolerance?"}).json()
    assert "ZmDRT1" in body["answer"]
    client.delete(f"/api/profiles/{setup['bio']['id']}/members/{nlp_user['id']}", headers=admin_headers)


def test_conversation_history_saved(client, setup):
    h = login(client, "bio_user", "password123")
    first = client.post("/api/chat/ask", headers=h, json={"question": "Where were field trials conducted?"}).json()
    cid = first["conversation_id"]
    client.post("/api/chat/ask", headers=h, json={"question": "How much did yield increase?", "conversation_id": cid})
    convs = client.get("/api/chat/conversations", headers=h).json()
    assert any(c["id"] == cid for c in convs)
    msgs = client.get(f"/api/chat/conversations/{cid}", headers=h).json()
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    # other users can't read it
    other = login(client, "nlp_user", "password123")
    assert client.get(f"/api/chat/conversations/{cid}", headers=other).status_code == 404


def test_user_without_profile_gets_clear_error(client):
    client.post("/api/auth/register", json={"username": "newbie", "email": "new@uni.edu", "password": "password123"})
    h = login(client, "newbie", "password123")
    r = client.post("/api/chat/ask", headers=h, json={"question": "anything?"})
    assert r.status_code == 403


def test_reject_bad_upload(client, admin_headers, setup):
    r = client.post(
        "/api/documents",
        headers=admin_headers,
        data={"profile_id": str(setup["nlp"]["id"])},
        files={"file": ("x.exe", b"MZ...", "application/octet-stream")},
    )
    assert r.status_code == 415
    r = client.post(
        "/api/documents",
        headers=admin_headers,
        data={"profile_id": str(setup["nlp"]["id"])},
        files={"file": ("fake.pdf", b"not a pdf", "application/pdf")},
    )
    assert r.status_code == 415


def test_pdf_upload_without_text_is_rejected(client, admin_headers, setup):
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    r = client.post(
        "/api/documents",
        headers=admin_headers,
        data={"profile_id": str(setup["nlp"]["id"])},
        files={"file": ("blank.pdf", buf.getvalue(), "application/pdf")},
    )
    assert r.status_code == 422


def test_delete_document_removes_vectors(client, admin_headers, setup):
    r = client.post(
        "/api/documents",
        headers=admin_headers,
        data={"profile_id": str(setup["nlp"]["id"])},
        files={
            "file": (
                "temp.txt",
                b"Quantum annealing reduces the zebrafish optimization cost dramatically in trials.",
                "text/plain",
            )
        },
    )
    did = r.json()["id"]
    assert client.delete(f"/api/documents/{did}", headers=admin_headers).status_code == 204
    h = login(client, "nlp_user", "password123")
    body = client.post("/api/chat/ask", headers=h, json={"question": "quantum annealing zebrafish"}).json()
    assert all(s["document_id"] != did for s in body["sources"])


def test_chunking_keeps_pages_and_overlap():
    pages = ["A sentence here. " * 100, "Page two text is here and long enough."]
    chunks = chunk_pages(pages, chunk_size=300, overlap=50)
    assert {c.page for c in chunks} == {1, 2}
    assert all(len(c.text) <= 300 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))
