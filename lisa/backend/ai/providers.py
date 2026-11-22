"""Provider adapters: Gemini, OpenAI, Anthropic, Ollama and LM Studio."""

from __future__ import annotations

import base64
import json
import mimetypes
from pathlib import Path
from typing import Callable

import requests

from config import (
    AI_TIMEOUT_SEC,
    CLAUDE_API_KEY,
    CLAUDE_MODEL,
    GEMINI_MODEL,
    GOOGLE_API_KEY,
    LMSTUDIO_BASE_URL,
    LMSTUDIO_MODEL,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)
from backend.ai.types import (
    ChatMessage,
    ChatResult,
    ProviderError,
    Usage,
    estimate_tokens,
    usage_cost,
)

StreamCallback = Callable[[str], None]
_RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


def _data_uri(path_or_uri: str) -> str:
    if path_or_uri.startswith('data:'):
        return path_or_uri
    path = Path(path_or_uri).expanduser()
    mime = mimetypes.guess_type(path.name)[0] or 'image/png'
    encoded = base64.b64encode(path.read_bytes()).decode('ascii')
    return f'data:{mime};base64,{encoded}'


def _b64_image(path_or_uri: str) -> tuple[str, str]:
    if path_or_uri.startswith('data:'):
        header, encoded = path_or_uri.split(',', 1)
        mime = header.split(';')[0].split(':', 1)[1]
        return mime, encoded
    path = Path(path_or_uri).expanduser()
    mime = mimetypes.guess_type(path.name)[0] or 'image/png'
    return mime, base64.b64encode(path.read_bytes()).decode('ascii')


def _error(provider: str, message: str, *, retryable: bool = False) -> ProviderError:
    return ProviderError(provider, message, retryable=retryable)


def _http_failure(provider: str, response: requests.Response) -> ProviderError:
    message = ''
    try:
        data = response.json()
        message = (data.get('error') or {}).get('message') or data.get('message') or ''
    except (ValueError, AttributeError):
        message = response.text[:300]
    return _error(
        provider,
        f'HTTP {response.status_code}: {message or "request failed"}',
        retryable=response.status_code in _RETRY_STATUS,
    )


class Provider:
    name = 'base'
    supports_vision = True
    supports_stream = True

    def available(self) -> bool:
        raise NotImplementedError

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        system: str,
        model: str,
        temperature: float,
        max_tokens: int,
        stream: StreamCallback | None = None,
    ) -> ChatResult:
        raise NotImplementedError

    def embed(self, texts: list[str], model: str) -> tuple[list[list[float]], str]:
        raise NotImplementedError(f'{self.name} does not provide embeddings')

    def resolve_model(self, preferred: str) -> str:
        return preferred or getattr(self, 'default_model', '')


# ------------------------------------------------------------------
# Gemini
# ------------------------------------------------------------------

class GeminiProvider(Provider):
    name = 'gemini'
    supports_vision = True
    supports_stream = True

    def __init__(self) -> None:
        self.api_key = GOOGLE_API_KEY
        self.default_model = GEMINI_MODEL
        self.base = 'https://generativelanguage.googleapis.com/v1beta'

    def available(self) -> bool:
        return bool(self.api_key)

    def _model(self, model: str) -> str:
        value = (model or self.default_model or 'gemini-2.5-flash').strip()
        return value[7:] if value.startswith('models/') else value

    def _contents(self, messages: list[ChatMessage]) -> list[dict]:
        contents: list[dict] = []
        for message in messages:
            parts: list[dict] = []
            if message.content:
                parts.append({'text': message.content})
            for image in message.images:
                mime, data = _b64_image(image)
                parts.append({'inline_data': {'mime_type': mime, 'data': data}})
            if not parts:
                continue
            contents.append({'role': 'model' if message.role == 'assistant' else 'user', 'parts': parts})
        return contents

    def chat(self, messages, *, system, model, temperature, max_tokens, stream=None) -> ChatResult:
        resolved = self.resolve_model(model)
        payload = {
            'contents': self._contents(messages),
            'generationConfig': {'temperature': temperature, 'maxOutputTokens': max_tokens},
        }
        if system:
            payload['system_instruction'] = {'parts': [{'text': system}]}
        headers = {'x-goog-api-key': self.api_key or '', 'Content-Type': 'application/json'}
        try:
            if stream is not None:
                return self._stream(resolved, payload, headers, stream)
            response = requests.post(
                f'{self.base}/models/{resolved}:generateContent',
                headers=headers,
                json=payload,
                timeout=AI_TIMEOUT_SEC,
            )
            if not response.ok:
                raise _http_failure(self.name, response)
            data = response.json()
            candidates = data.get('candidates') or []
            if not candidates:
                block = (data.get('promptFeedback') or {}).get('blockReason')
                raise _error(self.name, f'Gemini returned no candidates{": " + block if block else ""}')
            parts = ((candidates[0].get('content') or {}).get('parts') or [])
            text = ''.join(part.get('text', '') for part in parts if isinstance(part, dict)).strip()
            usage_meta = data.get('usageMetadata') or {}
            prompt_tokens = int(usage_meta.get('promptTokenCount') or estimate_tokens(system + ' ' + ' '.join(m.content for m in messages)))
            completion_tokens = int(usage_meta.get('candidatesTokenCount') or estimate_tokens(text))
            usage = Usage(prompt_tokens, completion_tokens, usage_cost(resolved, prompt_tokens, completion_tokens), self.name, resolved)
            return ChatResult(text, self.name, resolved, usage)
        except requests.RequestException as exc:
            raise _error(self.name, f'network error: {exc}', retryable=True) from exc

    def _stream(self, model: str, payload: dict, headers: dict, callback: StreamCallback) -> ChatResult:
        chunks: list[str] = []
        usage_meta: dict = {}
        with requests.post(
            f'{self.base}/models/{model}:streamGenerateContent?alt=sse',
            headers=headers,
            json=payload,
            timeout=AI_TIMEOUT_SEC,
            stream=True,
        ) as response:
            if not response.ok:
                raise _http_failure(self.name, response)
            for raw in response.iter_lines(decode_unicode=True):
                if not raw:
                    continue
                line = raw[5:].strip() if raw.startswith('data:') else raw.strip()
                if not line or line == '[DONE]':
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                usage_meta = data.get('usageMetadata') or usage_meta
                for candidate in data.get('candidates') or []:
                    for part in (candidate.get('content') or {}).get('parts') or []:
                        piece = part.get('text', '')
                        if piece:
                            chunks.append(piece)
                            callback(piece)
        text = ''.join(chunks).strip()
        if not text:
            raise _error(self.name, 'Gemini streamed an empty response.')
        prompt_tokens = int(usage_meta.get('promptTokenCount') or 0)
        completion_tokens = int(usage_meta.get('candidatesTokenCount') or estimate_tokens(text))
        usage = Usage(prompt_tokens, completion_tokens, usage_cost(model, prompt_tokens, completion_tokens), self.name, model)
        return ChatResult(text, self.name, model, usage, streamed=True)

    def embed(self, texts: list[str], model: str) -> tuple[list[list[float]], str]:
        resolved = model or 'text-embedding-004'
        requests_body = [
            {
                'model': f'models/{resolved}',
                'content': {'parts': [{'text': text}]},
                'taskType': 'RETRIEVAL_DOCUMENT',
            }
            for text in texts
        ]
        response = requests.post(
            f'{self.base}/models/{resolved}:batchEmbedContents',
            headers={'x-goog-api-key': self.api_key or '', 'Content-Type': 'application/json'},
            json={'requests': requests_body},
            timeout=AI_TIMEOUT_SEC,
        )
        if not response.ok:
            raise _http_failure(self.name, response)
        values = [item.get('values') or [] for item in (response.json().get('embeddings') or [])]
        if len(values) != len(texts) or any(not vector for vector in values):
            raise _error(self.name, 'Gemini returned invalid embeddings.')
        return values, resolved


# ------------------------------------------------------------------
# OpenAI / Ollama / LM Studio (OpenAI-compatible APIs)
# ------------------------------------------------------------------

class OpenAICompatibleProvider(Provider):
    supports_vision = True
    supports_stream = True

    def __init__(
        self,
        name: str,
        *,
        api_key: str | None,
        base_url: str | None,
        default_model: str,
        local: bool = False,
    ) -> None:
        self.name = name
        self.api_key = api_key or ('local' if local else '')
        self.base_url = base_url
        self.default_model = default_model
        self.local = local
        self.supports_vision = not local

    def available(self) -> bool:
        if not self.local:
            return bool(self.api_key and self.api_key != 'local')
        try:
            response = requests.get(f'{self.base_url}/models', timeout=1.5)
            return response.ok
        except requests.RequestException:
            return False

    def _client(self):
        from openai import OpenAI

        return OpenAI(api_key=self.api_key, base_url=self.base_url) if self.base_url else OpenAI(api_key=self.api_key)

    def _messages(self, messages: list[ChatMessage], system: str) -> list[dict]:
        rendered: list[dict] = []
        if system:
            rendered.append({'role': 'system', 'content': system})
        for message in messages:
            if message.images:
                parts: list[dict] = []
                if message.content:
                    parts.append({'type': 'text', 'text': message.content})
                for image in message.images:
                    parts.append({'type': 'image_url', 'image_url': {'url': _data_uri(image)}})
                rendered.append({'role': message.role, 'content': parts})
            else:
                rendered.append({'role': message.role, 'content': message.content})
        return rendered

    def chat(self, messages, *, system, model, temperature, max_tokens, stream=None) -> ChatResult:
        resolved = self.resolve_model(model)
        client = self._client()
        payload_messages = self._messages(messages, system)
        try:
            if stream is not None:
                return self._stream(client, resolved, payload_messages, temperature, max_tokens, stream)
            response = client.chat.completions.create(
                model=resolved,
                messages=payload_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            text = (response.choices[0].message.content or '').strip()
            usage = getattr(response, 'usage', None)
            prompt_tokens = int(getattr(usage, 'prompt_tokens', 0) or estimate_tokens(system + ' '.join(m.content for m in messages)))
            completion_tokens = int(getattr(usage, 'completion_tokens', 0) or estimate_tokens(text))
            return ChatResult(
                text,
                self.name,
                resolved,
                Usage(prompt_tokens, completion_tokens, usage_cost(resolved, prompt_tokens, completion_tokens), self.name, resolved),
            )
        except Exception as exc:
            raise self._wrap(exc) from exc

    def _stream(self, client, model, messages, temperature, max_tokens, callback) -> ChatResult:
        kwargs = dict(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens, stream=True)
        if not self.local:
            kwargs['stream_options'] = {'include_usage': True}
        try:
            stream = client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise self._wrap(exc) from exc
        chunks: list[str] = []
        usage_obj = None
        try:
            for chunk in stream:
                if getattr(chunk, 'usage', None):
                    usage_obj = chunk.usage
                choices = getattr(chunk, 'choices', None) or []
                if not choices:
                    continue
                delta = getattr(choices[0], 'delta', None)
                piece = getattr(delta, 'content', None) if delta else None
                if piece:
                    chunks.append(piece)
                    callback(piece)
        except Exception as exc:
            raise self._wrap(exc) from exc
        text = ''.join(chunks).strip()
        if not text:
            raise _error(self.name, f'{self.name} streamed an empty response.')
        prompt_tokens = int(getattr(usage_obj, 'prompt_tokens', 0) or estimate_tokens(' '.join(m.get('content') if isinstance(m.get('content'), str) else '' for m in messages)))
        completion_tokens = int(getattr(usage_obj, 'completion_tokens', 0) or estimate_tokens(text))
        return ChatResult(
            text,
            self.name,
            model,
            Usage(prompt_tokens, completion_tokens, usage_cost(model, prompt_tokens, completion_tokens), self.name, model),
            streamed=True,
        )

    def _wrap(self, exc: Exception) -> ProviderError:
        status = getattr(exc, 'status_code', None)
        message = str(exc)[:300]
        retryable = status in _RETRY_STATUS if status else any(
            word in message.lower() for word in ('timeout', 'timed out', 'connection', 'rate limit', 'overloaded')
        )
        return _error(self.name, f'{type(exc).__name__}: {message}', retryable=retryable)

    def resolve_model(self, preferred: str) -> str:
        return preferred or self.default_model

    def embed(self, texts: list[str], model: str) -> tuple[list[list[float]], str]:
        resolved = model or 'text-embedding-3-small'
        client = self._client()
        response = client.embeddings.create(model=resolved, input=texts)
        vectors = [list(item.embedding) for item in response.data]
        if len(vectors) != len(texts):
            raise _error(self.name, 'Embedding count did not match input count.')
        return vectors, resolved


# ------------------------------------------------------------------
# Anthropic Claude
# ------------------------------------------------------------------

class AnthropicProvider(Provider):
    name = 'claude'
    supports_vision = True
    supports_stream = True

    def __init__(self) -> None:
        self.api_key = CLAUDE_API_KEY
        self.default_model = CLAUDE_MODEL

    def available(self) -> bool:
        return bool(self.api_key)

    def _blocks(self, message: ChatMessage) -> list[dict]:
        blocks: list[dict] = []
        for image in message.images:
            mime, data = _b64_image(image)
            blocks.append({'type': 'image', 'source': {'type': 'base64', 'media_type': mime, 'data': data}})
        if message.content:
            blocks.append({'type': 'text', 'text': message.content})
        return blocks

    def chat(self, messages, *, system, model, temperature, max_tokens, stream=None) -> ChatResult:
        resolved = model or self.default_model
        payload = {
            'model': resolved,
            'max_tokens': max_tokens,
            'temperature': temperature,
            'system': system,
            'messages': [
                {'role': message.role if message.role in ('user', 'assistant') else 'user', 'content': self._blocks(message)}
                for message in messages
            ],
        }
        headers = {
            'x-api-key': self.api_key or '',
            'anthropic-version': '2023-06-01',
            'Content-Type': 'application/json',
        }
        try:
            if stream is not None:
                return self._stream(resolved, payload, headers, stream)
            response = requests.post('https://api.anthropic.com/v1/messages', headers=headers, json=payload, timeout=AI_TIMEOUT_SEC)
            if not response.ok:
                raise _http_failure(self.name, response)
            data = response.json()
            text = ''.join(block.get('text', '') for block in data.get('content') or [] if block.get('type') == 'text').strip()
            usage_meta = data.get('usage') or {}
            prompt_tokens = int(usage_meta.get('input_tokens') or 0)
            completion_tokens = int(usage_meta.get('output_tokens') or estimate_tokens(text))
            return ChatResult(
                text,
                self.name,
                resolved,
                Usage(prompt_tokens, completion_tokens, usage_cost(resolved, prompt_tokens, completion_tokens), self.name, resolved),
            )
        except requests.RequestException as exc:
            raise _error(self.name, f'network error: {exc}', retryable=True) from exc

    def _stream(self, model: str, payload: dict, headers: dict, callback: StreamCallback) -> ChatResult:
        payload = {**payload, 'stream': True}
        chunks: list[str] = []
        input_tokens = 0
        output_tokens = 0
        with requests.post('https://api.anthropic.com/v1/messages', headers=headers, json=payload, timeout=AI_TIMEOUT_SEC, stream=True) as response:
            if not response.ok:
                raise _http_failure(self.name, response)
            for raw in response.iter_lines(decode_unicode=True):
                if not raw or not raw.startswith('data:'):
                    continue
                try:
                    data = json.loads(raw[5:].strip())
                except json.JSONDecodeError:
                    continue
                kind = data.get('type')
                if kind == 'message_start':
                    usage_meta = (data.get('message') or {}).get('usage') or {}
                    input_tokens = int(usage_meta.get('input_tokens') or 0)
                elif kind == 'content_block_delta':
                    piece = (data.get('delta') or {}).get('text', '')
                    if piece:
                        chunks.append(piece)
                        callback(piece)
                elif kind == 'message_delta':
                    output_tokens = int((data.get('usage') or {}).get('output_tokens') or output_tokens)
                elif kind == 'error':
                    raise _error(self.name, str((data.get('error') or {}).get('message') or 'stream error'))
        text = ''.join(chunks).strip()
        if not text:
            raise _error(self.name, 'Claude streamed an empty response.')
        return ChatResult(
            text,
            self.name,
            model,
            Usage(input_tokens, output_tokens or estimate_tokens(text), usage_cost(model, input_tokens, output_tokens), self.name, model),
            streamed=True,
        )


def build_providers() -> dict[str, Provider]:
    return {
        'gemini': GeminiProvider(),
        'openai': OpenAICompatibleProvider(
            'openai',
            api_key=OPENAI_API_KEY,
            base_url=None,
            default_model=OPENAI_MODEL,
        ),
        'claude': AnthropicProvider(),
        'ollama': OpenAICompatibleProvider(
            'ollama',
            api_key='ollama',
            base_url=OLLAMA_BASE_URL,
            default_model=OLLAMA_MODEL,
            local=True,
        ),
        'lmstudio': OpenAICompatibleProvider(
            'lmstudio',
            api_key='lm-studio',
            base_url=LMSTUDIO_BASE_URL,
            default_model=LMSTUDIO_MODEL,
            local=True,
        ),
    }
