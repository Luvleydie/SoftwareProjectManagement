"""Bounded OpenAI/Gemini inference with validated, private error handling."""
import base64
import binascii
import hashlib
import json
import os
import re
import time
from copy import deepcopy
from datetime import datetime, timezone
from threading import BoundedSemaphore, Lock

import httpx
import anyio
from pydantic import BaseModel, ValidationError

PROMPT_VERSION = 'better-call-saul-mexico-v3'
OPENAI_RESPONSES_URL = 'https://api.openai.com/v1/responses'
GEMINI_MODELS_URL = 'https://generativelanguage.googleapis.com/v1beta/models'
_generation_slot = BoundedSemaphore(2)
_state_lock = Lock()
_last_result: dict = {}


class AIError(Exception):
    """Only safe, actionable messages belong here; never upstream bodies or keys."""


def provider_name() -> str:
    provider = os.getenv('JURIDIA_AI_PROVIDER', 'gemini').strip().lower()
    if provider not in {'openai', 'gemini'}:
        raise AIError('Configura JURIDIA_AI_PROVIDER como openai o gemini en el servidor. Los modelos locales no están habilitados.')
    return provider


def model_name() -> str:
    if provider_name() == 'openai':
        return os.getenv('JURIDIA_OPENAI_MODEL', 'gpt-4.1-mini').strip() or 'gpt-4.1-mini'
    if provider_name() == 'gemini':
        model = os.getenv('JURIDIA_GEMINI_MODEL', 'gemini-3.5-flash-lite').strip() or 'gemini-3.5-flash-lite'
        if not re.fullmatch(r'gemini-[A-Za-z0-9][A-Za-z0-9._-]{0,99}', model):
            raise AIError('JURIDIA_GEMINI_MODEL debe ser un identificador de modelo Gemini, sin rutas ni parámetros.')
        return model


def _bounded_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise AIError(f'{name} debe ser un número entero en la configuración del servidor.') from None
    if not minimum <= value <= maximum:
        raise AIError(f'{name} debe estar entre {minimum} y {maximum}.')
    return value


def request_timeout(images=False) -> int:
    """Total cloud I/O deadline, including connection, upload and response body."""
    return (_bounded_setting('JURIDIA_AI_VISION_TIMEOUT_SECONDS', 60, 10, 90) if images
            else _bounded_setting('JURIDIA_AI_TIMEOUT_SECONDS', 30, 5, 45))


def _output_limit(schema, images) -> int:
    if images:
        return _bounded_setting('JURIDIA_AI_VISION_OUTPUT_TOKENS', 3000, 512, 6000)
    if schema.__name__ == 'DraftOutput':
        return _bounded_setting('JURIDIA_AI_DRAFT_OUTPUT_TOKENS', 2500, 512, 6000)
    return _bounded_setting('JURIDIA_AI_CHAT_OUTPUT_TOKENS', 1400, 256, 3500)


def _cloud_post(url, *, headers, json, timeout_seconds):
    """One request with cancellation at the absolute deadline; no hidden retry.

    Synchronous inference runs in FastAPI's worker thread. A short-lived async
    client keeps cancellation effective without sharing clients across loops.
    """
    async def send():
        with anyio.fail_after(timeout_seconds):
            async with httpx.AsyncClient(
                trust_env=False, follow_redirects=False,
                timeout=httpx.Timeout(timeout_seconds, connect=min(5, timeout_seconds)),
            ) as client:
                return await client.post(url, headers=headers, json=json)
    return anyio.run(send)


def _gemini_thinking_config(model: str) -> dict:
    """Use documented LOW only on explicit supported models, never infer aliases."""
    # https://ai.google.dev/gemini-api/docs/thinking (explicit model table)
    supported = {'gemini-3.8-flash', 'gemini-3.6-flash', 'gemini-3.5-flash', 'gemini-3.5-flash-lite',
                 'gemini-3.1-flash-lite', 'gemini-3-flash-preview',
                 'gemini-3-pro-preview', 'gemini-3.1-pro-preview',
                 'gemini-4-hydrogen', 'gemini-4-neon', 'gemini-4-carbon', 'gemini-4-argon'}
    setting = os.getenv('JURIDIA_GEMINI_THINKING_LEVEL', 'auto').strip().lower()
    if setting not in {'auto', 'default', 'low', 'medium', 'high'}:
        raise AIError('JURIDIA_GEMINI_THINKING_LEVEL debe ser auto, default, low, medium o high.')
    if setting == 'default' or (setting == 'auto' and model not in supported):
        return {}
    if model not in supported:
        raise AIError('El nivel de razonamiento requiere un modelo Gemini explícito compatible; usa auto con alias latest.')
    return {'thinkingConfig': {'thinkingLevel': 'LOW' if setting == 'auto' else setting.upper(), 'includeThoughts': False}}


def _configuration_id():
    provider = provider_name()
    key_variable = {'openai': 'OPENAI_API_KEY', 'gemini': 'GEMINI_API_KEY'}.get(provider)
    key = os.getenv(key_variable, '').strip() if key_variable else ''
    return (provider, model_name(), hashlib.sha256(key.encode()).hexdigest())


def _remember(success: bool, detail: str):
    with _state_lock:
        _last_result.clear()
        _last_result.update(configuration=_configuration_id(), verified=success, detail=detail, checked_at=time.monotonic())


def ai_status() -> dict:
    try:
        provider, model = provider_name(), model_name()
        timeout, vision_timeout = request_timeout(), request_timeout(True)
    except AIError as error:
        return {'available': False, 'configured': False, 'verified': False, 'provider': 'unknown', 'model': '', 'detail': str(error)}
    key_variable = 'OPENAI_API_KEY' if provider == 'openai' else 'GEMINI_API_KEY'
    configured = bool(os.getenv(key_variable, '').strip())
    label = 'OpenAI' if provider == 'openai' else 'Gemini'
    status = {'available': configured, 'configured': configured, 'verified': False, 'provider': provider, 'model': model,
              'request_timeout_seconds': timeout, 'vision_timeout_seconds': vision_timeout}
    status['detail'] = (f'{label} configurado. La clave, el modelo y la cuota se comprueban al generar; esta comprobación de estado no consume tokens.'
                        if configured else f'Falta {key_variable} en backend/.env. La clave se configura únicamente en el servidor.')
    with _state_lock:
        if configured and _last_result.get('configuration') == _configuration_id():
            status.update(verified=_last_result['verified'], detail=_last_result['detail'])
            # A failed request must not disable the send button globally. The
            # error remains visible; only the user chooses whether to retry.
            if not _last_result['verified']:
                status['detail'] += ' Puedes reintentar explícitamente; no se harán reintentos automáticos.'
    return status


def _strict_schema(schema: type[BaseModel]) -> dict:
    """Pydantic constraints remain enforced locally; recursively close JSON objects."""
    result = deepcopy(schema.model_json_schema())
    def visit(node):
        if isinstance(node, dict):
            node.pop('default', None)
            if node.get('type') == 'object':
                node['additionalProperties'] = False
                node['required'] = list(node.get('properties', {}))
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(result)
    return result


def _openai_error(response: httpx.Response) -> str:
    # Read machine fields only. Provider messages may echo submitted private data.
    try:
        error = response.json().get('error', {})
        code, kind = error.get('code', ''), error.get('type', '')
    except (ValueError, AttributeError):
        code, kind = '', ''
    if response.status_code == 401:
        return 'OpenAI rechazó la clave. Revisa si expiró o fue revocada y reemplaza OPENAI_API_KEY en el servidor.'
    if code in {'insufficient_quota', 'credit_balance_exhausted', 'billing_hard_limit_reached', 'billing_not_active'} or kind == 'insufficient_quota':
        return 'OpenAI no tiene saldo o cuota disponible para este proyecto. Revisa la facturación y los límites de la API.'
    if response.status_code == 429:
        return 'OpenAI alcanzó el límite temporal de solicitudes. Espera un momento y vuelve a intentarlo.'
    if response.status_code in {403, 404}:
        return 'La clave no tiene acceso al modelo o a Responses. Revisa sus permisos y JURIDIA_OPENAI_MODEL.'
    if response.status_code == 400:
        return 'OpenAI no pudo procesar la solicitud. Revisa que el modelo admita imágenes y respuestas estructuradas.'
    return 'OpenAI no pudo completar la solicitud. Inténtalo de nuevo más tarde.'


def _openai_generate(system, data, schema, images):
    key = os.getenv('OPENAI_API_KEY', '').strip()
    if not key:
        raise AIError('Falta OPENAI_API_KEY en el servidor. Guarda la clave en backend/.env y reinicia la API.')
    content = [{'type': 'input_text', 'text': json.dumps(data, ensure_ascii=False)}]
    content.extend({'type': 'input_image', 'image_url': image, 'detail': 'high'} for image in images)
    payload = {
        'model': model_name(), 'instructions': system,
        'input': [{'role': 'user', 'content': content}],
        'text': {'format': {'type': 'json_schema', 'name': schema.__name__, 'schema': _strict_schema(schema), 'strict': True}},
        'max_output_tokens': _output_limit(schema, images), 'store': False,
    }
    response = _cloud_post(OPENAI_RESPONSES_URL, headers={'Authorization': f'Bearer {key}'}, json=payload,
                           timeout_seconds=request_timeout(bool(images)))
    if response.is_error:
        raise AIError(_openai_error(response))
    result = response.json()
    if result.get('status') != 'completed':
        raise AIError('La respuesta de la IA quedó incompleta. Reduce el contenido o intenta una foto más clara.')
    pieces = []
    for output in result.get('output', []):
        if output.get('type') != 'message':
            continue
        for block in output.get('content', []):
            if block.get('type') == 'refusal':
                raise AIError('La IA no pudo atender esta solicitud. Reformúlala o solicita una revisión manual.')
            if block.get('type') == 'output_text':
                pieces.append(block['text'])
    if not pieces:
        raise AIError('La IA no devolvió contenido utilizable. Puedes reintentar.')
    return schema.model_validate_json(''.join(pieces))


def _gemini_error(response: httpx.Response) -> str:
    # Only machine-readable reasons are inspected. Never expose upstream messages.
    try:
        error = response.json().get('error', {})
        reasons = {detail.get('reason') for detail in error.get('details', []) if isinstance(detail, dict)}
    except (ValueError, AttributeError, TypeError):
        reasons = set()
    if response.status_code == 401 or reasons & {'API_KEY_INVALID', 'API_KEY_EXPIRED', 'API_KEY_SERVICE_BLOCKED', 'ACCESS_TOKEN_TYPE_UNSUPPORTED'}:
        return 'Gemini rechazó la clave. Revisa sus restricciones y vigencia y reemplaza GEMINI_API_KEY en el servidor.'
    if response.status_code == 403:
        return 'Gemini no autorizó la solicitud. Revisa la clave, los permisos del proyecto y el acceso a la API.'
    if response.status_code == 429:
        return 'Gemini no tiene cuota disponible o alcanzó el límite de solicitudes. Revisa los límites del proyecto y vuelve a intentar más tarde.'
    if response.status_code == 404:
        return 'El modelo de Gemini no está disponible. Revisa JURIDIA_GEMINI_MODEL y el acceso del proyecto.'
    if response.status_code == 400:
        return 'Gemini no pudo procesar la solicitud. Revisa que el modelo admita imágenes y respuestas estructuradas.'
    if response.status_code in {502, 503, 504}:
        return 'Gemini está temporalmente fuera de servicio. Vuelve a enviar la solicitud en unos momentos.'
    return 'Gemini no pudo completar la solicitud. Inténtalo de nuevo más tarde.'


def _gemini_generate(system, data, schema, images):
    key = os.getenv('GEMINI_API_KEY', '').strip()
    if not key:
        raise AIError('Falta GEMINI_API_KEY en el servidor. Guarda la clave en backend/.env y reinicia la API.')
    parts = [{'text': json.dumps(data, ensure_ascii=False)}]
    for image in images:
        header, encoded = image.split(',', 1)
        parts.append({'inlineData': {'mimeType': header[5:].split(';', 1)[0], 'data': encoded}})
    payload = {
        'systemInstruction': {'parts': [{'text': system}]},
        'contents': [{'role': 'user', 'parts': parts}],
        'generationConfig': {
            'responseMimeType': 'application/json', 'responseJsonSchema': schema.model_json_schema(),
            'maxOutputTokens': _output_limit(schema, images), 'candidateCount': 1,
            **_gemini_thinking_config(model_name()),
        },
    }
    response = _cloud_post(f'{GEMINI_MODELS_URL}/{model_name()}:generateContent',
                           headers={'x-goog-api-key': key}, json=payload,
                           timeout_seconds=request_timeout(bool(images)))
    if response.is_error:
        raise AIError(_gemini_error(response))
    result = response.json()
    feedback = result.get('promptFeedback', {})
    if feedback.get('blockReason') not in {None, '', 'BLOCK_REASON_UNSPECIFIED'}:
        raise AIError('Gemini no pudo atender esta solicitud. Reformúlala o solicita una revisión manual.')
    candidates = result.get('candidates', [])
    if not isinstance(candidates, list) or len(candidates) != 1:
        raise AIError('Gemini no devolvió contenido utilizable. Puedes reintentar.')
    candidate = candidates[0]
    reason = candidate.get('finishReason')
    if reason == 'MAX_TOKENS':
        raise AIError('La respuesta de Gemini quedó incompleta. Reduce el contenido o intenta una foto más clara.')
    if reason != 'STOP' or any(rating.get('blocked') for rating in candidate.get('safetyRatings', [])):
        raise AIError('Gemini no pudo atender esta solicitud. Reformúlala o solicita una revisión manual.')
    pieces = [part['text'] for part in candidate.get('content', {}).get('parts', [])
              if 'text' in part and not part.get('thought', False)]
    if not pieces:
        raise AIError('Gemini no devolvió contenido utilizable. Puedes reintentar.')
    return schema.model_validate_json(''.join(pieces))


def generate_json(system: str, data: dict, schema: type[BaseModel], images: list[str] | None = None) -> tuple[BaseModel, dict]:
    """Send only the selected bounded evidence; never fabricate success on failure."""
    images = images or []
    if len(images) > 2 or any(not re.fullmatch(r'data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]+', value) or len(value) > 8_500_000 for value in images):
        raise AIError('Solo se admiten imágenes adjuntas válidas; no se consultan direcciones externas.')
    try:
        for image in images:
            decoded = base64.b64decode(image.split(',', 1)[1], validate=True)
            if not decoded or len(decoded) > 6 * 1024 * 1024:
                raise ValueError('Invalid image size')
    except (ValueError, binascii.Error):
        raise AIError('La imagen adjunta no contiene datos válidos o supera el límite de 6 MB.') from None
    provider = provider_name()
    model_name()  # Validate configured path components before making any network call.
    if not _generation_slot.acquire(blocking=False):
        raise AIError('La IA está atendiendo otras consultas. Espera a que termine e inténtalo de nuevo.')
    started = time.monotonic()
    try:
        generate = {'openai': _openai_generate, 'gemini': _gemini_generate}[provider]
        parsed = generate(system, data, schema, images)
        _remember(True, 'La última solicitud de IA se completó correctamente.')
        return parsed, {
            'provider': provider, 'model': model_name(),
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'duration_ms': round((time.monotonic() - started) * 1000),
            'timeout_seconds': request_timeout(bool(images)),
            'output_token_limit': _output_limit(schema, images),
            'prompt_version': PROMPT_VERSION,
        }
    except AIError as error:
        _remember(False, str(error))
        raise
    except (httpx.TimeoutException, TimeoutError):
        limit = request_timeout(bool(images))
        label = {'gemini': 'Gemini', 'openai': 'OpenAI'}[provider]
        message = f'{label} no respondió dentro del límite de {limit} segundos. No se reintentó automáticamente; puedes volver a enviar tu solicitud.'
        _remember(False, message)
        raise AIError(message) from None
    except httpx.RequestError:
        message = 'No se pudo conectar con el proveedor de IA. Revisa la conexión e inténtalo de nuevo.'
        _remember(False, message)
        raise AIError(message) from None
    except (ValidationError, ValueError, KeyError, TypeError, AttributeError):
        message = 'La IA devolvió una respuesta que no pasó la validación. No se usará como resultado; puedes reintentar.'
        _remember(False, message)
        raise AIError(message) from None
    finally:
        _generation_slot.release()
