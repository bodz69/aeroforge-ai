"""Ollama's synchronous, non-streaming chat provider."""

import json
import os
from contextlib import suppress
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from aeroforge.domain.model import (
    JsonObject,
    ModelProfile,
    ModelRequest,
    ModelResponse,
    ModelTimeout,
    ModelUsage,
    ProviderError,
    RevisionMismatch,
)


class OllamaProvider:
    def __init__(self, base_url: str | None = None, *, keep_alive: str = "5m") -> None:
        self.base_url = (
            base_url if base_url is not None
            else os.environ.get("AEROFORGE_OLLAMA_URL", "http://127.0.0.1:11434")
        ).rstrip("/")
        self.keep_alive = keep_alive

    def call(
        self, request: ModelRequest, profile: ModelProfile, *,
        schema: JsonObject | None, timeout_s: float,
    ) -> ModelResponse:
        start = monotonic()
        deadline = start + timeout_s
        revision = self._revision(profile.model_id, deadline)
        if revision.removeprefix("sha256:") != profile.revision.removeprefix("sha256:"):
            raise RevisionMismatch(profile.revision, revision)

        payload: JsonObject = {
            "model": profile.model_id,
            "messages": [dict(message) for message in request.messages],
            "stream": False,
            "think": profile.thinking,
            "options": {
                "num_predict": request.budget.max_output_tokens,
                "num_ctx": profile.context_cap,
                **(profile.sampling or {}),
            },
            "keep_alive": self.keep_alive,
        }
        if schema is not None:
            payload["format"] = schema
        if request.tools:
            tools: list[JsonObject] = [
                {
                    "type": "function",
                    "function": {"name": tool, "parameters": {"type": "object", "properties": {}}},
                }
                if isinstance(tool, str) else dict(tool)
                for tool in request.tools
            ]
            payload["tools"] = tools

        data = self._request("/api/chat", deadline, payload)
        message = data.get("message")
        if not isinstance(message, dict):
            raise ProviderError("Ollama chat response has no message")
        content = message.get("content")
        tool_calls = message.get("tool_calls", [])
        if not isinstance(content, str) or not isinstance(tool_calls, list) or any(
            not isinstance(tool_call, dict) for tool_call in tool_calls
        ):
            raise ProviderError("Ollama chat response has an invalid message")

        return ModelResponse(
            content=content, parsed=None, tool_calls=tool_calls,
            usage=ModelUsage(
                input_tokens=_token_count(data, "prompt_eval_count"),
                output_tokens=_token_count(data, "eval_count"),
            ),
            latency_ms=(monotonic() - start) * 1000, model_revision=revision,
        )

    def _revision(self, model_id: str, deadline: float) -> str:
        models = self._request("/api/tags", deadline).get("models")
        if isinstance(models, list):
            for model in models:
                if isinstance(model, dict) and model_id in (model.get("name"), model.get("model")):
                    digest = model.get("digest")
                    if isinstance(digest, str) and digest:
                        return digest
                    raise ProviderError(f"Ollama did not report a digest for {model_id}")
        raise ProviderError(f"Ollama did not list model {model_id}")

    def _request(self, path: str, deadline: float, payload: JsonObject | None = None) -> JsonObject:
        try:
            data = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
            request = Request(
                f"{self.base_url}{path}", data=data,
                headers={"Content-Type": "application/json"} if data is not None else {},
            )
            timeout = deadline - monotonic()
            if timeout <= 0:
                raise ModelTimeout(f"Ollama deadline expired before {path}")
            with urlopen(request, timeout=timeout) as response:
                value = json.load(response)
        except TimeoutError as exc:
            raise ModelTimeout(f"Ollama timed out during {path}") from exc
        except HTTPError as exc:
            detail = ""
            with exc, suppress(OSError, HTTPException):
                detail = exc.read(300).decode(errors="replace").strip()
            raise ProviderError(f"Ollama {path} returned HTTP {exc.code} {detail}".rstrip()) from exc
        except URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ModelTimeout(f"Ollama timed out during {path}") from exc
            raise ProviderError(f"Ollama connection failed during {path}") from exc
        except (OSError, HTTPException, ValueError, RecursionError) as exc:
            raise ProviderError(f"Ollama returned an unreadable response for {path}") from exc
        if monotonic() >= deadline:
            raise ModelTimeout(f"Ollama deadline expired during {path}")
        if not isinstance(value, dict) or "error" in value:
            raise ProviderError(f"Ollama returned an invalid response for {path}")
        return value


def _token_count(data: JsonObject, field: str) -> int | None:
    count = data.get(field)
    if count is None:
        return None
    if type(count) is not int or count < 0:
        raise ProviderError(f"Ollama returned invalid {field}")
    return count
