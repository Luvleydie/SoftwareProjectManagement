"""Real AI integration smoke using only synthetic data and an isolated DB.

Run from backend/: .venv/Scripts/python.exe scripts/verify_cloud_ai.py --vectors
Defaults to Gemini. --provider gemini/openai explicitly uses that API and
its private server key, may consume quota, and sends only the synthetic fixture.
No production database or user files are used.
"""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time
from uuid import uuid4


class VerificationFailure(Exception):
    pass


def emit(stage, **values):
    print(json.dumps({'stage': stage, **values}, ensure_ascii=True), flush=True)


def require(condition, message):
    if not condition:
        raise VerificationFailure(message)


def safe_detail(value):
    # Only application errors are shown, never entire upstream responses/bodies.
    return re.sub(r'(?:sk-|AQ\.|AIza)[A-Za-z0-9_-]+', '[REDACTED]', str(value))[:600]


def expect(response, status, stage):
    if response.status_code != status:
        detail = None
        try:
            detail = response.json().get('detail')
        except (ValueError, AttributeError):
            pass
        suffix = f': {safe_detail(detail)}' if isinstance(detail, str) else ''
        raise VerificationFailure(f'{stage}: HTTP {response.status_code}, expected {status}{suffix}')
    return response.json() if response.content else None


def synthetic_photo():
    from PIL import Image, ImageDraw, ImageFont

    def font(size, bold=False):
        candidates = [
            Path('C:/Windows/Fonts') / ('arialbd.ttf' if bold else 'arial.ttf'),
            Path('/usr/share/fonts/truetype/dejavu') / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'),
        ]
        for candidate in candidates:
            if candidate.is_file():
                return ImageFont.truetype(str(candidate), size)
        try:
            return ImageFont.truetype('DejaVuSans.ttf', size)
        except OSError:
            return ImageFont.load_default(size=size)

    image = Image.new('RGB', (1600, 1000), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((35, 35, 1565, 965), outline='#30464b', width=3)
    draw.text((70, 75), 'FICHA DE IDENTIFICACION SINTETICA', fill='#20353a', font=font(55, True))
    draw.text((70, 150), 'NO VALIDA - DATOS FICTICIOS PARA PRUEBAS', fill='#9a2727', font=font(43, True))
    draw.line((70, 230, 1530, 230), fill='#60767b', width=2)
    rows = [
        ('NOMBRE DEL TITULAR', 'ANA LOPEZ GARCIA'),
        ('CURP', 'LOGA900101MDFPRN09'),
        ('FECHA DE NACIMIENTO', '1990-01-01'),
        ('FECHA DE VIGENCIA', '2030-12-31'),
    ]
    y = 275
    for label, value in rows:
        draw.text((70, y), label, fill='#43575c', font=font(31))
        draw.text((70, y + 44), value, fill='black', font=font(54, True))
        y += 145
    draw.text((70, 910), 'Esta ficha no es una identificacion oficial y no acredita identidad.', fill='#43575c', font=font(28))
    result = io.BytesIO()
    image.save(result, format='JPEG', quality=95)
    return 'data:image/jpeg;base64,' + base64.b64encode(result.getvalue()).decode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', choices=('openai', 'gemini'), default='gemini')
    parser.add_argument('--model', default=None)
    parser.add_argument('--skip-chat', action='store_true', help='Only verify photo extraction and comparison.')
    parser.add_argument('--skip-scan', action='store_true', help='Only verify a generated legal orientation answer.')
    parser.add_argument('--vectors', action='store_true', help='Verify real embeddings, indexing and retrieval using synthetic text.')
    args = parser.parse_args()
    args.model = args.model or {'openai': 'gpt-4.1-mini', 'gemini': 'gemini-3.5-flash-lite'}[args.provider]
    if args.skip_chat and args.skip_scan:
        parser.error('Choose at most one of --skip-chat and --skip-scan.')

    # Establish isolated configuration before importing anything from the app.
    workdir = Path(tempfile.mkdtemp(prefix='better-call-saul-live-ai-')).resolve()
    database = workdir / 'verification.db'
    os.environ['JURIDIA_DATABASE_URL'] = 'sqlite:///' + database.as_posix()
    os.environ['JURIDIA_AI_PROVIDER'] = args.provider
    os.environ['JURIDIA_EMBED_PROVIDER'] = args.provider
    os.environ['JURIDIA_EMBED_DIMENSIONS'] = '768'
    os.environ[{'openai': 'JURIDIA_OPENAI_MODEL', 'gemini': 'JURIDIA_GEMINI_MODEL'}[args.provider]] = args.model
    if args.provider != 'openai':
        os.environ['OPENAI_API_KEY'] = ''
    if args.provider != 'gemini':
        os.environ['GEMINI_API_KEY'] = ''
    os.environ['JURIDIA_ADMIN_EMAILS'] = ''
    os.environ['JURIDIA_ALLOWED_ORIGINS'] = 'http://testserver'
    os.environ['JURIDIA_SECURE_COOKIES'] = 'false'
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    engine = None
    started = time.monotonic()
    passed = []
    status = 1
    stage = 'initialization'
    try:
        from fastapi.testclient import TestClient
        from app.main import app, engine as app_engine
        from app.document_review import comparable

        engine = app_engine
        with TestClient(app) as client:
            health = expect(client.get('/api/health'), 200, 'health')
            require(health['ai']['provider'] == args.provider, 'Unexpected AI provider.')
            require(health['ai']['available'], 'The selected AI provider is not available.')
            emit('ready', provider=args.provider, model=args.model, data='synthetic only', database='temporary isolated SQLite')
            registration = expect(client.post('/api/auth/register', json={
                'name': 'Prueba local de IA', 'email': f'qa-live-{uuid4()}@example.com',
                'password': secrets.token_urlsafe(24),
            }), 201, 'register')
            client.headers['X-CSRF-Token'] = registration['csrf']
            profile = {'full_name': 'ANA LOPEZ GARCIA', 'curp': 'LOGA900101MDFPRN09',
                       'birth_date': '1990-01-01', 'address': '', 'state': 'Durango', 'phone': ''}
            expect(client.put('/api/profile', json=profile), 200, 'profile')
            case = {'id': str(uuid4()), 'name': 'Prueba sintética de corrección CURP', 'country': 'México',
                    'region': 'Durango', 'locality': 'Durango', 'date': '2026-11-22',
                    'matter': 'Trámites e identidad', 'context': 'Prueba técnica con datos ficticios.',
                    'status': 'En preparación', 'procedure_id': 'curp-correccion'}
            expect(client.put(f'/api/cases/{case["id"]}', json=case), 200, 'case')
            passed.extend(['register', 'profile', 'case'])

            if not args.skip_scan:
                stage = 'scan'
                emit(stage, status='running', note='Real vision inference with synthetic data only.')
                scan_started = time.monotonic()
                document = expect(client.post('/api/documents/scan', json={
                    'case_id': case['id'], 'name': 'ficha-sintetica-no-valida.jpg',
                    'kind': 'identification', 'image_data': synthetic_photo(), 'consent': True,
                }), 201, stage)
                scan = document.get('scan')
                require(scan is not None, 'Photo saved but extraction failed: ' + safe_detail(document.get('scan_error', 'unknown')))
                emit('scan_result', duration_ms=round((time.monotonic() - scan_started) * 1000),
                     fields={key: scan.get(key) for key in ('full_name', 'curp', 'birth_date', 'expiry_date', 'document_kind', 'readable', 'confidence')},
                     provider=document.get('generation', {}).get('provider'))
                require(document.get('generation', {}).get('provider') == args.provider, 'Scan used an unexpected provider.')
                require(document['generation'].get('model') == args.model, 'Unexpected scan model.')
                require(scan.get('readable') is True, 'The synthetic photo was not marked readable.')
                require(comparable(scan.get('full_name', '')) == comparable(profile['full_name']), 'Extracted name differs from the synthetic fixture.')
                require(scan.get('curp', '').upper() == profile['curp'], 'Extracted CURP differs from the synthetic fixture.')
                file_response = client.get(f'/api/documents/{document["id"]}/file')
                require(file_response.status_code == 200 and file_response.headers.get('content-type') == 'image/jpeg', 'The photo was not persisted privately.')
                workspace = expect(client.get('/api/workspace'), 200, 'workspace')
                require(any(row['id'] == document['id'] and row.get('scan') for row in workspace['documents']), 'Extraction was not persisted.')
                expect(client.put('/api/profile', json={**profile, 'full_name': 'BEATRIZ LOPEZ GARCIA'}), 200, 'change_profile')
                workspace = expect(client.get('/api/workspace'), 200, 'workspace_after_change')
                updated = next(row for row in workspace['documents'] if row['id'] == document['id'])
                codes = [issue['code'] for issue in updated['review']['issues']]
                require('PROFILE_FULL_NAME' in codes, 'Changing the profile did not create the expected mismatch alert.')
                passed.extend(['real_vision_name', 'real_vision_curp', 'private_photo_persistence', 'profile_mismatch_alert'])
                emit('scan_verified', status='passed', mismatch_codes=codes)

            selected_ids = []
            if args.vectors:
                stage = 'vector_index'
                from app.vector_search import index_catalog
                indexed_catalog = index_catalog()
                emit('catalog_index', **indexed_catalog)
                text = 'Ficha sintética. Nombre: ANA LOPEZ GARCIA. Folio de prueba: MX-7281. Este documento no tiene validez legal.'
                indexed_document = expect(client.post('/api/documents', json={
                    'id': str(uuid4()), 'case_id': case['id'], 'name': 'ficha-vectorial-prueba.txt',
                    'text': text, 'size': len(text.encode()), 'created_at': '2026-11-25T00:00:00Z',
                }), 201, 'synthetic_document')
                index = expect(client.post(f'/api/cases/{case["id"]}/vector-index', json={'consent': True}), 200, stage)
                require(index['indexed_documents'] == index['total_documents'] and index['dimensions'] == 768, 'Incomplete vector index.')
                selected_ids = [indexed_document['id']]
                passed.extend(['real_catalog_embeddings', 'real_private_embeddings'])
                emit('vector_index_verified', status='passed', documents=index['total_documents'], chunks=index['indexed_chunks'], dimensions=index['dimensions'])

            if not args.skip_chat:
                stage = 'chat'
                emit(stage, status='running', note='Real generation using the limited Mexican source catalogue.')
                chat_started = time.monotonic()
                answer = expect(client.post('/api/consultations', json={
                    'case_id': case['id'], 'document_ids': selected_ids, 'mode': 'ai', 'consent': True,
                    'question': ('Indica el folio de prueba de mi documento seleccionado y cita ese documento. Después, ' if args.vectors else '') + 'según la guía de corrección de CURP del catálogo, ¿qué documentos debe preparar una persona adulta mexicana por nacimiento que acude personalmente? Distingue lo obligatorio de lo opcional y usa únicamente las fuentes proporcionadas.',
                }), 201, stage)
                require(answer.get('generation', {}).get('provider') == args.provider, 'Chat used an unexpected provider.')
                require(answer['generation'].get('model') == args.model, 'Unexpected chat model.')
                require(bool(answer.get('answer', '').strip()), 'The generated answer is empty.')
                if args.vectors:
                    require(answer['generation'].get('retrieval', {}).get('method') == 'vector', 'Chat did not use vector retrieval.')
                    require('MX-7281' in answer['answer'], 'Missing synthetic fact from retrieved document.')
                    require(any(c['document_id'] in selected_ids for c in answer['citations']), 'Missing private citation.')
                    passed.extend(['real_semantic_retrieval', 'validated_private_citation'])
                official = [citation for citation in answer.get('citations', []) if citation.get('origin') == 'official']
                require(bool(official), 'The answer has no server-validated official citation.')
                require(all(citation.get('url', '').startswith('https://') for citation in official), 'Official citation URL missing.')
                workspace = expect(client.get('/api/workspace'), 200, 'workspace_after_chat')
                require(any(row['id'] == answer['id'] for row in workspace['consultations']), 'The generated consultation was not persisted.')
                passed.extend(['real_legal_answer', 'validated_official_citations', 'consultation_persistence'])
                emit('chat_verified', status='passed', duration_ms=round((time.monotonic() - chat_started) * 1000),
                     answer_characters=len(answer['answer']), official_citations=len(official),
                     provider=answer['generation']['provider'], model=answer['generation']['model'])
        status = 0
    except VerificationFailure as error:
        emit('failure', failed_stage=stage, error=safe_detail(error))
    except Exception as error:
        # Tracebacks can contain HTTP bodies; expose only the exception class.
        emit('failure', failed_stage=stage, error_type=type(error).__name__)
    finally:
        if engine is not None:
            engine.dispose()
        # Exact files in this newly created directory only; no recursive deletion.
        try:
            for suffix in ('', '-journal', '-wal', '-shm'):
                target = Path(str(database) + suffix)
                require(target.parent.resolve() == workdir, 'Unexpected cleanup target.')
                for attempt in range(10):
                    try:
                        target.unlink(missing_ok=True)
                        break
                    except PermissionError:
                        if attempt == 9:
                            raise
                        time.sleep(.2)
            workdir.rmdir()
        except Exception as error:
            status = 1
            emit('cleanup_failure', error_type=type(error).__name__)
        emit('summary', status='passed' if status == 0 else 'failed', checks=passed,
             duration_ms=round((time.monotonic() - started) * 1000), provider=args.provider, model=args.model)
    return status


if __name__ == '__main__':
    raise SystemExit(main())
