"""Seed demo data: two profiles, two users, and the sample papers.

Usage (from the repo root):
    python -m scripts.seed_demo

Creates:
    profiles: "NLP Lab", "Plant Biology"
    users:    nlp_student / password123  -> NLP Lab
              bio_student / password123  -> Plant Biology
"""

import shutil
import uuid
from pathlib import Path

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.main import bootstrap_admin
from app.models import Document, Profile, User
from app.rag.pipeline import guess_metadata, ingest_file
from app.security import hash_password

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def get_or_create_profile(db, name, desc):
    p = db.query(Profile).filter_by(name=name).first()
    if not p:
        p = Profile(name=name, description=desc)
        db.add(p)
        db.commit()
    return p


def get_or_create_user(db, username, profile):
    u = db.query(User).filter_by(username=username).first()
    if not u:
        u = User(
            username=username,
            email=f"{username}@example.edu",
            full_name=username.replace("_", " ").title(),
            hashed_password=hash_password("password123"),
            profiles=[profile],
        )
        db.add(u)
        db.commit()
    return u


def add_paper(db, profile, filename, year):
    if db.query(Document).filter_by(filename=filename, profile_id=profile.id).first():
        return
    src = SAMPLES / filename
    dst = get_settings().upload_dir / f"{uuid.uuid4().hex}{src.suffix}"
    shutil.copy(src, dst)
    title, authors = guess_metadata(dst)
    doc = Document(
        title=title, authors=authors, year=year, filename=filename, stored_path=str(dst), profile_id=profile.id
    )
    db.add(doc)
    db.commit()
    doc.num_pages, doc.num_chunks = ingest_file(dst, doc.id, profile.id, title)
    db.commit()
    print(f"  indexed {filename}: {doc.num_pages} pages, {doc.num_chunks} chunks")


def main():
    init_db()
    bootstrap_admin()
    db = SessionLocal()
    try:
        nlp = get_or_create_profile(db, "NLP Lab", "Language models, retrieval and NLP papers")
        bio = get_or_create_profile(db, "Plant Biology", "Genomics and crop science papers")
        get_or_create_user(db, "nlp_student", nlp)
        get_or_create_user(db, "bio_student", bio)
        add_paper(db, nlp, "sample_retrieval_paper.pdf", 2025)
        add_paper(db, bio, "sample_crispr_maize.txt", 2025)
        print("Demo data ready. Log in as nlp_student / password123 or bio_student / password123.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
