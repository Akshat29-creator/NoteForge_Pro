"""Async Ollama client with streaming, error diagnostics, OOM backoff, and resume support."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, AsyncIterator

import httpx

logger = logging.getLogger("noteforge.ollama")


class OllamaError(Exception):
    """Structured error surfaced cleanly to the UI."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        command: str | None = None,
        status_code: int = 503,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.command = command
        self.status_code = status_code

    def to_payload(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
            "command": self.command,
        }


def is_oom_error(text: str) -> bool:
    low = text.lower()
    markers = (
        "out of memory",
        "cuda error",
        "cuda oom",
        "allocate",
        "insufficient memory",
        "vram",
        "ggml_backend_cuda_buffer_type_alloc_buffer",
        "model requires more system memory",
    )
    return any(m in low for m in markers)


def next_smaller_ctx(current_ctx: int) -> int | None:
    """Step down context length deterministically for OOM auto-retry."""
    ladder = [16384, 12288, 8192, 6144, 4096, 3072, 2048]
    for step in ladder:
        if step < current_ctx:
            return step
    return None


@dataclass
class StreamChunk:
    kind: str  # "token" | "thinking" | "meta" | "notice" | "done" | "error"
    text: str = ""
    data: dict[str, Any] | None = None


class OllamaClient:
    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")

    def set_base_url(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    async def check_health_and_models(self) -> dict[str, Any]:
        """List installed Ollama models from /api/tags with fast timeout."""
        url = f"{self.base_url}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(6.0, connect=3.0)) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                payload = resp.json()
        except httpx.ConnectError as exc:
            raise OllamaError(
                "ollama_offline",
                f"Cannot reach Ollama at {self.base_url}.",
                hint="Start Ollama (run `ollama serve` or launch the Ollama desktop app) and retry.",
                command="ollama serve",
            ) from exc
        except httpx.TimeoutException as exc:
            raise OllamaError(
                "ollama_timeout",
                f"Ollama at {self.base_url} timed out while listing models.",
                hint="Ollama may be loading a model into VRAM or bound to a different host. Try 127.0.0.1:11434.",
                command="ollama list",
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaError(
                "ollama_http_error",
                f"Ollama returned an error: {exc}",
            ) from exc

        raw_models = payload.get("models") or []
        models = [
            {
                "name": m.get("name", ""),
                "size_gb": round((m.get("size") or 0) / (1024**3), 2),
                "modified_at": m.get("modified_at"),
                "family": (m.get("details") or {}).get("family"),
                "parameter_size": (m.get("details") or {}).get("parameter_size"),
                "quantization_level": (m.get("details") or {}).get("quantization_level"),
            }
            for m in raw_models
            if m.get("name")
        ]
        return {"online": True, "base_url": self.base_url, "models": models}

    async def ensure_model_exists(self, model: str) -> list[dict[str, Any]]:
        health = await self.check_health_and_models()
        names = {m["name"] for m in health["models"]}
        if model not in names and f"{model}:latest" not in names:
            raise OllamaError(
                "model_missing",
                f"Model '{model}' is not installed in Ollama.",
                hint=f"Pull it locally using Ollama, then retry.",
                command=f"ollama pull {model}",
                status_code=404,
            )
        return health["models"]

    async def list_loaded_models(self) -> list[dict[str, Any]]:
        """Query Ollama /api/ps to see which models are currently occupying VRAM."""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(4.0, connect=2.0)) as client:
                resp = await client.get(f"{self.base_url}/api/ps")
                resp.raise_for_status()
                return resp.json().get("models") or []
        except Exception:
            return []

    async def unload_model(self, model: str | None = None) -> list[str]:
        """Immediately offload model(s) from GPU VRAM using keep_alive=0."""
        targets: list[str] = []
        if model:
            targets = [model]
        else:
            loaded = await self.list_loaded_models()
            targets = [str(m["name"]) for m in loaded if m.get("name")]
        unloaded: list[str] = []
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=3.0)) as client:
            for name in targets:
                try:
                    await client.post(
                        f"{self.base_url}/api/generate",
                        json={"model": name, "prompt": "", "keep_alive": 0, "stream": False},
                    )
                    unloaded.append(name)
                    logger.info("Offloaded model '%s' from GPU VRAM.", name)
                except Exception as exc:
                    logger.warning("Failed to unload model '%s': %s", name, exc)
        return unloaded

    async def chat_once(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        options: dict[str, Any] | None = None,
        think: bool = False,
        keep_alive: str = "2m",
        timeout_s: float = 120.0,
    ) -> str:
        """Non-streaming chat helper for vision OCR, image captioning, and short tasks."""
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": think,
            "keep_alive": keep_alive,
            "options": options or {"temperature": 0.4, "num_ctx": 4096},
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout_s, connect=10.0)
            ) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                return str((data.get("message") or {}).get("content") or "").strip()
        except httpx.HTTPError as exc:
            raise OllamaError(
                "ollama_chat_error",
                f"Ollama vision/task request failed: {exc}",
            ) from exc

    async def stream_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        options: dict[str, Any],
        think: bool = False,
        keep_alive: str = "10m",
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream chat tokens from Ollama /api/chat with automatic OOM num_ctx backoff."""
        current_options = dict(options)
        current_ctx = int(current_options.get("num_ctx", 8192))

        while True:
            yield StreamChunk(
                kind="meta",
                data={"model": model, "num_ctx": current_ctx, "think": think},
            )
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "stream": True,
                "think": think,
                "keep_alive": keep_alive,
                "options": current_options,
            }
            emitted_any_token = False
            start_time = time.perf_counter()
            first_token_time: float | None = None
            token_chunks = 0

            try:
                timeout = httpx.Timeout(connect=10.0, read=180.0, write=30.0, pool=10.0)
                async with httpx.AsyncClient(timeout=timeout) as client:
                    async with client.stream(
                        "POST", f"{self.base_url}/api/chat", json=payload
                    ) as resp:
                        if resp.status_code >= 400:
                            body = (await resp.aread()).decode("utf-8", errors="replace")
                            if resp.status_code == 404 or "not found" in body.lower():
                                yield StreamChunk(
                                    kind="error",
                                    data=OllamaError(
                                        "model_missing",
                                        f"Model '{model}' not found.",
                                        hint="Pull this model locally and try again.",
                                        command=f"ollama pull {model}",
                                    ).to_payload(),
                                )
                                return
                            if is_oom_error(body):
                                smaller = next_smaller_ctx(current_ctx)
                                if smaller is not None:
                                    logger.warning(
                                        "OOM at num_ctx=%s, retrying at %s", current_ctx, smaller
                                    )
                                    yield StreamChunk(
                                        kind="notice",
                                        text=f"VRAM limit reached at num_ctx={current_ctx}. Auto-retrying with num_ctx={smaller}...",
                                        data={"num_ctx": smaller, "reason": "oom_retry"},
                                    )
                                    current_ctx = smaller
                                    current_options["num_ctx"] = smaller
                                    continue
                            yield StreamChunk(
                                kind="error",
                                data=OllamaError(
                                    "ollama_http_error",
                                    f"Ollama error ({resp.status_code}): {body[:400]}",
                                ).to_payload(),
                            )
                            return

                        async for line in resp.aiter_lines():
                            if cancel_event and cancel_event.is_set():
                                yield StreamChunk(
                                    kind="done",
                                    data={"cancelled": True, "tokens": token_chunks},
                                )
                                return
                            if not line.strip():
                                continue
                            try:
                                item = json.loads(line)
                            except json.JSONDecodeError:
                                continue

                            if item.get("error"):
                                err_text = str(item["error"])
                                if is_oom_error(err_text) and not emitted_any_token:
                                    smaller = next_smaller_ctx(current_ctx)
                                    if smaller is not None:
                                        yield StreamChunk(
                                            kind="notice",
                                            text=f"VRAM limit reached at num_ctx={current_ctx}. Auto-retrying with num_ctx={smaller}...",
                                            data={"num_ctx": smaller, "reason": "oom_retry"},
                                        )
                                        current_ctx = smaller
                                        current_options["num_ctx"] = smaller
                                        break
                                yield StreamChunk(
                                    kind="error",
                                    data=OllamaError(
                                        "ollama_stream_error",
                                        err_text,
                                        hint="Try reducing num_ctx or switching to qwen3.5:4b."
                                        if is_oom_error(err_text)
                                        else None,
                                    ).to_payload(),
                                )
                                return

                            msg = item.get("message") or {}
                            thinking_delta = msg.get("thinking") or ""
                            content_delta = msg.get("content") or ""

                            if thinking_delta:
                                yield StreamChunk(kind="thinking", text=thinking_delta)

                            if content_delta:
                                emitted_any_token = True
                                if first_token_time is None:
                                    first_token_time = time.perf_counter()
                                token_chunks += 1
                                gen_elapsed = max(0.05, time.perf_counter() - first_token_time)
                                live_tps = round(token_chunks / gen_elapsed, 1)
                                yield StreamChunk(
                                    kind="token",
                                    text=content_delta,
                                    data={"tokens_per_sec": live_tps},
                                )

                            if item.get("done"):
                                eval_count = int(item.get("eval_count") or token_chunks)
                                eval_duration_ns = int(item.get("eval_duration") or 0)
                                elapsed = max(0.05, time.perf_counter() - start_time)
                                final_tps = (
                                    round(eval_count / (eval_duration_ns / 1e9), 1)
                                    if eval_duration_ns > 0
                                    else round(eval_count / elapsed, 1)
                                )
                                yield StreamChunk(
                                    kind="done",
                                    data={
                                        "cancelled": False,
                                        "eval_count": eval_count,
                                        "prompt_eval_count": int(item.get("prompt_eval_count") or 0),
                                        "tokens_per_sec": final_tps,
                                        "elapsed_s": round(elapsed, 2),
                                        "num_ctx": current_ctx,
                                        "model": model,
                                    },
                                )
                                return
                        else:
                            # Stream ended without done:true -> dropped stream!
                            if not (cancel_event and cancel_event.is_set()):
                                yield StreamChunk(
                                    kind="error",
                                    data=OllamaError(
                                        "stream_dropped",
                                        "Stream ended unexpectedly before completion.",
                                        hint="Click Resume to continue from the last generated text.",
                                    ).to_payload(),
                                )
                            return
                        # If we broke out for OOM retry, loop continues automatically.
            except httpx.ConnectError:
                yield StreamChunk(
                    kind="error",
                    data=OllamaError(
                        "ollama_offline",
                        f"Lost connection to Ollama at {self.base_url}.",
                        hint="Ensure Ollama is running, then click Retry/Resume.",
                        command="ollama serve",
                    ).to_payload(),
                )
                return
            except (httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.ReadError) as exc:
                yield StreamChunk(
                    kind="error",
                    data=OllamaError(
                        "stream_dropped",
                        f"Stream interrupted: {exc}",
                        hint="Click Resume to continue generation from where it stopped.",
                    ).to_payload(),
                )
                return
