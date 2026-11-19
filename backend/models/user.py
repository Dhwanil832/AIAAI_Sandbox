from sqlalchemy import Column, Integer, String, Boolean, DateTime, Index, text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, index=True, nullable=False)
    email = Column(String, index=True, nullable=True)
    hashed_password = Column(String, nullable=False)
    role = Column(String, default="user")  # "user" or "admin"
    job_title = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # NULL = baseline/seeded user (read-only to sandbox admins); set = created inside that sandbox
    sandbox_id = Column(String, nullable=True, index=True)

    # relationships
    reports = relationship("IncidentReport", back_populates="user")
    unfinished_reports = relationship("UnfinishedReport", back_populates="user")

    __table_args__ = (
        Index("uq_users_username_baseline", "username", unique=True, postgresql_where=text("sandbox_id IS NULL")),
        Index("uq_users_username_sandbox", "username", "sandbox_id", unique=True, postgresql_where=text("sandbox_id IS NOT NULL")),
        Index("uq_users_email_baseline", "email", unique=True, postgresql_where=text("sandbox_id IS NULL AND email IS NOT NULL")),
        Index("uq_users_email_sandbox", "email", "sandbox_id", unique=True, postgresql_where=text("sandbox_id IS NOT NULL AND email IS NOT NULL")),
    )
