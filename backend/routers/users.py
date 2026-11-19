from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from database import get_db
from models.user import User
from models.report import IncidentReport
from models.vision import VisionThread
from models.notification import Notification
from models.unfinished import UnfinishedReport
from schemas.user import UserUpdate, UserResetPassword, UserResponse, UserListResponse
from core.auth import hash_password
from core.dependencies import get_current_admin_or_coder
from core.sandbox import get_sandbox_id, user_scope_filter, can_manage_user
from sqlalchemy import or_
from datetime import datetime

router = APIRouter()


class UserCreate(BaseModel):
    username: str
    password: str
    email: Optional[str] = None
    job_title: Optional[str] = None
    role: str = "user"


@router.post("/", response_model=UserResponse, status_code=201)
def create_user(
    body: UserCreate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_or_coder),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Admin only — create a new user (in the caller's sandbox; baseline when the coder does it)."""
    new_scope = None if current_admin.role == "coder" else sandbox_id
    if len(body.username.strip()) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    if body.role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="Role must be 'user' or 'admin'")

    existing = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(User.username == body.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already taken")

    if body.email:
        existing_email = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(User.email == body.email).first()
        if existing_email:
            raise HTTPException(status_code=400, detail="Email already in use")

    new_user = User(
        username=body.username.strip(),
        hashed_password=hash_password(body.password),
        email=body.email or None,
        job_title=body.job_title or None,
        role=body.role,
        is_active=True,
        created_at=datetime.utcnow(),
        sandbox_id=new_scope
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    print(f"[users] user {new_user.username} created by admin {current_admin.username}")
    return new_user


@router.get("/", response_model=UserListResponse)
def list_users(
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_or_coder),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Admin only — list baseline users plus users created in the caller's sandbox."""
    users = user_scope_filter(db.query(User), current_admin, sandbox_id).order_by(User.created_at.desc()).all()
    return {"total": len(users), "users": users}


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_or_coder),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Admin only — get a single user by ID."""
    user = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    updates: UserUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_or_coder),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Admin only — update a user's email, job title, role, or active status."""
    user = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id != current_admin.id and not can_manage_user(user, current_admin, sandbox_id):
        raise HTTPException(status_code=403, detail="Demo accounts are read-only — you can manage users you created in this sandbox")

    if user.role == "coder":
        raise HTTPException(status_code=403, detail="The coder account cannot be modified")

    if user.id == current_admin.id and updates.is_active is False:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")

    if user.id == current_admin.id and updates.role and updates.role != "admin":
        raise HTTPException(status_code=400, detail="You cannot change your own role")

    if updates.email is not None:
        existing = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(
            User.email == updates.email,
            User.id != user_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")
        user.email = updates.email

    if updates.job_title is not None:
        user.job_title = updates.job_title

    if updates.role is not None:
        if updates.role not in ("user", "admin"):
            raise HTTPException(status_code=400, detail="Role must be 'user' or 'admin'")
        user.role = updates.role

    if updates.is_active is not None:
        user.is_active = updates.is_active

    db.commit()
    db.refresh(user)
    print(f"[users] user {user.username} updated by admin {current_admin.username}")
    return user


@router.post("/{user_id}/reset-password", response_model=UserResponse)
def reset_password(
    user_id: int,
    body: UserResetPassword,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_or_coder),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Admin only — reset a user's password."""
    user = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id != current_admin.id and not can_manage_user(user, current_admin, sandbox_id):
        raise HTTPException(status_code=403, detail="Demo accounts are read-only — you can manage users you created in this sandbox")

    if user.role == "coder":
        raise HTTPException(status_code=403, detail="The coder account cannot be modified")

    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    user.hashed_password = hash_password(body.new_password)
    db.commit()
    db.refresh(user)
    print(f"[users] password reset for {user.username} by admin {current_admin.username}")
    return user


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_or_coder),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Admin only — delete a user. Cannot delete your own account."""
    user = user_scope_filter(db.query(User), current_admin, sandbox_id).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id != current_admin.id and not can_manage_user(user, current_admin, sandbox_id):
        raise HTTPException(status_code=403, detail="Demo accounts are read-only — you can manage users you created in this sandbox")

    if user.role == "coder":
        raise HTTPException(status_code=403, detail="The coder account cannot be deleted")

    if user.id == current_admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    # Reports and vision threads must keep their author, so a user who filed any can't be hard-deleted
    # (this used to surface as a 500 from the foreign key). Deactivate them instead.
    has_reports = db.query(IncidentReport.id).filter(IncidentReport.user_id == user.id).first()
    has_threads = db.query(VisionThread.id).filter(VisionThread.triggered_by_user_id == user.id).first()
    if has_reports or has_threads:
        raise HTTPException(
            status_code=409,
            detail="This user has submitted reports, so they can't be deleted. Deactivate the account instead."
        )

    # Purely personal records go with the user
    db.query(Notification).filter(Notification.user_id == user.id).delete(synchronize_session=False)
    db.query(UnfinishedReport).filter(UnfinishedReport.user_id == user.id).delete(synchronize_session=False)

    db.delete(user)
    db.commit()
    print(f"[users] user {user.username} deleted by admin {current_admin.username}")
    return {"message": f"User '{user.username}' deleted successfully"}