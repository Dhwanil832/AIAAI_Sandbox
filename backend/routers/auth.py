from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from datetime import timedelta
from database import get_db
from models.user import User
from schemas.user import UserCreate, UserLogin, UserResponse, Token
from core.auth import hash_password, verify_password, create_access_token
from core.dependencies import get_current_admin, get_current_user
from config import settings
from core.sandbox import get_sandbox_id, SANDBOX_ID_RE

router = APIRouter()

@router.post("/register", response_model=UserResponse)
def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
    sandbox_id: str = Depends(get_sandbox_id)
):
    # Check if username already exists in baseline or this sandbox
    existing = db.query(User).filter(
        User.username == user_data.username,
        or_(User.sandbox_id == None, User.sandbox_id == sandbox_id)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already exists"
        )

    # Check if email already exists
    if user_data.email:
        existing_email = db.query(User).filter(
            User.email == user_data.email,
            or_(User.sandbox_id == None, User.sandbox_id == sandbox_id)
        ).first()
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already exists"
            )

    if user_data.role not in ("user", "admin"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Role must be 'user' or 'admin' — the coder account cannot be created here"
        )

    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        job_title=user_data.job_title,
        role=user_data.role,
        sandbox_id=sandbox_id
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@router.post("/login", response_model=Token)
def login(
    user_data: UserLogin,
    db: Session = Depends(get_db),
    x_sandbox_id: str = Header(None, alias="X-Sandbox-Id")
):
    # Baseline users log in anywhere; sandbox-created users only inside their own sandbox
    sb = x_sandbox_id if x_sandbox_id and SANDBOX_ID_RE.match(x_sandbox_id) else None
    candidates = db.query(User).filter(User.username == user_data.username).filter(
        or_(User.sandbox_id == None, User.sandbox_id == sb) if sb else User.sandbox_id == None
    ).all()
    user = next((u for u in candidates if u.sandbox_id), None) or next(iter(candidates), None)
    if not user or not verify_password(user_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is inactive"
        )

    access_token = create_access_token(
        data={"sub": user.username, "role": user.role, "uid": user.id},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/setup", response_model=UserResponse)
def setup_first_admin(
    user_data: UserCreate,
    db: Session = Depends(get_db)
):
    # Only works if no users exist at all
    user_count = db.query(User).count()
    if user_count > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Setup already complete. Use /auth/register with admin credentials."
        )

    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        job_title=user_data.job_title,
        role="admin"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user
