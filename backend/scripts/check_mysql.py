"""Verify account/document persistence in MySQL with isolated synthetic rows.

Run from backend: .venv/Scripts/python.exe scripts/check_mysql.py
Only this script's randomly identified test rows are removed after the check.
"""
import hashlib
import random
import sys
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import database_status, engine  # noqa: E402
from app.main import Artifact, Base, DraftVersion, SessionRow, UserRow  # noqa: E402
from app.models import LegalSource, SourceVersion  # noqa: E402
from app.records import ActivityRow, DocumentFile, ProfileRow  # noqa: E402


def main():
    if engine.dialect.name not in {'mysql', 'mariadb'}:
        raise RuntimeError('Esta verificación requiere MySQL/MariaDB.')
    Base.metadata.create_all(engine)
    user_id, artifact_id, document_id, draft_id, activity_id, source_id, version_id = (
        str(uuid4()) for _ in range(7)
    )
    session_id = uuid4().hex + uuid4().hex
    expires_at = time.time() + 43200.125
    created_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    payload = {'text': 'Contrato: México, cláusula, niño, ⚖️. ' * 5000, 'ids': [artifact_id], 'version': 1}
    profile = {'full_name': 'Persona sintética Ñ', 'state': 'México', 'address': 'Domicilio de prueba 🏠'}
    legal_text = 'Contenido sintético para probar persistencia, sin valor jurídico. México ⚖️.\n' * 2000
    # Valid, deterministic JPEG data above the 64 KiB BLOB limit. No real photo
    # or personal information is used and no AI provider is contacted.
    image = Image.frombytes('RGB', (512, 512), random.Random(42).randbytes(512 * 512 * 3))
    buffer = BytesIO()
    image.save(buffer, format='JPEG', quality=90)
    photo = buffer.getvalue()
    assert len(photo) > 65535
    assert len(legal_text.encode('utf-8')) > 65535
    drafts = [{'version': number, 'text': f'Borrador sintético {number}: México ⚖️'} for number in (1, 2)]
    try:
        with Session(engine) as db, db.begin():
            db.add(UserRow(id=user_id, name='Comprobación MySQL', email=f'check-{user_id}@example.invalid', password_hash='disabled-test-account'))
            db.add(Artifact(id=artifact_id, owner_id=user_id, case_id=artifact_id, kind='cases', data=payload))
            db.add(Artifact(id=document_id, owner_id=user_id, case_id=artifact_id, kind='documents', data={'id': document_id, 'name': 'Imagen sintética', 'size': len(photo)}))
            db.add(Artifact(id=draft_id, owner_id=user_id, case_id=artifact_id, kind='drafts', data=drafts[-1]))
            db.add(SessionRow(token_hash=session_id, user_id=user_id, csrf='test-only', expires_at=expires_at))
            db.add(ProfileRow(owner_id=user_id, data=profile))
            db.add(DocumentFile(document_id=document_id, owner_id=user_id, case_id=artifact_id, mime_type='image/jpeg', content=photo))
            db.add(ActivityRow(id=activity_id, owner_id=user_id, case_id=artifact_id, action='verification.created', description='Verificación sintética: México ⚖️', created_at=created_at))
            for draft in drafts:
                db.add(DraftVersion(draft_id=draft_id, version=draft['version'], owner_id=user_id, case_id=artifact_id, data=draft))
            db.add(LegalSource(id=source_id, slug=f'check-{source_id}', title='Fuente sintética de prueba ⚖️', country='México', jurisdiction='Prueba', authority='Verificación local', subject='Prueba', status='inactive'))
            db.flush()
            db.add(SourceVersion(id=version_id, source_id=source_id, version=1, state='draft', text=legal_text, chunks=[{'text': 'Niño, cláusula, México ⚖️'}], embedding_status='pending', created_at=created_at))
        with Session(engine) as db:
            assert db.get(Artifact, artifact_id).data == payload, 'No se conservó el documento JSON/Unicode.'
            assert abs(db.get(SessionRow, session_id).expires_at - expires_at) < 0.001, 'La caducidad perdió precisión.'
            assert db.get(UserRow, user_id).name == 'Comprobación MySQL'
            assert db.get(ProfileRow, user_id).data == profile, 'No se conservó el perfil.'
            stored_photo = db.get(DocumentFile, document_id)
            assert stored_photo.owner_id == user_id and stored_photo.case_id == artifact_id
            assert stored_photo.mime_type == 'image/jpeg'
            assert len(stored_photo.content) == len(photo), 'La imagen fue truncada.'
            assert hashlib.sha256(stored_photo.content).digest() == hashlib.sha256(photo).digest(), 'Los bytes de la imagen cambiaron.'
            assert db.get(ActivityRow, activity_id).description == 'Verificación sintética: México ⚖️'
            assert db.get(ActivityRow, activity_id).created_at == created_at
            for draft in drafts:
                assert db.get(DraftVersion, (draft_id, draft['version'])).data == draft, 'No se conservó una versión del borrador.'
            assert db.get(LegalSource, source_id).title == 'Fuente sintética de prueba ⚖️'
            assert db.get(SourceVersion, version_id).text == legal_text, 'El texto de la fuente fue truncado.'
            assert db.get(SourceVersion, version_id).chunks == [{'text': 'Niño, cláusula, México ⚖️'}]
        print(database_status())
        print(f'OK: persistencia entre sesiones, perfil, historial, 2 versiones, imagen JPEG de {len(photo)} bytes y fuente de {len(legal_text.encode("utf-8"))} bytes.')
        print('OK: JSON mayor a 64 KB, Unicode con emojis, precisión de caducidad e integridad SHA-256 de la imagen. Sin llamadas a IA.')
    finally:
        with Session(engine) as db, db.begin():
            db.execute(delete(SourceVersion).where(SourceVersion.id == version_id, SourceVersion.source_id == source_id))
            db.execute(delete(LegalSource).where(LegalSource.id == source_id, LegalSource.slug == f'check-{source_id}'))
            db.execute(delete(DraftVersion).where(DraftVersion.draft_id == draft_id, DraftVersion.owner_id == user_id))
            db.execute(delete(ActivityRow).where(ActivityRow.id == activity_id, ActivityRow.owner_id == user_id))
            db.execute(delete(DocumentFile).where(DocumentFile.document_id == document_id, DocumentFile.owner_id == user_id))
            db.execute(delete(ProfileRow).where(ProfileRow.owner_id == user_id))
            db.execute(delete(Artifact).where(Artifact.id.in_((artifact_id, document_id, draft_id)), Artifact.owner_id == user_id))
            db.execute(delete(SessionRow).where(SessionRow.token_hash == session_id, SessionRow.user_id == user_id))
            db.execute(delete(UserRow).where(UserRow.id == user_id))
        with Session(engine) as db:
            for model, condition in (
                (UserRow, UserRow.id == user_id),
                (SessionRow, SessionRow.token_hash == session_id),
                (Artifact, Artifact.owner_id == user_id),
                (ProfileRow, ProfileRow.owner_id == user_id),
                (DocumentFile, DocumentFile.owner_id == user_id),
                (ActivityRow, ActivityRow.owner_id == user_id),
                (DraftVersion, DraftVersion.owner_id == user_id),
                (SourceVersion, SourceVersion.id == version_id),
                (LegalSource, LegalSource.id == source_id),
            ):
                assert db.scalar(select(model).where(condition)) is None, 'Quedaron filas de verificación sin limpiar.'
        print('OK: eliminadas y verificadas únicamente las filas sintéticas de esta ejecución.')


if __name__ == '__main__':
    try:
        main()
    except SQLAlchemyError:
        # Never print driver exceptions: they may include connection credentials
        # or huge bound payloads. The script's nonzero exit signals the failure.
        print('Falló la verificación de MySQL. Revisa conexión, permisos y tipos de columnas; no se muestran credenciales ni contenido.', file=sys.stderr)
        sys.exit(1)
