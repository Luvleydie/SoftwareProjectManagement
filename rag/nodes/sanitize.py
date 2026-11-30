"""Nodo 1 — Sanitización del binario no confiable.

Verificaciones deterministas (sin heurísticas ni IA):
  1. Tamaño máximo (configurable, default 20 MB).
  2. Tipo MIME real: reutiliza ``detected_mime`` si ya lo calculó
     ``validate_node``; si no, lo detecta por magic bytes propios.
  3. Extensión coherente con el tipo detectado.
  4. Rechazo de archivos con patrones peligrosos (macros, scripts embebidos),
     a menos que ``scan_passed=True`` del nodo validate (evita doble escaneo).
  5. Hash SHA-256 para deduplicación e integridad.

Nota: cuando el grafo incluye ``validate_node`` antes de este nodo, la
detección MIME y el escaneo ya están hechos y se reutilizan sin recálculo.
"""
from __future__ import annotations

import hashlib
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..state import PipelineState

from ..state import MIME_TO_DOCTYPE

# ── Magic bytes (fallback cuando validate_node no corrió) ────────────────────

MIME_TO_EXTENSIONS: dict[str, set[str]] = {
    'application/pdf': {'.pdf'},
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': {'.docx'},
    'text/plain': {'.txt', '.md', '.text'},
}

DANGEROUS_PATTERNS: list[tuple[str, bytes]] = [
    ('vba_macro',       b'VBAProject'),
    ('vba_macro',       b'_VBA_PROJECT'),
    ('javascript',      b'/JavaScript'),
    ('javascript',      b'/JS'),
    ('launch_action',   b'/Launch'),
    ('openaction',      b'/OpenAction'),
    ('embedded_file',   b'/EmbeddedFile'),
    ('acroform',        b'/AcroForm'),
]

DEFAULT_MAX_SIZE = 20 * 1024 * 1024


def _detect_mime_fallback(content: bytes, filename: str) -> str:
    """Detección de MIME por magic bytes, usada solo si validate_node no corrió."""
    if content[:4] == b'%PDF':
        return 'application/pdf'
    if content[:4] == b'PK\x03\x04' and b'word/' in content[:4096]:
        return 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    try:
        content[:8192].decode('utf-8')
        if content.count(b'\x00') / max(len(content), 1) < 0.01:
            return 'text/plain'
    except UnicodeDecodeError:
        pass
    raise ValueError(
        'No se pudo identificar el tipo de archivo. Solo se aceptan PDF, DOCX y TXT.'
    )


def _scan_dangerous(content: bytes) -> list[str]:
    """Escaneo básico de patrones peligrosos (fallback si validate_node no corrió)."""
    return list({label for label, pattern in DANGEROUS_PATTERNS if pattern in content})


# ── Nodo LangGraph ───────────────────────────────────────────────────────────

def sanitize_node(state: 'PipelineState') -> dict:
    """Nodo de sanitización: valida el binario y extrae metadatos básicos.

    Lee  : raw_content, original_filename, max_file_size,
           detected_mime (opcional, de validate_node),
           scan_passed   (opcional, de validate_node)
    Escribe: detected_mime, detected_type, sha256, file_size, status, steps
    """
    start = time.monotonic()
    content: bytes = state['raw_content']
    filename: str = state.get('original_filename', 'unknown')
    max_size: int = state.get('max_file_size', DEFAULT_MAX_SIZE)
    steps: list[dict] = list(state.get('steps', []))

    def _fail(msg: str, code: str) -> dict:
        elapsed = round((time.monotonic() - start) * 1000)
        steps.append({
            'step': 'sanitize', 'status': 'error',
            'duration_ms': elapsed, 'detail': msg,
        })
        return {
            'status': 'failed',
            'error_code': code,
            'error_message': msg,
            'steps': steps,
            'file_size': len(content),
        }

    # 1. Vacío
    if len(content) == 0:
        return _fail('El archivo está vacío.', 'EMPTY_FILE')

    # 2. Tamaño global (ya comprobado en validate_node si corrió, pero es
    #    barato repetirlo como defensa en profundidad)
    if len(content) > max_size:
        return _fail(
            f'El archivo excede el límite de {max_size // (1024 * 1024)} MB.',
            'TOO_LARGE',
        )

    # 3. Tipo real
    # Reutilizar detected_mime si validate_node ya lo calculó
    detected_mime: str | None = state.get('detected_mime')
    if not detected_mime:
        try:
            detected_mime = _detect_mime_fallback(content, filename)
        except ValueError as exc:
            return _fail(str(exc), 'UNKNOWN_TYPE')

    # 4. Extensión coherente
    ext = ('.' + filename.rsplit('.', 1)[-1].lower()) if '.' in filename else ''
    allowed = MIME_TO_EXTENSIONS.get(detected_mime, set())
    if ext and allowed and ext not in allowed:
        return _fail(
            f'La extensión "{ext}" no coincide con el contenido detectado ({detected_mime}).',
            'EXTENSION_MISMATCH',
        )

    # 5. Patrones peligrosos
    # Si validate_node ya escaneó y pasó, no repetir el escaneo básico.
    scan_passed: bool | None = state.get('scan_passed')
    if not scan_passed:
        threats = _scan_dangerous(content)
        if threats:
            return _fail(
                f'Contenido potencialmente peligroso: {", ".join(sorted(threats))}.',
                'DANGEROUS_CONTENT',
            )

    # 6. Hash SHA-256
    sha256 = hashlib.sha256(content).hexdigest()

    # Determinar tipo de documento
    doc_type = MIME_TO_DOCTYPE.get(detected_mime, 'txt')
    if hasattr(doc_type, 'value'):
        doc_type = doc_type.value

    elapsed = round((time.monotonic() - start) * 1000)
    steps.append({
        'step': 'sanitize', 'status': 'ok', 'duration_ms': elapsed,
        'detail': (
            f'Tipo: {detected_mime} | '
            f'SHA-256: {sha256[:12]}… | '
            f'{len(content):,} bytes'
        ),
    })

    return {
        'detected_mime': detected_mime,
        'detected_type': doc_type,
        'sha256': sha256,
        'file_size': len(content),
        'status': 'sanitizing',
        'steps': steps,
    }
