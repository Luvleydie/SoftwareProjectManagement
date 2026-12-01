"""Private, bounded vector indexes on the application's MySQL/SQLite database.

Each row is a complete document snapshot. JSON vectors use local cosine search
for this small MVP; this is not an approximate-nearest-neighbour vector server.
"""
from sqlalchemy import Column, Integer, JSON, String

from .database import Base


class VectorDocument(Base):
    __tablename__ = 'vector_documents'

    id = Column(String(64), primary_key=True)
    owner_id = Column(String(36), nullable=False, index=True)
    case_id = Column(String(36), nullable=False, index=True)
    document_id = Column(String(120), nullable=False, index=True)
    origin = Column(String(16), nullable=False)
    content_hash = Column(String(64), nullable=False)
    profile = Column(String(64), nullable=False, index=True)
    provider = Column(String(16), nullable=False)
    model = Column(String(120), nullable=False)
    dimensions = Column(Integer, nullable=False)
    chunker_version = Column(String(32), nullable=False)
    passages = Column(JSON, nullable=False)
    vectors = Column(JSON, nullable=False)
    created_at = Column(String(40), nullable=False)
