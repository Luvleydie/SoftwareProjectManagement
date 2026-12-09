"""Migration guarantees without touching the configured development database."""
import hashlib

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.main import Artifact, Base, DraftVersion, SessionRow, UserRow
from app.models import LegalSource, SourceVersion
from app.practice_profiles import HistorySeed
from app.records import ActivityResource, ActivityRow, DocumentFile, ProfileRow
from app.vector_models import VectorDocument
from scripts import migrate_sqlite


@pytest.fixture
def databases(tmp_path):
    path = tmp_path / 'source.db'
    source = create_engine(f'sqlite:///{path.as_posix()}')
    target = create_engine(f'sqlite:///{(tmp_path / "target.db").as_posix()}')
    Base.metadata.create_all(source)
    Base.metadata.create_all(target)
    yield path, source, target
    source.dispose()
    target.dispose()


def add_user(db, identifier='owner', email='owner@example.invalid'):
    db.add(UserRow(id=identifier, name='María México', email=email, password_hash='test-hash'))


def populate(source):
    with Session(source) as db, db.begin():
        add_user(db)
        db.add(Artifact(id='case', owner_id='owner', case_id='case', kind='cases', data={'name': 'México'}))
        db.add(Artifact(id='document', owner_id='owner', case_id='case', kind='documents', data={'text': 'Descripción ⚖️'}))
        db.add(Artifact(id='draft', owner_id='owner', case_id='case', kind='drafts', data={'version': 2}))
        db.add(ProfileRow(owner_id='owner', data={'full_name': 'María México'}))
        db.add(DocumentFile(document_id='document', owner_id='owner', case_id='case', mime_type='image/jpeg', content=b'\x00\xffsynthetic-photo' * 9000))
        db.add(ActivityRow(id='event', owner_id='owner', case_id='case', action='document.uploaded', description='Fotografía guardada', created_at='2026-11-22T12:00:00Z'))
        db.add(ActivityResource(activity_id='event', resource_id='document', category='document'))
        db.add(HistorySeed(owner_id='owner', seed_key='riesgos-de-prueba'))
        for origin, owner_id, doc_id in [('private', 'owner', 'document'), ('official', '', 'official:source')]:
            db.add(VectorDocument(id=f'vector-{origin}', owner_id=owner_id, case_id='case' if owner_id else '',
                document_id=doc_id, origin=origin, content_hash='hash', profile='profile', provider='gemini',
                model='gemini-embedding-001', dimensions=3, chunker_version='test',
                passages=[{'passage': 'Descripción ⚖️'}], vectors=[[0.6, 0.8, 0.0]], created_at='2026-11-25T00:00:00Z'))
        for version in (1, 2):
            db.add(DraftVersion(draft_id='draft', version=version, owner_id='owner', case_id='case', data={'version': version, 'text': f'Revisión {version}'}))
        db.add(LegalSource(id='law', slug='ley-prueba', title='Ley de prueba', country='México', jurisdiction='Federal', authority='Autoridad de prueba', subject='Prueba', status='inactive'))
        db.flush()
        db.add(SourceVersion(id='law-version', source_id='law', version=1, state='draft', text='Ley de prueba ' * 7000, chunks=[{'text': 'Cláusula'}], embedding_json=[0.1, 0.2], embedding_status='pending', created_at='2026-11-22T12:00:00Z'))
        db.add(SessionRow(token_hash='session', user_id='owner', csrf='csrf', expires_at=12345.125))


def test_full_copy_preserves_private_bytes_json_versions_and_is_idempotent(databases):
    path, source, target = databases
    populate(source)
    original_digest = hashlib.sha256(path.read_bytes()).digest()
    first = migrate_sqlite._copy_data(source, target)
    second = migrate_sqlite._copy_data(source, target)
    assert first['document_files_copied'] == first['profiles_copied'] == first['activity_copied'] == 1
    assert first['activity_resources_copied'] == first['practice_history_seeds_copied'] == 1
    assert first['draft_versions_copied'] == 2
    assert first['source_versions_copied'] == first['legal_sources_copied'] == 1
    assert first['vector_documents_copied'] == 2
    assert first['sessions_omitted'] == second['sessions_omitted'] == 1
    assert all(count == 0 for key, count in second.items() if key.endswith('_copied'))
    with Session(source) as a, Session(target) as b:
        assert b.get(SessionRow, 'session') is None
        for model in migrate_sqlite.MODELS:
            originals = a.scalars(select(model)).all()
            copies = b.scalars(select(model)).all()
            columns = list(model.__table__.columns.keys())
            assert [[getattr(row, column) for column in columns] for row in originals] == [
                [getattr(row, column) for column in columns] for row in copies]
    assert hashlib.sha256(path.read_bytes()).digest() == original_digest


def test_legacy_database_can_omit_optional_tables(databases):
    _, source, target = databases
    for model in reversed(migrate_sqlite.MODELS[2:]):
        model.__table__.drop(source)
    SessionRow.__table__.drop(source)
    with Session(source) as db, db.begin():
        add_user(db)
        db.add(Artifact(id='case', owner_id='owner', case_id='case', kind='cases', data={'name': 'Legacy'}))
    counts = migrate_sqlite._copy_data(source, target)
    assert counts['users_copied'] == counts['artifacts_copied'] == 1
    assert counts['profiles_copied'] == counts['sessions_omitted'] == 0


def test_late_composite_key_conflict_rolls_back_all_new_rows(databases):
    _, source, target = databases
    populate(source)
    with Session(target) as db, db.begin():
        add_user(db)
        db.add(DraftVersion(draft_id='draft', version=2, owner_id='owner', case_id='case', data={'version': 2, 'text': 'Existing text'}))
    with pytest.raises(ValueError, match='Conflicto en draft_versions'):
        migrate_sqlite._copy_data(source, target)
    with Session(target) as db:
        assert db.get(Artifact, 'case') is None
        assert db.get(ProfileRow, 'owner') is None
        assert db.get(DocumentFile, 'document') is None
        assert db.get(DraftVersion, ('draft', 1)) is None
        assert db.get(DraftVersion, ('draft', 2)).data['text'] == 'Existing text'


def test_email_conflict_does_not_replace_destination_user(databases):
    _, source, target = databases
    with Session(source) as db, db.begin():
        add_user(db)
    with Session(target) as db, db.begin():
        add_user(db, identifier='different-owner')
    with pytest.raises(ValueError, match='Conflicto de correo'):
        migrate_sqlite._copy_data(source, target)
    with Session(target) as db:
        assert db.get(UserRow, 'owner') is None
        assert db.get(UserRow, 'different-owner') is not None


def test_orphan_private_data_aborts_the_transaction(databases):
    _, source, target = databases
    with Session(source) as db, db.begin():
        add_user(db)
        db.add(ProfileRow(owner_id='unknown-owner', data={'full_name': 'Orphan'}))
    with pytest.raises(ValueError, match='sin propietario'):
        migrate_sqlite._copy_data(source, target)
    with Session(target) as db:
        assert db.get(UserRow, 'owner') is None


@pytest.mark.parametrize('statement,message', [
    ('CREATE TABLE unknown_data (id TEXT)', 'tablas desconocidas'),
    ('ALTER TABLE users ADD COLUMN unknown_data TEXT', 'Columnas desconocidas'),
    ('DROP TABLE users', 'users y artifacts'),
])
def test_unknown_or_incomplete_schema_is_not_silently_ignored(databases, statement, message):
    _, source, target = databases
    with source.begin() as connection:
        connection.execute(text(statement))
    with pytest.raises(ValueError, match=message):
        migrate_sqlite._copy_data(source, target)


def test_public_entry_requires_mysql_and_existing_source(databases, monkeypatch):
    path, _, target = databases
    monkeypatch.setattr(migrate_sqlite, 'engine', target)
    with pytest.raises(ValueError, match='MySQL/MariaDB'):
        migrate_sqlite.migrate(path)
    with pytest.raises(ValueError, match='No existe'):
        migrate_sqlite.migrate(path.parent / 'missing.db')
