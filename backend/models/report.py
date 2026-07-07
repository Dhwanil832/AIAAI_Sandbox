from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class IncidentReport(Base):
    __tablename__ = "incident_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Core report data
    report_json = Column(JSON, nullable=False)

    # Context document — full narrative, chat history, everything
    # Also stores witness_accounts: [{username, submitted_at, account}]
    # and ai_summary: str (generated from all accounts)
    context_document = Column(JSON, nullable=True)

    # Creator info
    creator_name = Column(String, nullable=False)
    creator_job_title = Column(String, nullable=False)

    # Last modified
    last_modified_name = Column(String, nullable=True)
    last_modified_job = Column(String, nullable=True)

    # Flagging
    flagged = Column(Boolean, default=False)
    flag_reason = Column(String, nullable=True)

    # Similar incidents — filled by similarity agent on submit
    similar_incidents = Column(JSON, nullable=True)
    supervisor_notified = Column(Boolean, default=False)

    # Witness nominations — list of {username, status, nominated_at, submitted_at}
    # status: "pending" | "submitted"
    witness_nominations = Column(JSON, nullable=True, default=None)

    # Review workflow
    # Status: submitted → under_review → approved / needs_more_info / closed
    status = Column(String, default="submitted", nullable=False)
    review_note = Column(Text, nullable=True)
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    last_modified_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Sandbox scoping — baseline rows (filed by the coder account) are visible to
    # every sandbox; sandboxed rows are visible only within their own sandbox.
    is_baseline = Column(Boolean, default=False, nullable=False)
    sandbox_id = Column(String, nullable=True, index=True)

    # Relationships
    user = relationship("User", back_populates="reports")
    uploaded_files = relationship("UploadedFile", back_populates="report")
    vision_threads = relationship("VisionThread", back_populates="report")