"""Profiles = access groups. Admins manage them; users see the ones they belong to."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import ensure_profile_access, get_current_user, require_admin
from app.models import Profile, User
from app.rag.vectorstore import get_vectorstore
from app.schemas import ProfileIn, ProfileOut, ProfileUpdate, UserOut

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def _out(p: Profile) -> ProfileOut:
    return ProfileOut(
        id=p.id,
        name=p.name,
        description=p.description,
        created_at=p.created_at,
        member_count=len(p.members),
        document_count=len(p.documents),
    )


@router.get("", response_model=list[ProfileOut])
def list_profiles(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profiles = db.query(Profile).order_by(Profile.name).all() if user.is_admin else user.profiles
    return [_out(p) for p in profiles]


@router.post("", response_model=ProfileOut, status_code=201, dependencies=[Depends(require_admin)])
def create_profile(body: ProfileIn, db: Session = Depends(get_db)):
    if db.query(Profile).filter(Profile.name == body.name).first():
        raise HTTPException(409, "A profile with that name already exists")
    p = Profile(name=body.name, description=body.description)
    db.add(p)
    db.commit()
    db.refresh(p)
    return _out(p)


@router.get("/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(ensure_profile_access(user, profile_id, db))


@router.patch("/{profile_id}", response_model=ProfileOut, dependencies=[Depends(require_admin)])
def update_profile(profile_id: int, body: ProfileUpdate, db: Session = Depends(get_db)):
    p = db.get(Profile, profile_id)
    if not p:
        raise HTTPException(404, "Profile not found")
    if body.name is not None:
        if db.query(Profile).filter(Profile.name == body.name, Profile.id != profile_id).first():
            raise HTTPException(409, "A profile with that name already exists")
        p.name = body.name
    if body.description is not None:
        p.description = body.description
    db.commit()
    db.refresh(p)
    return _out(p)


@router.delete("/{profile_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_profile(profile_id: int, db: Session = Depends(get_db)):
    """Deletes the profile AND all papers in it (files, DB rows and vectors)."""
    from pathlib import Path

    p = db.get(Profile, profile_id)
    if not p:
        raise HTTPException(404, "Profile not found")
    vs = get_vectorstore()
    for d in p.documents:
        vs.delete_document(d.id)
        Path(d.stored_path).unlink(missing_ok=True)
    db.delete(p)
    db.commit()


# ----- membership -----
@router.get("/{profile_id}/members", response_model=list[UserOut], dependencies=[Depends(require_admin)])
def list_members(profile_id: int, db: Session = Depends(get_db)):
    p = db.get(Profile, profile_id)
    if not p:
        raise HTTPException(404, "Profile not found")
    return p.members


@router.put("/{profile_id}/members/{user_id}", status_code=204, dependencies=[Depends(require_admin)])
def add_member(profile_id: int, user_id: int, db: Session = Depends(get_db)):
    p, u = db.get(Profile, profile_id), db.get(User, user_id)
    if not p or not u:
        raise HTTPException(404, "Profile or user not found")
    if u not in p.members:
        p.members.append(u)
        db.commit()


@router.delete("/{profile_id}/members/{user_id}", status_code=204, dependencies=[Depends(require_admin)])
def remove_member(profile_id: int, user_id: int, db: Session = Depends(get_db)):
    p, u = db.get(Profile, profile_id), db.get(User, user_id)
    if not p or not u:
        raise HTTPException(404, "Profile or user not found")
    if u in p.members:
        p.members.remove(u)
        db.commit()
