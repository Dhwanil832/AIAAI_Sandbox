from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from database import get_db
from core.dependencies import get_current_user
from core.sandbox import get_sandbox_id, wipe_sandbox, SANDBOX_ID_RE
from models.user import User
import json

router = APIRouter()


@router.post("/reset")
async def reset_sandbox(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """
    Manual 'Reset My Sandbox' button — wipes everything the caller's sandbox
    added (filed reports + historical uploads + notifications). Baseline is
    never touched. The reliable cleanup path, unlike the tab-close beacon.
    """
    result = await wipe_sandbox(sandbox_id, db)
    return {"message": "Sandbox reset", **result}


@router.post("/cleanup-beacon")
async def cleanup_beacon(request: Request, db: Session = Depends(get_db)):
    """
    Best-effort cleanup hit via navigator.sendBeacon() on tab close/refresh.
    No auth header support from sendBeacon, so this is intentionally
    unauthenticated — blast radius is limited to the single random sandbox_id
    supplied, which only that browser ever knew. Baseline is never touched.
    """
    try:
        body = await request.body()
        payload = json.loads(body.decode("utf-8")) if body else {}
    except Exception:
        payload = {}

    sandbox_id = payload.get("sandbox_id") if isinstance(payload, dict) else None
    if not isinstance(sandbox_id, str) or not SANDBOX_ID_RE.match(sandbox_id):
        return {"message": "No valid sandbox_id provided"}

    await wipe_sandbox(sandbox_id, db)
    return {"message": "Sandbox cleaned up"}
