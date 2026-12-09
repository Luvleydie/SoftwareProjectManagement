"""Small private account stores; image bytes never appear in workspace JSON."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Column, ForeignKey, LargeBinary, String
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import relationship

from .database import Base


class ProfileRow(Base):
    __tablename__ = 'profiles'
    owner_id = Column(String(36), primary_key=True)
    data = Column(JSON, nullable=False)


class DocumentFile(Base):
    __tablename__ = 'document_files'
    document_id = Column(String(36), primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=False, index=True)
    mime_type = Column(String(80), nullable=False)
    content = Column(LargeBinary().with_variant(MEDIUMBLOB(), 'mysql', 'mariadb'), nullable=False)


class ActivityRow(Base):
    __tablename__ = 'activity'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=True, index=True)
    action = Column(String(80), nullable=False)
    description = Column(String(300), nullable=False)
    created_at = Column(String(40), nullable=False, index=True)


class ActivityResource(Base):
    """Optional links extend activity recorded by earlier database versions."""
    __tablename__ = 'activity_resources'
    activity_id = Column(String(36), ForeignKey('activity.id', ondelete='CASCADE'), primary_key=True)
    resource_id = Column(String(36), nullable=True)
    category = Column(String(20), nullable=True)
    activity = relationship(ActivityRow)


class ProcedureReviewRow(Base):
    """Latest orientation for one case. The input fingerprint guards against stale results."""
    __tablename__ = 'procedure_reviews'
    case_id = Column(String(36), ForeignKey('artifacts.id', ondelete='CASCADE'), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    data = Column(JSON, nullable=False)


class DocumentReviewRow(Base):
    __tablename__ = 'document_reviews'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=False, index=True)
    document_id = Column(String(36), nullable=False, index=True)
    created_at = Column(String(40), nullable=False, index=True)
    data = Column(JSON, nullable=False)


def record_activity(db, owner_id, action, description, case_id=None, *, resource_id=None, created_at=None, category=None):
    identifier = str(uuid4())
    event = ActivityRow(id=identifier, owner_id=owner_id, action=action,
                        description=description[:300], case_id=case_id or None,
                        created_at=created_at or datetime.now(timezone.utc).isoformat())
    db.add(event)
    if resource_id or category:
        db.add(ActivityResource(activity=event, resource_id=resource_id, category=category))
