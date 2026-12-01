import json
import time

import httpx
import anyio
import pytest
from pydantic import BaseModel

from app import ai


class Answer(BaseModel):
    answer: str


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_PROVIDER', 'gemini')
    monkeypatch.setenv('GEMINI_API_KEY', 'test-gemini-private-key')
    monkeypatch.setenv('JURIDIA_GEMINI_MODEL', 'gemini-flash-latest')
    ai._last_result.clear()
    yield
    ai._last_result.clear()


def reply(**updates):
    candidate = {'finishReason': 'STOP', 'content': {'parts': [{'text': json.dumps({'answer': 'Respuesta válida'})}]}}
    return {'candidates': [candidate], **updates}


def test_native_json_vision_and_key_only_in_header(monkeypatch):
    def post(url, **kw):
        assert url == 'https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent'
        assert kw['headers'] == {'x-goog-api-key': 'test-gemini-private-key'}
        assert kw['timeout_seconds'] == 60
        payload = kw['json']
        assert payload['generationConfig']['responseMimeType'] == 'application/json'
        assert payload['generationConfig']['responseJsonSchema']['properties']['answer']['type'] == 'string'
        assert payload['systemInstruction']['parts'][0]['text'] == 'Instrucciones'
        assert payload['contents'][0]['parts'][1]['inlineData'] == {'mimeType': 'image/png', 'data': 'aGVsbG8='}
        assert 'test-gemini-private-key' not in json.dumps(payload)
        return httpx.Response(200, json=reply())
    monkeypatch.setattr(ai, '_cloud_post', post)
    assert not ai.ai_status()['verified']
    result, metadata = ai.generate_json('Instrucciones', {'task': 'leer'}, Answer, ['data:image/png;base64,aGVsbG8='])
    assert result.answer == 'Respuesta válida'
    assert metadata['provider'] == 'gemini'
    assert ai.ai_status()['verified']
    monkeypatch.setenv('GEMINI_API_KEY', 'changed-key')
    assert not ai.ai_status()['verified']


@pytest.mark.parametrize('status,reason,expected', [(401, '', 'rechazó'), (400, 'API_KEY_INVALID', 'rechazó'),
    (403, '', 'no autorizó'), (404, '', 'modelo'), (429, '', 'cuota'), (503, '', 'no pudo completar')])
def test_errors_are_actionable_without_private_provider_body(monkeypatch, status, reason, expected):
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: httpx.Response(status, json={
        'error': {'message': 'private data test-gemini-private-key', 'details': [{'reason': reason}]}}))
    with pytest.raises(ai.AIError, match=expected) as error:
        ai.generate_json('s', {}, Answer)
    assert 'private' not in str(error.value)
    assert ai.ai_status()['available']  # failure does not impose a global cooldown


@pytest.mark.parametrize('body', [
    {'promptFeedback': {'blockReason': 'SAFETY'}},
    {'candidates': [{'finishReason': 'MAX_TOKENS'}]},
    {'candidates': [{'finishReason': 'SAFETY'}]},
    {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': '{}'}]}}]},
    {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': '{"answer":"secret reasoning"}', 'thought': True}]}}]},
    {'candidates': []},
])
def test_blocked_truncated_missing_or_invalid_output_is_never_success(monkeypatch, body):
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: httpx.Response(200, json=body))
    with pytest.raises(ai.AIError):
        ai.generate_json('s', {}, Answer)
    assert not ai.ai_status()['verified']


def test_bad_model_image_or_missing_key_does_not_make_network_request(monkeypatch):
    def no_network(*a, **k):
        pytest.fail('Unexpected outbound request')
    monkeypatch.setattr(ai, '_cloud_post', no_network)
    monkeypatch.setenv('JURIDIA_GEMINI_MODEL', '../private?key=bad')
    with pytest.raises(ai.AIError, match='identificador'):
        ai.generate_json('s', {}, Answer)
    monkeypatch.setenv('JURIDIA_GEMINI_MODEL', 'gemini-flash-latest')
    with pytest.raises(ai.AIError):
        ai.generate_json('s', {}, Answer, ['https://private.example/doc.png'])
    monkeypatch.setenv('GEMINI_API_KEY', '')
    with pytest.raises(ai.AIError, match='Falta GEMINI_API_KEY'):
        ai.generate_json('s', {}, Answer)


def test_default_provider_is_cloud_and_reasoning_is_model_compatible(monkeypatch):
    monkeypatch.delenv('JURIDIA_AI_PROVIDER')
    assert ai.provider_name() == 'gemini'
    assert ai._gemini_thinking_config('gemini-flash-latest') == {}
    assert ai._gemini_thinking_config('gemini-3.8-flash') == {
        'thinkingConfig': {'thinkingLevel': 'LOW', 'includeThoughts': False}}
    assert ai._gemini_thinking_config('gemini-3.5-flash') == {
        'thinkingConfig': {'thinkingLevel': 'LOW', 'includeThoughts': False}}
    assert ai._gemini_thinking_config('gemini-2.5-flash') == {}
    monkeypatch.setenv('JURIDIA_GEMINI_THINKING_LEVEL', 'low')
    with pytest.raises(ai.AIError, match='explícito compatible'):
        ai._gemini_thinking_config('gemini-flash-latest')


def test_cloud_timeout_is_a_total_deadline_cancels_stream_and_does_not_retry(monkeypatch):
    original_client = httpx.AsyncClient
    requests, clients, closed = [], [], []

    class SlowStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            # Every chunk arrives quickly enough to satisfy a per-read timeout.
            for _ in range(100):
                await anyio.sleep(0.01)
                yield b'x'

        async def aclose(self):
            closed.append(True)

    async def handle(request):
        requests.append(request)
        return httpx.Response(200, stream=SlowStream())

    def client(**kwargs):
        assert kwargs['trust_env'] is False
        assert kwargs['follow_redirects'] is False
        result = original_client(transport=httpx.MockTransport(handle), **kwargs)
        clients.append(result)
        return result

    monkeypatch.setattr(ai.httpx, 'AsyncClient', client)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        ai._cloud_post('https://example.invalid/generate', headers={}, json={}, timeout_seconds=0.06)
    assert time.monotonic() - started < 1
    assert len(requests) == 1
    assert closed and clients[0].is_closed


def test_timeout_reports_provider_budget_without_fallback_and_releases_slot(monkeypatch):
    calls = []
    def timeout(*args, **kwargs):
        calls.append(kwargs)
        raise TimeoutError('private upstream content')
    monkeypatch.setattr(ai, '_cloud_post', timeout)
    with pytest.raises(ai.AIError, match='Gemini.*30 segundos') as error:
        ai.generate_json('s', {}, Answer)
    assert len(calls) == 1
    assert calls[0]['json']['generationConfig']['maxOutputTokens'] == 1400
    assert 'private' not in str(error.value)
    assert not ai.ai_status()['verified']
    assert ai.ai_status()['request_timeout_seconds'] == 30
    assert ai.ai_status()['vision_timeout_seconds'] == 60
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: httpx.Response(200, json=reply()))
    _, metadata = ai.generate_json('s', {}, Answer)
    assert metadata['timeout_seconds'] == 30
    assert metadata['output_token_limit'] == 1400
    assert ai.ai_status()['verified']


def test_invalid_latency_settings_fail_before_request(monkeypatch):
    monkeypatch.setenv('JURIDIA_AI_TIMEOUT_SECONDS', '999')
    monkeypatch.setattr(ai, '_cloud_post', lambda *a, **k: pytest.fail('invalid config sent a request'))
    with pytest.raises(ai.AIError, match='entre 5 y 45'):
        ai.generate_json('s', {}, Answer)
