"""Authorization and CSRF regressions for source administration."""
import os
import tempfile
import time
from uuid import uuid4

# Importing this test in isolation must never touch the development database.
os.environ['JURIDIA_DATABASE_URL'] = (
    f'sqlite:///{tempfile.gettempdir().replace(chr(92), "/")}/juridia-source-tests-{uuid4()}.db'
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import sources
from app.main import Base, SessionLocal, SessionRow, app, attempts, engine
from app.models import LegalSource


@pytest.fixture(autouse=True)
def isolated_data(monkeypatch):
    Base.metadata.create_all(engine)
    attempts.clear()
    monkeypatch.setattr(sources, '_ADMIN_EMAILS', set())
    yield
    Base.metadata.drop_all(engine)


def register(client, email='ana@example.com'):
    result = client.post('/api/auth/register', json={
        'name': 'Ana', 'email': email, 'password': 'UnaClaveDePrueba123!',
    })
    assert result.status_code == 201, result.text
    return {'X-CSRF-Token': result.json()['csrf']}


def source_input():
    return {
        'slug': 'fuente-prueba', 'title': 'Fuente de prueba',
        'jurisdiction': 'Federal', 'authority': 'Autoridad', 'subject': 'Prueba',
    }


def test_unconfigured_admin_access_is_denied():
    with TestClient(app) as client:
        assert client.get('/api/admin/sources').status_code == 401
        headers = register(client)
        assert client.get('/api/admin/sources').status_code == 403
        assert client.post('/api/admin/sources', json=source_input(), headers=headers).status_code == 403
        with SessionLocal() as db:
            assert db.scalar(select(LegalSource)) is None


def test_allowlisted_admin_needs_own_csrf_for_all_mutations(monkeypatch):
    monkeypatch.setattr(sources, '_ADMIN_EMAILS', {'ana@example.com'})
    with TestClient(app) as admin, TestClient(app) as other:
        headers = register(admin)
        other_headers = register(other, 'beto@example.com')
        assert admin.get('/api/admin/sources').status_code == 200
        assert other.get('/api/admin/sources').status_code == 403
        for invalid in ({}, other_headers, {b'X-CSRF-Token': b'\xff'}):
            assert admin.post('/api/admin/sources', json=source_input(), headers=invalid).status_code == 403
        result = admin.post('/api/admin/sources', json=source_input(), headers=headers)
        assert result.status_code == 201, result.text
        version_url = '/api/admin/sources/fuente-prueba/versions'
        assert admin.post(version_url, json={'text': 'Prueba'}).status_code == 403
        result = admin.post(version_url, json={'text': 'Prueba'}, headers=headers)
        assert result.status_code == 201, result.text
        state_url = f'{version_url}/{result.json()["id"]}/state'
        assert admin.post(state_url, json={'action': 'activate'}).status_code == 403
        result = admin.post(state_url, json={'action': 'activate'}, headers=headers)
        assert result.status_code == 200, result.text
        assert result.json()['state'] == 'active'


def test_revoked_or_expired_admin_session_cannot_access_sources(monkeypatch):
    monkeypatch.setattr(sources, '_ADMIN_EMAILS', {'ana@example.com'})
    with TestClient(app) as client:
        register(client)
        with SessionLocal() as db:
            session = db.scalar(select(SessionRow))
            session.expires_at = time.time() - 1
            db.commit()
        assert client.get('/api/admin/sources').status_code == 401
        result = client.post('/api/auth/login', json={
            'email': 'ana@example.com', 'password': 'UnaClaveDePrueba123!',
        })
        headers = {'X-CSRF-Token': result.json()['csrf']}
        assert client.post('/api/auth/logout', headers=headers).status_code == 204
        assert client.get('/api/admin/sources').status_code == 401
