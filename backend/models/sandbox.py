from sqlalchemy import Column, String, DateTime
from datetime import datetime
from database import Base


class SandboxSession(Base):
    """
    Tracks one demo sandbox's lifecycle. The sandbox_id is generated client-side
    (fresh on every full page load) and sent as the X-Sandbox-Id header on every
    request. last_active_at is touched on every request and drives the 2-hour
    idle-timeout purge in core/sandbox.py.
    """
    __tablename__ = "sandbox_sessions"

    sandbox_id = Column(String, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_active_at = Column(DateTime, default=datetime.utcnow)
