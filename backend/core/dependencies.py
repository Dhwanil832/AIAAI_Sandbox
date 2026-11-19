from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from database import get_db
from core.auth import decode_access_token
from models.user import User

security = HTTPBearer()

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
    x_sandbox_id: str = Header(None, alias="X-Sandbox-Id"),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    username: str = payload.get("sub")
    if username is None:
        raise credentials_exception

    # Usernames are only unique per scope, so tokens carry the user id
    uid = payload.get("uid")
    if uid is not None:
        user = db.query(User).filter(User.id == uid).first()
    else:
        user = db.query(User).filter(User.username == username, User.sandbox_id == None).first()
    if user is None:
        raise credentials_exception

    # Deactivating a user must cut off tokens they already hold, not just block new logins
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is deactivated")

    # A sandbox-created user's token is only valid inside the sandbox that created it
    if user.sandbox_id and not x_sandbox_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="X-Sandbox-Id header is required")
    if user.sandbox_id and user.sandbox_id != x_sandbox_id:
        raise credentials_exception

    return user

def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


def get_current_admin_or_coder(current_user: User = Depends(get_current_user)) -> User:
    """
    Admin-gated endpoints that the coder role also needs access to (e.g.
    uploading historical data) — coder uploads land in baseline instead of
    a sandbox, but the endpoint itself is shared.
    """
    if current_user.role not in ("admin", "coder"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user