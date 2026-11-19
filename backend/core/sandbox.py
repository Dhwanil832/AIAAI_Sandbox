import re
from fastapi import Header, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from database import get_db, SessionLocal
from models.sandbox import SandboxSession
from models.report import IncidentReport
from models.historical import HistoricalIncident
from models.notification import Notification
from models.user import User
from models.unfinished import UnfinishedReport
from models.vision import VisionThread
from models.unfinished import UploadedFile
from core.qdrant import delete_points
from core.minio import client as minio_client
from config import settings

IDLE_TIMEOUT = timedelta(hours=2)
PURGE_INTERVAL_SECONDS = 15 * 60  # how often the background loop checks for idle sandboxes
SANDBOX_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")  # crypto.randomUUID() fits; blocks junk/huge ids


def get_sandbox_id(
    x_sandbox_id: str = Header(None, alias="X-Sandbox-Id"),
    db: Session = Depends(get_db),
) -> str:
    """
    Reads the sandbox id from the X-Sandbox-Id header (generated client-side,
    fresh per full page load) and touches its last_active_at so the idle
    timeout never fires mid-use. Required for any endpoint that reads or
    writes sandboxed data — the coder role doesn't use this.
    """
    if not x_sandbox_id:
        raise HTTPException(status_code=400, detail="X-Sandbox-Id header is required")
    if not SANDBOX_ID_RE.match(x_sandbox_id):
        raise HTTPException(status_code=400, detail="X-Sandbox-Id header is malformed")

    session = db.query(SandboxSession).filter(SandboxSession.sandbox_id == x_sandbox_id).first()
    now = datetime.utcnow()
    if session:
        session.last_active_at = now
    else:
        session = SandboxSession(sandbox_id=x_sandbox_id, created_at=now, last_active_at=now)
        db.add(session)
    try:
        db.commit()
    except IntegrityError:
        # Two first requests for a brand-new sandbox raced on the primary key; the other one won.
        db.rollback()

    return x_sandbox_id


def scope_filter(query, model, current_user, sandbox_id: str):
    """
    Restricts a query to what the caller is allowed to see:
    - coder: baseline rows only (their own account's data IS the baseline)
    - everyone else: baseline rows + their own sandbox's rows
    """
    if current_user.role == "coder":
        return query.filter(model.is_baseline == True)
    return query.filter(
        or_(model.is_baseline == True, model.sandbox_id == sandbox_id)
    )


def user_scope_filter(query, current_user, sandbox_id: str):
    """Users visible to the caller: baseline users plus users created in their own sandbox."""
    return query.filter(or_(User.sandbox_id == None, User.sandbox_id == sandbox_id))


def can_manage_user(target, current_user, sandbox_id: str) -> bool:
    """
    Sandbox admins may only touch users created in their own sandbox, so a visitor can never
    reset/delete/deactivate the seeded demo accounts. The coder (baseline editor) manages
    baseline users. The coder account itself is never editable.
    """
    if target.role == "coder":
        return False
    if current_user.role == "coder":
        return target.sandbox_id is None
    return target.sandbox_id == sandbox_id


def draft_scope_filter(query, current_user, sandbox_id: str):
    """Unfinished drafts: the coder's are NULL-tagged; everyone else's are private to their sandbox."""
    if current_user.role == "coder":
        return query.filter(UnfinishedReport.sandbox_id == None)
    return query.filter(UnfinishedReport.sandbox_id == sandbox_id)


def is_in_scope(row, current_user, sandbox_id: str) -> bool:
    """Same rule as scope_filter, applied to an already-fetched row."""
    if current_user.role == "coder":
        return bool(row.is_baseline)
    return bool(row.is_baseline) or row.sandbox_id == sandbox_id


def tag_for_write(current_user) -> dict:
    """
    Returns the (is_baseline, sandbox_id) kwargs a new row should be created with,
    based on who's writing it. Coder writes land in baseline; everyone else's
    writes are scoped to their own sandbox.
    """
    if current_user.role == "coder":
        return {"is_baseline": True, "sandbox_id": None}
    return {"is_baseline": False}  # caller fills in sandbox_id


async def wipe_sandbox(sandbox_id: str, db: Session) -> dict:
    """
    Deletes everything tagged with this sandbox_id — never touches baseline rows.
    Used by the manual reset button, the tab-close beacon, and the idle purge job.
    """
    report_ids = [
        r.id for r in
        db.query(IncidentReport.id).filter(IncidentReport.sandbox_id == sandbox_id).all()
    ]
    historical_ids = [
        h.id for h in
        db.query(HistoricalIncident.id).filter(HistoricalIncident.sandbox_id == sandbox_id).all()
    ]

    user_ids = [u.id for u in db.query(User.id).filter(User.sandbox_id == sandbox_id).all()]
    draft_ids = [d.id for d in db.query(UnfinishedReport.id).filter(UnfinishedReport.sandbox_id == sandbox_id).all()]

    image_paths = []
    if draft_ids:
        for (paths,) in db.query(VisionThread.image_paths).filter(VisionThread.unfinished_report_id.in_(draft_ids)).all():
            image_paths.extend(p.get("path") if isinstance(p, dict) else p for p in (paths or []))
        db.query(VisionThread).filter(VisionThread.unfinished_report_id.in_(draft_ids)).delete(synchronize_session=False)
        db.query(UploadedFile).filter(UploadedFile.unfinished_report_id.in_(draft_ids)).delete(synchronize_session=False)
        db.query(UnfinishedReport).filter(UnfinishedReport.id.in_(draft_ids)).delete(synchronize_session=False)

    if report_ids:
        # Children first: vision_threads / uploaded_files hold FKs to incident_reports
        for (paths,) in db.query(VisionThread.image_paths).filter(VisionThread.report_id.in_(report_ids)).all():
            image_paths.extend(p.get("path") if isinstance(p, dict) else p for p in (paths or []))
        db.query(VisionThread).filter(VisionThread.report_id.in_(report_ids)).delete(synchronize_session=False)
        db.query(UploadedFile).filter(UploadedFile.report_id.in_(report_ids)).delete(synchronize_session=False)
        db.query(IncidentReport).filter(IncidentReport.id.in_(report_ids)).delete(synchronize_session=False)

    if historical_ids:
        db.query(HistoricalIncident).filter(HistoricalIncident.id.in_(historical_ids)).delete(synchronize_session=False)

    db.query(Notification).filter(Notification.sandbox_id == sandbox_id).delete(synchronize_session=False)
    if user_ids:
        db.query(Notification).filter(Notification.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(VisionThread).filter(VisionThread.triggered_by_user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    db.query(SandboxSession).filter(SandboxSession.sandbox_id == sandbox_id).delete(synchronize_session=False)

    # DB first: if it fails nothing external is half-deleted and a retry still finds everything
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    # External stores are best-effort once the DB is clean (delete_points swallows its own errors)
    delete_points([rid + 1_000_000 for rid in report_ids] + historical_ids)
    for path in filter(None, image_paths):
        try:
            minio_client.remove_object(settings.MINIO_BUCKET, path)
        except Exception as e:
            print(f"[sandbox] minio cleanup failed for {path}: {e}")

    print(f"[sandbox] wiped sandbox={sandbox_id} reports={len(report_ids)} historical={len(historical_ids)} users={len(user_ids)} drafts={len(draft_ids)}")
    return {"reports_deleted": len(report_ids), "historical_deleted": len(historical_ids),
            "users_deleted": len(user_ids), "drafts_deleted": len(draft_ids)}


async def purge_idle_sandboxes():
    """
    Background loop target — finds sandboxes idle for longer than IDLE_TIMEOUT
    and wipes them. Runs in main.py's lifespan on a fixed interval.
    """
    db = SessionLocal()
    try:
        cutoff = datetime.utcnow() - IDLE_TIMEOUT
        idle = db.query(SandboxSession).filter(SandboxSession.last_active_at < cutoff).all()
        for session in idle:
            try:
                await wipe_sandbox(session.sandbox_id, db)
            except Exception as e:
                db.rollback()
                print(f"[sandbox] idle purge failed for {session.sandbox_id}: {e}")
        if idle:
            print(f"[sandbox] idle purge complete — {len(idle)} sandbox(es) wiped")
    finally:
        db.close()
