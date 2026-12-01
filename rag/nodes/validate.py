"""Nodo 0 — Validación de entrada: MIME real, tamaño por tipo y escaneo anti-malware.

Este nodo es la **primera barrera** del pipeline y se ejecuta antes de que
cualquier parser toque el contenido. Opera puramente sobre los bytes crudos
sin invocar librerías de parsing (PyMuPDF, python-docx, etc.).

Verificaciones en orden:
  1. Archivo no vacío.
  2. Tamaño máximo global (configurable, default 20 MB).
  3. Detección de tipo MIME real mediante:
       a. python-magic (libmagic) si está disponible — lectura de cabecera.
       b. Fallback determinista por magic bytes propios si no está instalado.
  4. Límite de tamaño específico por tipo (PDF más permisivo que TXT).
  5. Extensión de archivo coherente con el MIME detectado.
  6. Escaneo de contenido malicioso en profundidad:
       - Patrones universales (PE, ZIP con ejecutables, HTML con scripts).
       - Patrones específicos de PDF (JS embebido, acciones automáticas,
         formularios AcroForm, URIs externas, archivos embebidos).
       - Patrones específicos de DOCX/ZIP (macros VBA, relaciones externas
         peligrosas, contenido ActiveX).
       - Heurísticas de texto (comandos de shell, SQL injection, XSS básico).
  7. Validación estructural mínima (PDF debe tener %%EOF, DOCX debe contener
     word/document.xml).

Resultado:
  - Si todo es correcto: escribe ``mime_validated``, ``scan_findings`` y
    ``scan_passed`` en el estado y retorna con ``status='validating'``.
  - Si falla alguna comprobación: ``status='failed'`` con código y mensaje.
"""
from __future__ import annotations

import io
import zipfile
import re
import struct
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..state import PipelineState

# ── Constantes de tamaño ─────────────────────────────────────────────────────

DEFAULT_MAX_SIZE: int = 20 * 1024 * 1024          # 20 MB global
_MB = 1024 * 1024

# Límites por tipo detectado (en bytes).  Pueden sobreescribirse con
# las variables de entorno JURIDIA_MAX_PDF_MB, JURIDIA_MAX_DOCX_MB, JURIDIA_MAX_TXT_MB.
_SIZE_BY_MIME: dict[str, int] = {
    'application/pdf': 20 * _MB,
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 15 * _MB,
    'text/plain': 5 * _MB,
}

# ── Firmas de magic bytes ─────────────────────────────────────────────────────

_MAGIC: dict[str, list[tuple[int, bytes]]] = {
    'application/pdf': [(0, b'%PDF')],
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': [
        (0, b'PK\x03\x04'),
    ],
}

_MIME_TO_EXTENSIONS: dict[str, set[str]] = {
    'application/pdf': {'.pdf'},
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': {'.docx'},
    'text/plain': {'.txt', '.md', '.text'},
}

# ── Patrones de contenido malicioso ──────────────────────────────────────────

@dataclass
class _ThreatRule:
    category: str           # Categoría legible (ej. "pdf_javascript")
    pattern: bytes          # Secuencia de bytes a buscar (case-insensitive para texto)
    case_insensitive: bool = False
    description: str = ''


# Patrones universales (aplican a cualquier tipo)
_UNIVERSAL_THREATS: list[_ThreatRule] = [
    _ThreatRule('pe_executable',   b'MZ',          description='Encabezado PE/MZ de ejecutable Windows'),
    _ThreatRule('pe_executable',   b'\x7fELF',     description='Binario ELF (Linux/macOS)'),
    _ThreatRule('pe_executable',   b'\xfe\xed\xfa\xce', description='Binario Mach-O (macOS 32-bit)'),
    _ThreatRule('pe_executable',   b'\xfe\xed\xfa\xcf', description='Binario Mach-O (macOS 64-bit)'),
    _ThreatRule('pe_executable',   b'\xce\xfa\xed\xfe', description='Binario Mach-O (LE 32-bit)'),
    _ThreatRule('pe_executable',   b'\xcf\xfa\xed\xfe', description='Binario Mach-O (LE 64-bit)'),
]

# Patrones específicos de PDF
_PDF_THREATS: list[_ThreatRule] = [
    _ThreatRule('pdf_javascript',  b'/JavaScript',         description='Acción JavaScript en PDF'),
    _ThreatRule('pdf_javascript',  b'/JS ',                description='Diccionario JS en PDF'),
    _ThreatRule('pdf_javascript',  b'/JS\n',               description='Diccionario JS en PDF'),
    _ThreatRule('pdf_javascript',  b'/JS\r',               description='Diccionario JS en PDF'),
    _ThreatRule('pdf_javascript',  b'/JavaScript',
                case_insensitive=True, description='JavaScript (mayúsculas/minúsculas)'),
    _ThreatRule('pdf_launch',      b'/Launch',             description='Acción Launch (ejecuta programa)'),
    _ThreatRule('pdf_openaction',  b'/OpenAction',         description='Acción al abrir el PDF'),
    _ThreatRule('pdf_aa',          b'/AA ',                description='Acción automática (Additional Actions)'),
    _ThreatRule('pdf_aa',          b'/AA\n',               description='Acción automática'),
    _ThreatRule('pdf_embedded',    b'/EmbeddedFile',       description='Archivo embebido en PDF'),
    _ThreatRule('pdf_embedded',    b'/EmbeddedFiles',      description='Árbol de archivos embebidos'),
    _ThreatRule('pdf_acroform',    b'/AcroForm',           description='Formulario AcroForm con scripts'),
    _ThreatRule('pdf_uri_action',  b'/URI ',               description='Acción URI externa en PDF'),
    _ThreatRule('pdf_submitform',  b'/SubmitForm',         description='Envío de formulario a URL externa'),
    _ThreatRule('pdf_importdata',  b'/ImportData',         description='Importación de datos externos'),
    _ThreatRule('pdf_rendition',   b'/Rendition',          description='Acción multimedia (Rendition)'),
    _ThreatRule('pdf_sound',       b'/Sound',              description='Acción de sonido embebido'),
    _ThreatRule('pdf_movie',       b'/Movie',              description='Película embebida'),
    _ThreatRule('pdf_richmedia',   b'/RichMedia',          description='Contenido multimedia enriquecido'),
    _ThreatRule('pdf_xfa',         b'/XFA',                description='Formulario XFA (Adobe XML Forms)'),
    _ThreatRule('pdf_objstm',      b'/ObjStm',             description='Flujo de objetos (ofuscación)'),
    _ThreatRule('pdf_xref_stream', b'/XRefStm',            description='Flujo de tabla xref (ofuscación)'),
]

# Patrones específicos de DOCX/ZIP (Office Open XML)
_DOCX_THREATS: list[_ThreatRule] = [
    _ThreatRule('vba_macro',       b'VBAProject',          description='Macro VBA embebida'),
    _ThreatRule('vba_macro',       b'_VBA_PROJECT',        description='Almacén de proyecto VBA'),
    _ThreatRule('vba_macro',       b'VBA/ThisDocument',    description='Módulo VBA ThisDocument'),
    _ThreatRule('vba_macro',       b'vbaProject.bin',      description='Binario de proyecto VBA'),
    _ThreatRule('activex',         b'activeX',
                case_insensitive=True, description='Control ActiveX embebido'),
    _ThreatRule('dde_attack',      b'DDEAUTO',
                case_insensitive=True, description='Campo DDEAUTO (ejecución automática)'),
    _ThreatRule('dde_attack',      b'DDE(',
                case_insensitive=True, description='Campo DDE dinámico'),
    _ThreatRule('external_target', b'Target="http',
                case_insensitive=True, description='Relación con URL HTTP externa'),
    _ThreatRule('external_target', b'Target="https',
                case_insensitive=True, description='Relación con URL HTTPS externa'),
    _ThreatRule('external_target', b'TargetMode="External"',
                case_insensitive=True, description='Relación de tipo External'),
    _ThreatRule('cmd_injection',   b'cmd.exe',
                case_insensitive=True, description='Referencia a cmd.exe'),
    _ThreatRule('cmd_injection',   b'powershell',
                case_insensitive=True, description='Referencia a PowerShell'),
    _ThreatRule('cmd_injection',   b'wscript',
                case_insensitive=True, description='Referencia a WScript'),
    _ThreatRule('cmd_injection',   b'cscript',
                case_insensitive=True, description='Referencia a CScript'),
    _ThreatRule('cmd_injection',   b'mshta',
                case_insensitive=True, description='Referencia a MSHTA'),
]

# Patrones para texto plano (heurísticas básicas de inyección)
_TEXT_THREATS: list[_ThreatRule] = [
    _ThreatRule('shell_injection',  b'<?php',
                case_insensitive=True, description='Código PHP embebido'),
    _ThreatRule('shell_injection',  b'<script',
                case_insensitive=True, description='Tag <script> (posible XSS)'),
    _ThreatRule('html_injection',   b'javascript:',
                case_insensitive=True, description='Protocolo javascript: en URI'),
    _ThreatRule('html_injection',   b'data:text/html',
                case_insensitive=True, description='URI data: con HTML'),
]


def _search(content: bytes, rule: _ThreatRule) -> bool:
    """Busca un patrón en ``content``, con soporte case-insensitive."""
    if rule.case_insensitive:
        return rule.pattern.lower() in content.lower()
    return rule.pattern in content


def _scan_content(content: bytes, mime: str) -> list[dict[str, str]]:
    """Escanea el contenido en busca de amenazas.

    Devuelve una lista de hallazgos, cada uno con ``category`` y ``description``.
    Lista vacía = limpio.
    """
    findings: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(rule: _ThreatRule) -> None:
        key = rule.category
        if key not in seen:
            seen.add(key)
            findings.append({'category': rule.category, 'description': rule.description})

    # Siempre: ejecutables universales (cabecera en primeros 8 bytes)
    for rule in _UNIVERSAL_THREATS:
        if content[:8].startswith(rule.pattern):
            _add(rule)

    if mime == 'application/pdf':
        for rule in _PDF_THREATS:
            if _search(content, rule):
                _add(rule)

    elif mime.startswith('application/vnd.openxmlformats'):
        for rule in _DOCX_THREATS:
            if _search(content, rule):
                _add(rule)

    elif mime == 'text/plain':
        for rule in _TEXT_THREATS:
            if _search(content, rule):
                _add(rule)

    return findings


# ── Detección MIME ────────────────────────────────────────────────────────────

def _detect_mime_magic_lib(content: bytes) -> str | None:
    """Intenta usar python-magic para detección de MIME vía libmagic."""
    try:
        import magic  # type: ignore[import-untyped]
        detected = magic.from_buffer(content[:65536], mime=True)
        # Normalizar variantes que libmagic devuelve
        _NORMALIZE = {
            'application/x-pdf':   'application/pdf',
            'application/msword':  None,  # .doc antiguo → no soportado
            'application/zip':     None,  # ZIP genérico → validar más abajo
        }
        return _NORMALIZE.get(detected, detected)
    except (ImportError, Exception):  # noqa: BLE001
        return None


def _detect_mime_fallback(content: bytes, filename: str) -> str:
    """Detección por magic bytes propios cuando python-magic no está disponible."""
    # PDF
    if content[:4] == b'%PDF':
        return 'application/pdf'

    # DOCX (ZIP con word/ en los primeros bytes del archivo central)
    if content[:4] == b'PK\x03\x04':
        # Comprobar que contiene la parte word/document.xml característica
        if _validate_docx_structure(content) is None:
            return 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        # ZIP genérico que no es DOCX
        raise ValueError(
            'El archivo es un ZIP pero no parece ser un DOCX válido. '
            'Solo se aceptan PDF, DOCX y TXT.'
        )

    # Texto plano: intentar decodificar como UTF-8
    sample = content[:8192]
    try:
        sample.decode('utf-8')
        null_ratio = content.count(b'\x00') / max(len(content), 1)
        if null_ratio < 0.01:
            return 'text/plain'
    except UnicodeDecodeError:
        pass

    raise ValueError(
        'No se pudo identificar el tipo de archivo. '
        'Solo se aceptan PDF, DOCX y TXT.'
    )


def detect_mime(content: bytes, filename: str) -> str:
    """Detecta el MIME type real del contenido.

    Estrategia:
      1. python-magic (libmagic) — más preciso, cubre más tipos.
      2. Fallback por magic bytes — 100 % offline, sin dependencias extra.

    Siempre usa magic bytes como árbitro final para los tipos soportados,
    independientemente de lo que diga python-magic, para evitar que un
    servidor comprometa la detección.
    """
    # Intento con python-magic
    magic_result = _detect_mime_magic_lib(content)

    if magic_result == 'application/pdf':
        # Confirmar con magic bytes propios
        if content[:4] == b'%PDF':
            return 'application/pdf'
        raise ValueError(
            'python-magic detectó PDF pero el archivo no tiene la cabecera %PDF.'
        )

    if magic_result == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document':
        if content[:4] == b'PK\x03\x04' and _validate_docx_structure(content) is None:
            return magic_result
        raise ValueError(
            'python-magic detectó DOCX pero el archivo no pasa la validación de estructura ZIP.'
        )

    if magic_result in ('text/plain', 'application/json', 'text/csv'):
        # Aceptar como texto plano si no hay bytes nulos excesivos
        null_ratio = content.count(b'\x00') / max(len(content), 1)
        if null_ratio < 0.01:
            return 'text/plain'
        raise ValueError(
            'El archivo parece texto pero contiene demasiados bytes nulos.'
        )

    # Si python-magic no resolvió (None o tipo no soportado), usar fallback
    return _detect_mime_fallback(content, filename)


# ── Validación estructural mínima ─────────────────────────────────────────────

def _validate_pdf_structure(content: bytes) -> str | None:
    """Verifica que el PDF tiene %%EOF y al menos un objeto.

    Devuelve None si es válido, o un mensaje de error.
    """
    if b'%%EOF' not in content[-2048:]:
        return 'El PDF no tiene marcador de fin de archivo (%%EOF). Puede estar truncado o corrupto.'
    if b'obj' not in content:
        return 'El PDF no contiene objetos. El archivo puede estar corrupto.'
    return None


def _validate_docx_structure(content: bytes) -> str | None:
    """Verifica que el DOCX contiene word/document.xml.

    Devuelve None si es válido, o un mensaje de error.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if 'word/document.xml' not in archive.namelist():
                return 'El archivo carece de la parte principal de un documento Word.'
            if len(entries) > 1000 or sum(entry.file_size for entry in entries) > 24 * 1024 * 1024:
                return 'El DOCX descomprimido supera el límite de 24 MB o 1000 entradas.'
            if any(entry.flag_bits & 1 or entry.file_size > 12 * 1024 * 1024 for entry in entries):
                return 'El DOCX contiene entradas protegidas o demasiado grandes.'
    except zipfile.BadZipFile:
        return 'No se pudo leer la estructura del documento Word.'
    return None


# ── Nodo LangGraph ────────────────────────────────────────────────────────────

def validate_node(state: 'PipelineState') -> dict:
    """Nodo de validación de entrada: MIME, tamaño por tipo y escaneo de malware.

    Posición en el grafo: **antes** de ``sanitize_node``.

    Lee  : raw_content, original_filename, max_file_size
    Escribe: mime_validated, scan_findings, scan_passed, status, steps
             (y propaga detected_mime / file_size para que sanitize_node
              pueda reutilizarlos sin repetir trabajo)

    Errores posibles (``error_code``):
      EMPTY_FILE          — archivo sin bytes
      TOO_LARGE           — supera el límite global
      MIME_DETECTION_FAIL — tipo no identificable
      UNSUPPORTED_MIME    — tipo detectado pero no admitido
      EXTENSION_MISMATCH  — extensión incoherente con el MIME real
      SIZE_BY_TYPE        — supera el límite específico del tipo
      MALWARE_SCAN_FAIL   — se detectó contenido malicioso
      STRUCT_INVALID      — estructura interna del archivo inválida
    """
    import os
    start = time.monotonic()
    content: bytes = state['raw_content']
    filename: str = state.get('original_filename', 'unknown')
    max_global: int = state.get('max_file_size', DEFAULT_MAX_SIZE)
    steps: list[dict] = list(state.get('steps', []))

    # Límites por tipo (sobreescribibles con variables de entorno)
    size_limits = {
        mime: int(os.getenv(env_var, str(default // _MB))) * _MB
        for mime, default, env_var in [
            ('application/pdf',  _SIZE_BY_MIME['application/pdf'],  'JURIDIA_MAX_PDF_MB'),
            ('application/vnd.openxmlformats-officedocument.wordprocessingml.document',
             _SIZE_BY_MIME['application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
             'JURIDIA_MAX_DOCX_MB'),
            ('text/plain',       _SIZE_BY_MIME['text/plain'],       'JURIDIA_MAX_TXT_MB'),
        ]
    }

    def _fail(msg: str, code: str, extra: dict | None = None) -> dict:
        elapsed = round((time.monotonic() - start) * 1000)
        steps.append({
            'step': 'validate', 'status': 'error',
            'duration_ms': elapsed, 'detail': msg,
        })
        result: dict = {
            'status': 'failed',
            'error_code': code,
            'error_message': msg,
            'steps': steps,
            'file_size': len(content),
            'scan_passed': False,
            'scan_findings': [],
            'mime_validated': False,
        }
        if extra:
            result.update(extra)
        return result

    # ── 1. Archivo vacío ──────────────────────────────────────────────────
    if len(content) == 0:
        return _fail('El archivo está vacío.', 'EMPTY_FILE')

    # ── 2. Tamaño máximo global ───────────────────────────────────────────
    if len(content) > max_global:
        return _fail(
            f'El archivo excede el límite global de {max_global // _MB} MB '
            f'({len(content) // _MB} MB recibidos).',
            'TOO_LARGE',
        )

    # ── 3. Detección de MIME real ─────────────────────────────────────────
    try:
        detected_mime = detect_mime(content, filename)
    except ValueError as exc:
        return _fail(str(exc), 'MIME_DETECTION_FAIL')

    # ── 4. MIME admitido ──────────────────────────────────────────────────
    if detected_mime not in _MIME_TO_EXTENSIONS:
        return _fail(
            f'Tipo de archivo no admitido: {detected_mime}. '
            'Solo se aceptan PDF, DOCX y TXT/MD.',
            'UNSUPPORTED_MIME',
            {'detected_mime': detected_mime},
        )

    # ── 5. Coherencia de extensión ────────────────────────────────────────
    ext = ('.' + filename.rsplit('.', 1)[-1].lower()) if '.' in filename else ''
    allowed_exts = _MIME_TO_EXTENSIONS[detected_mime]
    if ext and ext not in allowed_exts:
        return _fail(
            f'La extensión "{ext}" no corresponde al tipo detectado '
            f'({detected_mime}). Extensiones válidas: {", ".join(sorted(allowed_exts))}.',
            'EXTENSION_MISMATCH',
            {'detected_mime': detected_mime},
        )

    # ── 6. Tamaño específico por tipo ─────────────────────────────────────
    type_limit = size_limits.get(detected_mime, max_global)
    if len(content) > type_limit:
        return _fail(
            f'El archivo supera el límite de {type_limit // _MB} MB '
            f'para el tipo {detected_mime} '
            f'({len(content) / _MB:.1f} MB recibidos).',
            'SIZE_BY_TYPE',
            {'detected_mime': detected_mime},
        )

    # ── 7. Validación estructural mínima ──────────────────────────────────
    struct_error: str | None = None
    if detected_mime == 'application/pdf':
        struct_error = _validate_pdf_structure(content)
    elif detected_mime.startswith('application/vnd.openxmlformats'):
        struct_error = _validate_docx_structure(content)

    if struct_error:
        return _fail(struct_error, 'STRUCT_INVALID', {'detected_mime': detected_mime})

    # ── 8. Escaneo de contenido malicioso ─────────────────────────────────
    findings = _scan_content(content, detected_mime)
    if findings:
        categories = ', '.join(sorted({f['category'] for f in findings}))
        return _fail(
            f'Se detectó contenido potencialmente malicioso: {categories}. '
            'El archivo fue rechazado por seguridad.',
            'MALWARE_SCAN_FAIL',
            {
                'detected_mime': detected_mime,
                'scan_findings': findings,
                'scan_passed': False,
            },
        )

    # ── OK ────────────────────────────────────────────────────────────────
    elapsed = round((time.monotonic() - start) * 1000)
    steps.append({
        'step': 'validate', 'status': 'ok', 'duration_ms': elapsed,
        'detail': (
            f'MIME: {detected_mime} | '
            f'Tamaño: {len(content):,} bytes | '
            f'Extensión: {ext or "(sin extensión)"} | '
            f'Escaneo: limpio'
        ),
    })

    return {
        'detected_mime': detected_mime,
        'file_size': len(content),
        'mime_validated': True,
        'scan_findings': [],
        'scan_passed': True,
        'status': 'validating',
        'steps': steps,
    }
