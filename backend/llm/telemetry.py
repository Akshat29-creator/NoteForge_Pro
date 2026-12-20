"""Local hardware telemetry: NVIDIA VRAM, system RAM, CPU, and live tokens/sec."""

from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass

import psutil

from backend.store.models import TelemetrySnapshot


@dataclass
class _GpuCache:
    ts: float = 0.0
    name: str | None = None
    used_mb: float | None = None
    total_mb: float | None = None
    temp_c: float | None = None


class TelemetryMonitor:
    """Samples hardware stats with caching so polling never adds overhead."""

    def __init__(self) -> None:
        self._gpu_cache = _GpuCache()
        self._has_nvidia_smi = shutil.which("nvidia-smi") is not None
        self.tokens_per_sec: float = 0.0
        self.active_model: str | None = None
        self.active_num_ctx: int | None = None
        # Prime psutil cpu_percent so subsequent non-blocking calls are meaningful.
        psutil.cpu_percent(interval=None)

    def update_stream_stats(
        self,
        tokens_per_sec: float,
        model: str | None = None,
        num_ctx: int | None = None,
    ) -> None:
        self.tokens_per_sec = round(max(0.0, tokens_per_sec), 1)
        if model:
            self.active_model = model
        if num_ctx:
            self.active_num_ctx = num_ctx

    def _poll_gpu(self) -> _GpuCache:
        now = time.monotonic()
        if now - self._gpu_cache.ts < 1.2:
            return self._gpu_cache
        if not self._has_nvidia_smi:
            self._gpu_cache = _GpuCache(ts=now)
            return self._gpu_cache
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.used,memory.total,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                timeout=1.5,
                text=True,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).strip()
            if out:
                first_line = out.splitlines()[0]
                parts = [p.strip() for p in first_line.split(",")]
                if len(parts) >= 3:
                    self._gpu_cache = _GpuCache(
                        ts=now,
                        name=parts[0],
                        used_mb=float(parts[1]),
                        total_mb=float(parts[2]),
                        temp_c=float(parts[3]) if len(parts) >= 4 and parts[3].replace(".", "").isdigit() else None,
                    )
                    return self._gpu_cache
        except Exception:
            pass
        self._gpu_cache = _GpuCache(ts=now, name=self._gpu_cache.name)
        return self._gpu_cache

    def snapshot(self) -> TelemetrySnapshot:
        gpu = self._poll_gpu()
        vm = psutil.virtual_memory()
        vram_pct = None
        if gpu.used_mb is not None and gpu.total_mb and gpu.total_mb > 0:
            vram_pct = round((gpu.used_mb / gpu.total_mb) * 100.0, 1)
        return TelemetrySnapshot(
            vram_used_mb=round(gpu.used_mb, 0) if gpu.used_mb is not None else None,
            vram_total_mb=round(gpu.total_mb, 0) if gpu.total_mb is not None else None,
            vram_pct=vram_pct,
            gpu_name=gpu.name,
            gpu_temp_c=gpu.temp_c,
            ram_used_gb=round((vm.total - vm.available) / (1024**3), 1),
            ram_total_gb=round(vm.total / (1024**3), 1),
            ram_pct=round(vm.percent, 1),
            cpu_pct=round(psutil.cpu_percent(interval=None), 1),
            tokens_per_sec=self.tokens_per_sec,
            active_model=self.active_model,
            active_num_ctx=self.active_num_ctx,
        )
