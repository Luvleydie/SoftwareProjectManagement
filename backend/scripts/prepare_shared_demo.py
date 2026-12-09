"""Prepara una cuenta de visita con datos ficticios en el SQLite de la demo externa."""
import json
import os
import secrets
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from sqlalchemy import select, text


def main():
    backend = Path(__file__).resolve().parents[1]
    folder = backend.parent / 'tmp' / 'shared-demo'
    folder.mkdir(parents=True, exist_ok=True)
    database = folder / 'demo.sqlite3'
    access = folder / 'acceso.json'
    os.environ['JURIDIA_DATABASE_URL'] = 'sqlite:///' + database.as_posix()
    sys.path.insert(0, str(backend))
    from app.main import Base, SessionLocal, UserRow, engine, hasher
    from app.practice_profiles import PROFILES, ensure_practice_history, seed_profile

    email = 'visita.saul@example.com'
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as db:
        # Serialize initial seed and credential creation, including two start commands at once.
        db.execute(text('BEGIN IMMEDIATE'))
        user = db.scalar(select(UserRow).where(UserRow.email == email))
        if user and not access.is_file():
            raise SystemExit('La cuenta ya existe y falta su archivo de acceso. Los datos se conservan.')
        if not access.exists():
            password = os.environ.get('BCS_DEMO_PASSWORD') or secrets.token_urlsafe(18)
            if not 12 <= len(password) <= 128:
                raise SystemExit('Usa una contraseña de visita de entre 12 y 128 caracteres.')
            new_access = {'email': email, 'password': password}
            with NamedTemporaryFile('w', dir=folder, encoding='utf-8', delete=False) as stream:
                json.dump(new_access, stream)
            Path(stream.name).replace(access)
        credentials = json.loads(access.read_text(encoding='utf-8'))
        if credentials.get('email') != email:
            raise SystemExit('El archivo de acceso no corresponde a esta cuenta de visita.')
        if user:
            from argon2.exceptions import InvalidHashError, VerificationError
            try:
                hasher.verify(user.password_hash, credentials['password'])
            except (InvalidHashError, VerificationError):
                raise SystemExit('El acceso guardado no coincide con la cuenta. Los datos se conservan.') from None
        else:
            profile = PROFILES['marina']
            user = UserRow(id=str(uuid4()), name=profile.name, email=email,
                           password_hash=hasher.hash(credentials['password']))
            db.add(user)
            db.flush()
            seed_profile(db, user, profile)
            ensure_practice_history(db, user, profile)
    print(f'Cuenta de visita preparada. Acceso local: {access}')


if __name__ == '__main__':
    main()
