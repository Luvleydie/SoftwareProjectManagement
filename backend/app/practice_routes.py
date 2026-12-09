"""Reopen a private copy of each practice profile using this browser's cookie."""
import hashlib
import re
import secrets
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .main import COOKIE_NAME, SECURE_COOKIE, SessionRow, UserRow, db_session, session_data, start_session
from .practice_profiles import PROFILES, ensure_practice_history, seed_profile

PREFIX = '/api/auth/demo-profiles'
BROWSER_COOKIE = COOKIE_NAME + '_practice'
router = APIRouter(prefix=PREFIX, tags=['perfiles de práctica'])


def browser_key(request, response):
    token = request.cookies.get(BROWSER_COOKIE, '')
    if not re.fullmatch('[0-9a-f]{64}', token):
        token = secrets.token_hex(32)
        response.set_cookie(BROWSER_COOKIE, token, httponly=True, secure=SECURE_COOKIE, samesite='strict',
                            max_age=365 * 86400, path=PREFIX)
    return token


@router.get('')
def list_profiles(request: Request, response: Response):
    if getattr(request.app.state, 'shared_demo', False):
        return []
    browser_key(request, response)
    return [{'id': slug, 'name': profile.name, 'description': profile.description}
            for slug, profile in PROFILES.items()]


@router.post('/{slug}')
def open_profile(slug: str, request: Request, response: Response, db=Depends(db_session)):
    if getattr(request.app.state, 'shared_demo', False):
        raise HTTPException(403, 'Inicia sesión con tu cuenta o registra un usuario.')
    profile = PROFILES.get(slug)
    if not profile:
        raise HTTPException(404, 'El perfil de práctica no existe.')
    token = browser_key(request, response)
    digest = hashlib.sha256(f'{slug}:{token}'.encode()).hexdigest()
    email = f'{digest}@practice.invalid'
    marker = '!practice:' + slug
    lookup = select(UserRow).where(UserRow.email == email)
    user = db.scalar(lookup)
    old_cookie = request.cookies.get(COOKIE_NAME, '')
    if old_cookie:
        session = db.get(SessionRow, hashlib.sha256(old_cookie.encode()).hexdigest())
        if session and session.expires_at > time.time():
            if user and user.id == session.user_id and user.password_hash == marker:
                if ensure_practice_history(db, user, profile):
                    db.commit()
                return session_data(user, session.csrf)
            raise HTTPException(409, 'Cierra la sesión actual para abrir otro perfil.')
    if not user:
        user = UserRow(id=str(uuid4()), name=profile.name, email=email, password_hash=marker)
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            # Another tab may have created the same copy while our SELECT was running.
            db.rollback()
            user = db.scalar(lookup)
            if not user:
                raise
        else:
            seed_profile(db, user, profile)
    if user.password_hash != marker:
        raise HTTPException(409, 'No se pudo abrir el perfil de práctica.')
    ensure_practice_history(db, user, profile)
    return start_session(db, user, response)
