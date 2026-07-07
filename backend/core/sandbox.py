from fastapi import Header, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from database import get_db, SessionLocal
from models.sandbox import SandboxSession
from models.report import IncidentReport
from models.historical import HistoricalIncident
from models.notification import Notification
from core.qdrant import delete_points

IDLE_TIMEOUT = timedelta(hours=2)
PURGE_INTERVAL_SECONDS = 15 * 60  # how often the background loop checks for idle sandboxes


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

    session = db.query(SandboxSession).filter(SandboxSession.sandbox_id == x_sandbox_id).first()
    now = datetime.utcnow()
    if session:
        session.last_active_at = now
    else:
        session = SandboxSession(sandbox_id=x_sandbox_id, created_at=now, last_active_at=now)
        db.add(session)
    db.commit()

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

    if report_ids:
        delete_points([rid + 1_000_000 for rid in report_ids])
        db.query(IncidentReport).filter(IncidentReport.id.in_(report_ids)).delete(synchronize_session=False)

    if historical_ids:
        delete_points(historical_ids)
        db.query(HistoricalIncident).filter(HistoricalIncident.id.in_(historical_ids)).delete(synchronize_session=False)

    db.query(Notification).filter(Notification.sandbox_id == sandbox_id).delete(synchronize_session=False)
    db.query(SandboxSession).filter(SandboxSession.sandbox_id == sandbox_id).delete(synchronize_session=False)

    db.commit()

    print(f"[sandbox] wiped sandbox={sandbox_id} reports={len(report_ids)} historical={len(historical_ids)}")
    return {"reports_deleted": len(report_ids), "historical_deleted": len(historical_ids)}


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
                print(f"[sandbox] idle purge failed for {session.sandbox_id}: {e}")
        if idle:
            print(f"[sandbox] idle purge complete — {len(idle)} sandbox(es) wiped")
    finally:
        db.close()
