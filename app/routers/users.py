"""Admin-only user management."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.models import Profile, User
from app.schemas import UserCreate, UserOut, UserUpdate
from app.security import hash_password

router = APIRouter(prefix="/api/users", tags=["users (admin)"], dependencies=[Depends(require_admin)])


def _load_profiles(db: Session, ids: list[int]) -> list[Profile]:
    profiles = db.query(Profile).filter(Profile.id.in_(ids)).all() if ids else []
    missing = set(ids) - {p.id for p in profiles}
    if missing:
        raise HTTPException(404, f"Profile(s) not found: {sorted(missing)}")
    return profiles


def _active_admin_count(db: Session) -> int:
    return db.query(User).filter(User.role == "admin", User.is_active.is_(True)).count()


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return db.query(User).order_by(User.id).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(or_(User.username == body.username, User.email == body.email)).first():
        raise HTTPException(409, "Username or email already registered")
    user = User(
        username=body.username,
        email=body.email,
        full_name=body.full_name,
        hashed_password=hash_password(body.password),
        role=body.role,
        profiles=_load_profiles(db, body.profile_ids),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")

    demoting = user.is_admin and (body.role == "user" or body.is_active is False)
    if demoting and _active_admin_count(db) <= 1:
        raise HTTPException(400, "Cannot demote or deactivate the last active admin")

    if body.email is not None:
        clash = db.query(User).filter(User.email == body.email, User.id != user_id).first()
        if clash:
            raise HTTPException(409, "Email already in use")
        user.email = body.email
    if body.full_name is not None:
        user.full_name = body.full_name
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password:
        user.hashed_password = hash_password(body.password)
    if body.profile_ids is not None:
        user.profiles = _load_profiles(db, body.profile_ids)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == admin.id:
        raise HTTPException(400, "You cannot delete your own account")
    if user.is_admin and _active_admin_count(db) <= 1:
        raise HTTPException(400, "Cannot delete the last active admin")
    db.delete(user)
    db.commit()
