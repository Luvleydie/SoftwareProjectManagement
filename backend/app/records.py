"""Small private account stores; image bytes never appear in workspace JSON."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Column, LargeBinary, String
from sqlalchemy.dialects.mysql import MEDIUMBLOB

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


class DocumentReviewRow(Base):
    __tablename__ = 'document_reviews'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=False, index=True)
    document_id = Column(String(36), nullable=False, index=True)
    created_at = Column(String(40), nullable=False, index=True)
    data = Column(JSON, nullable=False)


def record_activity(db, owner_id, action, description, case_id=None):
    db.add(ActivityRow(id=str(uuid4()), owner_id=owner_id, action=action,
                       description=description[:300], case_id=case_id or None,
                       created_at=datetime.now(timezone.utc).isoformat()))


def activity_dict(row):
    return {key: getattr(row, key) for key in ('id', 'action', 'description', 'case_id', 'created_at')}
