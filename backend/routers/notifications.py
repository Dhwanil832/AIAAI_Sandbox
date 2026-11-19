from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database import get_db
from core.dependencies import get_current_user
from models.user import User
from models.notification import Notification
from models.vision import VisionThread
from core.sandbox import get_sandbox_id
from sqlalchemy import or_

router = APIRouter()


@router.get("/")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    sandbox_id: str = Depends(get_sandbox_id)
):
    """Get all notifications for the current user, newest first. Own sandbox + untagged rows only."""
    notifications = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .filter(or_(Notification.sandbox_id == None, Notification.sandbox_id == sandbox_id))
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )

    unread_count = sum(1 for n in notifications if not n.is_read)

    return {
        "unread_count": unread_count,
        "notifications": [serialize(n, db) for n in notifications]
    }


@router.patch("/{notification_id}/read")
def mark_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark a single notification as read."""
    notif = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id
    ).first()

    if notif:
        notif.is_read = True
        db.commit()

    return {"ok": True}


@router.patch("/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark all notifications for the current user as read."""
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}


def serialize(n: Notification, db: Session = None) -> dict:
    data = {
        "id": n.id,
        "message": n.message,
        "report_id": n.report_id,
        "is_read": n.is_read,
        "notification_type": n.notification_type or "general",
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }
    # Photo-request notifications need the vision thread id so the UI can open the upload modal.
    if db is not None and data["notification_type"] == "vision_image_request" and n.report_id:
        thread = (
            db.query(VisionThread)
            .filter(VisionThread.report_id == n.report_id)
            .order_by(VisionThread.id.desc())
            .first()
        )
        if thread:
            data["metadata"] = {"thread_id": thread.id, "report_id": n.report_id}
    return data