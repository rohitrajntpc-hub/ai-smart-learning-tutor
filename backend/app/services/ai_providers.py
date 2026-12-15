import hashlib
from dataclasses import dataclass, field, replace
from functools import lru_cache
from math import isfinite
from time import sleep
from urllib.parse import urlsplit

import httpx

from app.core.config import settings
from app.core.errors import AppError
from app.services.local_ai import E5_MODEL, e5_vectors, embeddings_ready

OPENAI_URL = "https://api.openai.com/v1"


@dataclass(frozen=True)
class Provider:
    name: str
    model: str
    base_url: str
    api_key: str = field(repr=False)
    backup: "Provider | None" = field(default=None, repr=False)


@dataclass(frozen=True)
class EmbeddingSpec:
    provider: Provider
    dimensions: int

    @property
    def key(self) -> str:
        source = self.provider
        value = f"{source.name}\n{source.base_url}\n{source.model}\n{self.dimensions}"
        return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class Completion:
    content: str
    input_tokens: int | None
    output_tokens: int | None
    source: Provider | None = None


def compatible_url(value: str) -> str:
    url = urlsplit(value)
    _ = url.port
    if (not url.hostname or url.username or url.password or url.query or url.fragment
            or not (url.scheme == "https" or url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"})):
        raise ValueError("Use an HTTPS provider URL or a loopback HTTP server.")
    return value.rstrip("/")


def provider(name: str, model: str, base_url: str, api_key: str) -> Provider | None:
    if not model or name == "disabled":
        return None
    if name == "openai":
        return Provider(name, model, OPENAI_URL, api_key) if api_key else None
    if name in {"local", "local-onnx"}:
        return Provider(name, model, "", "")
    try:
        endpoint = compatible_url(base_url)
    except ValueError:
        return None
    if urlsplit(endpoint).hostname not in {"localhost", "127.0.0.1", "::1"} and not api_key:
        return None
    return Provider(name, model, endpoint, api_key)


def chat_provider() -> Provider | None:
    primary = provider(settings.llm_provider, settings.llm_model, settings.llm_base_url,
                       settings.llm_api_key.get_secret_value())
    backup = provider(settings.llm_backup_provider, settings.llm_backup_model, settings.llm_backup_base_url,
                      settings.llm_backup_api_key.get_secret_value())
    if primary is None:
        return backup
    return replace(primary, backup=backup) if backup and backup != primary else primary


def matching_chat_key(name: str, base_url: str) -> str:
    if name == "openai":
        endpoint = OPENAI_URL
    elif name == "openai-compatible":
        try:
            endpoint = compatible_url(base_url)
        except ValueError:
            return ""
    else:
        return ""
    primary = chat_provider()
    for candidate in (primary, primary.backup if primary else None):
        if candidate is not None and candidate.name == name and candidate.base_url == endpoint:
            return candidate.api_key
    return ""


def embedding_spec() -> EmbeddingSpec | None:
    if settings.embedding_provider == "local-onnx" and (
        settings.embedding_model != E5_MODEL or settings.embedding_dimensions != 384 or not embeddings_ready()
    ):
        return None
    api_key = settings.embedding_api_key.get_secret_value()
    if not api_key and settings.embedding_provider == settings.llm_provider == "openai":
        api_key = settings.llm_api_key.get_secret_value()
    source = provider(settings.embedding_provider, settings.embedding_model, settings.embedding_base_url, api_key)
    return EmbeddingSpec(source, settings.embedding_dimensions) if source else None


def provider_rate_error(response: httpx.Response) -> AppError:
    try:
        body = response.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        code = error.get("code")
        if code == "credit_balance_exhausted":
            return AppError(429, "provider_quota", "OpenAI API credits are exhausted. Add credits in your API billing dashboard.")
        if code in ("api_key_spend_limit_exceeded", "organization_spend_limit_exceeded", "billing_hard_limit_reached"):
            return AppError(429, "provider_quota", "The AI provider's spending limit was reached. Check your API billing limits.")
        if code == "insufficient_quota" or error.get("type") == "insufficient_quota":
            return AppError(429, "provider_quota", "The AI provider's API quota is exhausted. Check your API billing and limits.")
    return AppError(429, "provider_rate_limited", "The AI provider is receiving too many requests. Wait a moment and try again.")


def post_json(source: Provider, path: str, data: dict, *, attempts: int = 2) -> dict:
    headers = {"Authorization": f"Bearer {source.api_key}"} if source.api_key else {}
    for attempt in range(attempts):
        try:
            response = httpx.post(source.base_url + path, headers=headers, json=data,
                                  timeout=httpx.Timeout(settings.ai_timeout_seconds, connect=5))
        except httpx.TransportError as error:
            if attempt + 1 < attempts:
                sleep(0.35)
                continue
            raise AppError(502, "provider_unreachable", "The AI provider could not be reached. Try again shortly.") from error
        if response.status_code == 429:
            raise provider_rate_error(response)
        if response.status_code >= 500:
            if attempt + 1 < attempts:
                sleep(0.45)
                continue
            raise AppError(502, "provider_busy", "The AI provider is busy. Try again shortly.")
        if not response.is_success:
            if response.status_code in {401, 403}:
                raise AppError(503, "provider_credentials", "The configured AI provider rejected its credentials.")
            raise AppError(502, "provider_request_failed", "The AI provider rejected the request. Check the model and provider configuration.")
        try:
            value = response.json()
            if not isinstance(value, dict):
                raise ValueError("Expected a JSON object")
            return value
        except ValueError as error:
            raise AppError(502, "provider_invalid_response", "The AI provider returned an unreadable response.") from error
    raise RuntimeError("Provider request loop ended unexpectedly")


def token_count(value: object) -> int | None:
    return value if type(value) is int and 0 <= value <= 2_147_483_647 else None


BACKUP_ERRORS = frozenset({"provider_rate_limited", "provider_quota", "provider_unreachable", "provider_busy"})


def generate(source: Provider, messages: list[dict], token_limit: int) -> Completion:
    if source.backup is None:
        return _generate(source, messages, token_limit)
    try:
        return _generate(source, messages, token_limit, attempts=1)
    except AppError as error:
        if error.code not in BACKUP_ERRORS:
            raise
    return _generate(source.backup, messages, token_limit, attempts=1)


def _generate(source: Provider, messages: list[dict], token_limit: int, *, attempts: int = 2) -> Completion:
    limit_field = "max_completion_tokens" if source.name == "openai" else "max_tokens"
    data = {"model": source.model, "messages": messages, limit_field: token_limit}
    if settings.llm_json_mode:
        data["response_format"] = {"type": "json_object"}
    if source.name == "openai":
        data["store"] = False
    result = post_json(source, "/chat/completions", data, attempts=attempts)
    try:
        choice = result["choices"][0]
        content = choice["message"]["content"]
        if not isinstance(content, str) or not content.strip() or choice.get("finish_reason") == "length":
            raise ValueError("Answer is empty or exceeded the output limit")
        usage = result.get("usage") or {}
        return Completion(content, token_count(usage.get("prompt_tokens")), token_count(usage.get("completion_tokens")), source)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as error:
        raise AppError(502, "provider_invalid_response", "The AI provider did not return a complete answer.") from error


@lru_cache(maxsize=1)
def local_model(name: str):
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise AppError(503, "local_embeddings_unavailable",
                       "Install the optional local embedding dependencies to use this model.") from error
    return SentenceTransformer(name, device="cpu", trust_remote_code=False)


def embed(spec: EmbeddingSpec, texts: list[str], *, query: bool = False) -> list[list[float]]:
    if not texts:
        return []
    source = spec.provider
    if source.name == "local-onnx":
        vectors = e5_vectors(texts, query=query)
    elif source.name == "local":
        try:
            vectors = local_model(source.model).encode(texts, normalize_embeddings=True).tolist()
        except (ValueError, RuntimeError, OSError) as error:
            raise AppError(502, "local_embedding_failed", "The local embedding model could not process this text.") from error
    else:
        payload = {"model": source.model, "input": texts, "encoding_format": "float"}
        if source.name == "openai" and source.model.startswith("text-embedding-3"):
            payload["dimensions"] = spec.dimensions
        result = post_json(source, "/embeddings", payload)
        try:
            entries = sorted(result["data"], key=lambda item: item["index"])
            if [entry["index"] for entry in entries] != list(range(len(texts))):
                raise ValueError("Missing or duplicated embedding indices")
            vectors = [item["embedding"] for item in entries]
        except (KeyError, TypeError, ValueError) as error:
            raise AppError(502, "provider_invalid_vectors", "The embedding provider did not return valid vectors.") from error
    try:
        if len(vectors) != len(texts):
            raise ValueError("Expected an embedding for each text")
        for vector in vectors:
            if (len(vector) != spec.dimensions or not all(isinstance(value, (int, float)) and isfinite(value)
                and abs(value) < 1e12 for value in vector) or not any(vector)):
                raise ValueError("Incorrect dimensions or invalid vector values")
    except (ValueError, TypeError) as error:
        raise AppError(502, "provider_invalid_vectors", "The embedding provider returned invalid vectors or a different dimension.") from error
    return vectors
