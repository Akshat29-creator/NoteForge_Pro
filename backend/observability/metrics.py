"""Pure Prometheus metrics registry, JSON log formatter, and /metrics endpoint (zero SQLite)."""

from __future__ import annotations

import contextvars
import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any

from fastapi.responses import PlainTextResponse

current_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class JsonLogFormatter(logging.Formatter):
    """Structured single-line JSON formatter with request_id correlation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", None) or current_request_id.get(),
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class MetricsRegistry:
    """Thread-safe dependency-free Prometheus text-format metrics registry."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.http_requests: dict[tuple[str, str], int] = {}
        self.llm_calls_total = 0
        self.llm_retries_total = 0
        self.cache_hits_total = 0
        self.prompt_tokens_total = 0
        self.response_tokens_total = 0
        self.stage_latency_sum_ms: dict[str, float] = {}
        self.stage_latency_count: dict[str, int] = {}
        self.stage_errors_total: dict[str, int] = {}

    def record_http(self, method: str, status_code: int) -> None:
        cls = f"{status_code // 100}xx"
        with self._lock:
            k = (method.upper(), cls)
            self.http_requests[k] = self.http_requests.get(k, 0) + 1

    def record_span(
        self,
        *,
        stage: str,
        kind: str,
        latency_ms: float,
        prompt_tokens: int = 0,
        response_tokens: int = 0,
        retries: int = 0,
        cache_hit: bool = False,
        status: str = "ok",
    ) -> None:
        with self._lock:
            if kind == "llm":
                self.llm_calls_total += 1
            self.llm_retries_total += retries
            if cache_hit:
                self.cache_hits_total += 1
            self.prompt_tokens_total += prompt_tokens
            self.response_tokens_total += response_tokens
            self.stage_latency_sum_ms[stage] = self.stage_latency_sum_ms.get(stage, 0.0) + latency_ms
            self.stage_latency_count[stage] = self.stage_latency_count.get(stage, 0) + 1
            if status != "ok":
                self.stage_errors_total[stage] = self.stage_errors_total.get(stage, 0) + 1

    def to_prometheus_text(self) -> str:
        with self._lock:
            lines = [
                "# HELP noteforge_llm_calls_total Total LLM inference calls recorded.",
                "# TYPE noteforge_llm_calls_total counter",
                f"noteforge_llm_calls_total {self.llm_calls_total}",
                "# HELP noteforge_llm_retries_total Total retries across LLM/pipeline stages.",
                "# TYPE noteforge_llm_retries_total counter",
                f"noteforge_llm_retries_total {self.llm_retries_total}",
                "# HELP noteforge_cache_hits_total Total extraction/embedding/stage cache hits.",
                "# TYPE noteforge_cache_hits_total counter",
                f"noteforge_cache_hits_total {self.cache_hits_total}",
                "# HELP noteforge_tokens_total Total prompt and response tokens processed.",
                "# TYPE noteforge_tokens_total counter",
                f'noteforge_tokens_total{{kind="prompt"}} {self.prompt_tokens_total}',
                f'noteforge_tokens_total{{kind="response"}} {self.response_tokens_total}',
                "# HELP noteforge_http_requests_total Total HTTP requests by method and status class.",
                "# TYPE noteforge_http_requests_total counter",
            ]
            for (method, cls), val in sorted(self.http_requests.items()):
                lines.append(f'noteforge_http_requests_total{{method="{method}",status="{cls}"}} {val}')
            lines.append("# HELP noteforge_stage_latency_ms_sum Cumulative stage latency in milliseconds.")
            lines.append("# TYPE noteforge_stage_latency_ms_sum counter")
            for st, fval in sorted(self.stage_latency_sum_ms.items()):
                lines.append(f'noteforge_stage_latency_ms_sum{{stage="{st}"}} {fval:.2f}')
            lines.append("# HELP noteforge_stage_latency_ms_count Stage invocation counts.")
            lines.append("# TYPE noteforge_stage_latency_ms_count counter")
            for st, val in sorted(self.stage_latency_count.items()):
                lines.append(f'noteforge_stage_latency_ms_count{{stage="{st}"}} {val}')
            lines.append("# HELP noteforge_stage_errors_total Stage errors by stage.")
            lines.append("# TYPE noteforge_stage_errors_total counter")
            for st, val in sorted(self.stage_errors_total.items()):
                lines.append(f'noteforge_stage_errors_total{{stage="{st}"}} {val}')
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()


async def prometheus_metrics() -> PlainTextResponse:
    """Prometheus text exposition endpoint (0.0.4)."""
    return PlainTextResponse(
        metrics_registry.to_prometheus_text(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
