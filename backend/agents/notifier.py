"""
notifier.py
───────────
Creates in-app notification records for users.

Triggers:
1. Report submitted → notify all admins (supervisor alert)
2. Report status → needs_more_info → notify the reporter
3. Witness nominated → notify the nominated witness
"""

from sqlalchemy import or_
from sqlalchemy.orm import Session
from models.notification import Notification
from models.report import IncidentReport
from models.user import User


def _report_sandbox_id(report_id: int, db: Session):
    """Sandbox a report belongs to (None for baseline) so its notifications are scoped/wiped with it."""
    row = db.query(IncidentReport.sandbox_id).filter(IncidentReport.id == report_id).first()
    return row[0] if row else None


def notify_admins_on_submit(report_id: int, incident_type: str, location: str, db: Session, sandbox_id: str = None) -> None:
    """
    Notify all active admins when a new report is submitted.
    Called from routers/chat.py after db.commit().
    """
    try:
        admins = db.query(User).filter(
            User.role == "admin",
            User.is_active == True,
            or_(User.sandbox_id == None, User.sandbox_id == sandbox_id)
        ).all()

        message = f"New {incident_type} report #{report_id} submitted"
        if location:
            message += f" — {location}"

        for admin in admins:
            notif = Notification(
                user_id=admin.id,
                message=message,
                report_id=report_id,
                sandbox_id=sandbox_id,
            )
            db.add(notif)

        db.commit()
        print(f"[notifier] notified {len(admins)} admin(s) about report #{report_id}")

    except Exception as e:
        print(f"[notifier] failed to notify admins: {e}")


def notify_reporter_needs_info(report_id: int, reporter_user_id: int, review_note: str, db: Session) -> None:
    """
    Notify the reporter when an admin marks their report as needs_more_info.
    Called from routers/reports.py after status update.
    """
    try:
        message = f"Report #{report_id} needs more information"
        if review_note:
            preview = review_note[:80] + "..." if len(review_note) > 80 else review_note
            message += f": {preview}"

        notif = Notification(
            user_id=reporter_user_id,
            message=message,
            report_id=report_id,
            sandbox_id=_report_sandbox_id(report_id, db),
        )
        db.add(notif)
        db.commit()
        print(f"[notifier] notified user {reporter_user_id} about report #{report_id} needing info")

    except Exception as e:
        print(f"[notifier] failed to notify reporter: {e}")


def notify_witness_nominated(
    report_id: int,
    witness_user_id: int,
    person_involved: str,
    location: str,
    datetime_str: str,
    db: Session
) -> None:
    """
    Notify a user that they have been nominated as a witness to an incident.
    Called from routers/reports.py POST /{report_id}/nominate-witness.

    The notification message contains only: person involved, location, date.
    No narrative, no summary — to avoid anchoring the witness's account.
    """
    try:
        parts = []
        if person_involved:
            parts.append(f"involving {person_involved}")
        if location:
            parts.append(f"at {location}")
        if datetime_str:
            parts.append(f"on {datetime_str}")

        context = " ".join(parts) if parts else f"on report #{report_id}"
        message = f"You were nominated as a witness to an incident {context}. Please share your account."

        notif = Notification(
            user_id=witness_user_id,
            message=message,
            report_id=report_id,
            notification_type="witness",
            sandbox_id=_report_sandbox_id(report_id, db),
        )
        db.add(notif)
        db.commit()
        print(f"[notifier] notified witness user {witness_user_id} for report #{report_id}")

    except Exception as e:
        print(f"[notifier] failed to notify witness: {e}")


def notify_reporter_photo_request(report_id: int, reporter_user_id: int, message: str, db: Session) -> None:
    """Ask the reporter for photos after the vision reasoning gate decides they'd help. Caller commits."""
    db.add(Notification(
        user_id=reporter_user_id,
        message=message or f"Photos would help the investigation of report #{report_id}",
        report_id=report_id,
        notification_type="vision_image_request",
        sandbox_id=_report_sandbox_id(report_id, db),
    ))


def notify_admins_secondary_hazard(report_id: int, observation: str, db: Session) -> None:
    """Alert admins that a reporter confirmed a hazard missing from the original report. Caller commits."""
    sandbox_id = _report_sandbox_id(report_id, db)
    for admin in db.query(User).filter(
        User.role == "admin", User.is_active == True,
        or_(User.sandbox_id == None, User.sandbox_id == sandbox_id)
    ).all():
        db.add(Notification(
            user_id=admin.id,
            message=f"A reporter confirmed an unreported hazard on report #{report_id}: {observation}",
            report_id=report_id,
            notification_type="secondary_hazard_confirmed",
            sandbox_id=sandbox_id,
        ))
