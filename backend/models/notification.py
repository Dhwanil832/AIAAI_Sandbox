from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    message = Column(String, nullable=False)
    report_id = Column(Integer, nullable=True)   # Which report this notification is about
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Type: "general" (default) | "witness" — used by frontend to route click behaviour
    notification_type = Column(String, nullable=True, default="general")

    # Sandbox scoping — notifications generated inside a sandbox are wiped with it.
    # Baseline notifications aren't a concept here (notifications are inherently a
    # live/per-session signal), so this is just used for sandbox cleanup.
    sandbox_id = Column(String, nullable=True, index=True)

    user = relationship("User", backref="notifications")