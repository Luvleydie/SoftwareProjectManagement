"""Server-side Gemini/OpenAI/Ollama inference. Never fabricate fallback responses."""
import json
import os
import re
import time
from datetime import datetime, timezone
from threading import BoundedSemaphore
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ValidationError

PROMPT_VERSION = 'juridia-legal-v2'
_generation_slot = BoundedSemaphore(1)


class AIError(Exception):
    """Safe error that may be shown to the user without upstream internals."""


def provider_name() -> str:
    return os.getenv('JURIDIA_AI_PROVIDER', 'gemini').strip().lower()


def model_name() -> str:
    if provider_name() == 'gemini':
        return os.getenv('JURIDIA_GEMINI_MODEL', 'gemini-3.5-flash-lite').strip()
    if provider_name() == 'openai':
        return os.getenv('JURIDIA_OPENAI_MODEL', 'gpt-5.4-mini').strip()
    if provider_name() == 'ollama':
        return os.getenv('JURIDIA_AI_MODEL', 'qwen3.5:4b-q4_K_M').strip()
    return ''


def gemini_key() -> str:
    key = os.getenv('GEMINI_API_KEY', '').strip()
    if not key:
        raise AIError('Falta conectar Gemini. Configura GEMINI_API_KEY en backend/.env o ejecuta scripts/configurar-gemini.ps1.')
    return key


def openai_key() -> str:
    key = os.getenv('OPENAI_API_KEY', '').strip()
    if not key:
        raise AIError('Falta conectar OpenAI. Configura OPENAI_API_KEY en backend/.env o ejecuta scripts/configurar-gpt.ps1.')
    return key


def base_url() -> str:
    value = os.getenv('JURIDIA_OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
    parsed = urlsplit(value)
    if parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'} or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path:
        raise AIError('La IA de esta instalación debe usar Ollama en una dirección local.')
    return value


def ai_status() -> dict:
    if provider_name() == 'gemini':
        configured = bool(os.getenv('GEMINI_API_KEY', '').strip())
        return {'available': configured, 'configured': configured, 'verified': False,
                'provider': 'gemini', 'model': model_name(),
                'detail': 'Clave configurada. El acceso y la cuota se verifican al enviar una consulta.' if configured else 'Conecta Gemini con scripts/configurar-gemini.ps1 para habilitar la IA.'}
    if provider_name() == 'openai':
        configured = bool(os.getenv('OPENAI_API_KEY', '').strip())
        # Configuration is not a live billing/access check; generation verifies those.
        return {'available': configured, 'configured': configured, 'verified': False,
                'provider': 'openai', 'model': model_name(),
                'detail': 'Clave configurada. El acceso y saldo se verifican al enviar una consulta.' if configured else 'Conecta tu cuenta de OpenAI con scripts/configurar-gpt.ps1 para habilitar GPT.'}
    if provider_name() != 'ollama':
        return {'available': False, 'provider': provider_name(), 'model': model_name(), 'detail': 'Proveedor de IA no válido. Usa gemini, openai u ollama.'}
    status = {'available': False, 'provider': 'ollama', 'model': model_name()}
    try:
        response = httpx.get(f'{base_url()}/api/tags', timeout=3, trust_env=False)
        response.raise_for_status()
        installed = response.json().get('models', [])
        status['available'] = any(m.get('name') == model_name() or m.get('model') == model_name() for m in installed)
        status['detail'] = 'Modelo local disponible.' if status['available'] else 'El modelo aún no está descargado. Ejecuta scripts/setup-ai.ps1.'
    except (httpx.HTTPError, ValueError, AIError):
        status['detail'] = 'Ollama no está disponible. Inicia juridIA con iniciar.ps1.'
    return status


def _gemini_generate(system: str, data: dict, schema: type[BaseModel], model: str) -> BaseModel:
    """Call Google's REST API; the key stays in a header on the backend."""
    if not re.fullmatch(r'gemini-[A-Za-z0-9._-]+', model):
        raise AIError('El modelo Gemini no es válido. Revisa JURIDIA_GEMINI_MODEL en backend/.env.')
    response = httpx.post(
        f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
        headers={'x-goog-api-key': gemini_key()},
        json={
            'systemInstruction': {'parts': [{'text': system}]},
            'contents': [{'role': 'user', 'parts': [{'text': json.dumps(data, ensure_ascii=False)}]}],
            'generationConfig': {
                'maxOutputTokens': 8192,
                'responseFormat': {'text': {
                    'mimeType': 'APPLICATION_JSON', 'schema': schema.model_json_schema(),
                }},
            },
        },
        timeout=httpx.Timeout(180, connect=10), trust_env=False,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError('Invalid Gemini response envelope')
    feedback = result.get('promptFeedback') or {}
    if not isinstance(feedback, dict):
        raise ValueError('Invalid Gemini prompt feedback')
    if feedback.get('blockReason'):
        raise AIError('Gemini no pudo atender esa solicitud. Reformula tu pregunta jurídica.')
    candidates = result.get('candidates')
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise ValueError('Missing Gemini candidate')
    candidate = candidates[0]
    if candidate.get('finishReason') == 'MAX_TOKENS':
        raise AIError('Gemini no completó la respuesta. Acorta la consulta e inténtalo de nuevo.')
    if candidate.get('finishReason') != 'STOP':
        raise AIError('Gemini no pudo completar esa solicitud. Reformula tu pregunta jurídica.')
    content = candidate.get('content')
    if not isinstance(content, dict) or not isinstance(content.get('parts'), list):
        raise ValueError('Missing Gemini content')
    parts = content['parts']
    if any(not isinstance(part, dict) for part in parts):
        raise ValueError('Invalid Gemini content part')
    output = ''.join(part.get('text', '') for part in parts if not part.get('thought'))
    return schema.model_validate_json(output)


def _openai_generate(system: str, data: dict, schema: type[BaseModel], model: str) -> BaseModel:
    # Keep provider schema broadly compatible; enforce all length limits locally.
    def compatible(value):
        if isinstance(value, dict):
            return {k: compatible(v) for k, v in value.items() if k not in {'minLength', 'maxLength', 'minItems', 'maxItems'}}
        if isinstance(value, list):
            return [compatible(v) for v in value]
        return value
    response = httpx.post('https://api.openai.com/v1/responses',
        headers={'Authorization': f'Bearer {openai_key()}'},
        json={'model': model, 'instructions': system,
              'input': json.dumps(data, ensure_ascii=False), 'store': False,
              'max_output_tokens': 4000,
              'text': {'format': {'type': 'json_schema', 'name': schema.__name__,
                                  'strict': True, 'schema': compatible(schema.model_json_schema())}}},
        timeout=httpx.Timeout(180, connect=10), trust_env=False)
    response.raise_for_status()
    result = response.json()
    if result.get('status') != 'completed':
        raise AIError('GPT no completó la respuesta. Acorta la consulta e inténtalo de nuevo.')
    contents = [part for item in result.get('output', []) if item.get('type') == 'message' for part in item.get('content', [])]
    if any(part.get('type') == 'refusal' for part in contents):
        raise AIError('GPT no pudo atender esa solicitud. Reformula tu pregunta jurídica.')
    output = ''.join(part.get('text', '') for part in contents if part.get('type') == 'output_text')
    return schema.model_validate_json(output)


def generate_json(system: str, data: dict, schema: type[BaseModel]) -> tuple[BaseModel, dict]:
    """Only selected, bounded evidence and conversation history leave the server."""
    if not _generation_slot.acquire(blocking=False):
        raise AIError('La IA está atendiendo otra consulta. Espera a que termine e inténtalo de nuevo.')
    started = time.monotonic()
    try:
        model = model_name()
        provider = provider_name()
        if provider in {'gemini', 'openai'}:
            generate = _gemini_generate if provider == 'gemini' else _openai_generate
            parsed = generate(system, data, schema, model)
            return parsed, {'provider': provider, 'model': model,
                'generated_at': datetime.now(timezone.utc).isoformat(),
                'duration_ms': round((time.monotonic() - started) * 1000), 'prompt_version': PROMPT_VERSION}
        if provider != 'ollama':
            raise AIError('Proveedor de IA no válido. Usa gemini, openai u ollama.')
        payload = {
            'model': model,
            'messages': [
                {'role': 'system', 'content': system},
                {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)},
            ],
            'format': schema.model_json_schema(),
            'stream': False,
            'think': False,
            'keep_alive': '10m',
            'options': {'temperature': 0.2, 'num_ctx': 8192, 'num_predict': 1400},
        }
        response = httpx.post(f'{base_url()}/api/chat', json=payload, timeout=httpx.Timeout(240, connect=5), trust_env=False)
        response.raise_for_status()
        result = response.json()
        if not result.get('done') or result.get('done_reason') == 'length':
            raise AIError('La respuesta de la IA quedó incompleta. Acorta la consulta e inténtalo de nuevo.')
        parsed = schema.model_validate_json(result['message']['content'])
        metadata = {
            'provider': 'ollama', 'model': model,
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'duration_ms': round((time.monotonic() - started) * 1000),
            'prompt_version': PROMPT_VERSION,
        }
        return parsed, metadata
    except httpx.TimeoutException:
        raise AIError('La IA tardó demasiado en responder. Inténtalo con una consulta más breve.') from None
    except httpx.HTTPStatusError as error:
        if provider_name() == 'gemini':
            messages = {400: 'Gemini rechazó la solicitud. Revisa la clave API y el modelo configurado.',
                        401: 'Gemini rechazó la clave API. Revisa GEMINI_API_KEY.',
                        403: 'Tu clave o proyecto de Google no tiene permiso para usar Gemini. Revisa sus restricciones.',
                        404: 'El modelo Gemini configurado no está disponible. Revisa JURIDIA_GEMINI_MODEL.',
                        429: 'Gemini alcanzó el límite de uso o de cuota. Revisa tu proyecto en Google AI Studio.'}
            raise AIError(messages.get(error.response.status_code, 'Gemini no pudo generar la respuesta. Inténtalo más tarde.')) from None
        if provider_name() == 'openai':
            messages = {401: 'OpenAI rechazó la clave API. Revisa la conexión de tu cuenta.',
                        403: 'Tu proyecto de OpenAI no tiene permiso para usar este modelo.',
                        404: 'El modelo GPT configurado no está disponible para tu proyecto.',
                        429: 'OpenAI alcanzó el límite de uso o de saldo. Revisa los créditos de API de tu cuenta.'}
            raise AIError(messages.get(error.response.status_code, 'OpenAI no pudo generar la respuesta. Revisa el modelo configurado o inténtalo más tarde.')) from None
        if error.response.status_code == 404:
            raise AIError('El modelo no está instalado en Ollama. Ejecuta scripts/setup-ai.ps1.') from None
        raise AIError('Ollama no pudo generar una respuesta. Revisa que el modelo local esté disponible.') from None
    except httpx.RequestError:
        if provider_name() == 'gemini':
            raise AIError('No se pudo conectar con Gemini. Comprueba la conexión a Internet.') from None
        if provider_name() == 'openai':
            raise AIError('No se pudo conectar con OpenAI. Comprueba la conexión a Internet.') from None
        raise AIError('No se pudo conectar con Ollama. Inicia el motor local de IA e inténtalo de nuevo.') from None
    except (ValidationError, ValueError, KeyError, TypeError):
        raise AIError('La IA devolvió una respuesta que no pasó la validación. No se ha guardado; puedes reintentar.') from None
    finally:
        _generation_slot.release()
