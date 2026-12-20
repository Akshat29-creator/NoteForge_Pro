"""Single-slot fair GPU inference scheduler shared across users with LLM <-> ComfyUI VRAM hand-off.

Priorities:
  0: Q&A (interactive)
  1: Single-element edits
  2: Full note generation / vision OCR
  3: Image generation (ComfyUI)

Guarantees:
- Serializes Ollama & ComfyUI so 8 GB VRAM safety margin is respected.
- Supports pause/resume, job cancel, maintenance mode blocking new non-admin jobs,
  and live queue snapshots showing metadata ONLY (no prompts or user content).
"""

from __future__ import annotations

import asyncio
import itertools
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

PRIORITY_QA = 0
PRIORITY_EDIT = 1
PRIORITY_GENERATE = 2
PRIORITY_IMAGE = 3

# Backwards-compatible aliases
PRIORITY_INTERACTIVE = PRIORITY_QA
PRIORITY_GENERATION = PRIORITY_GENERATE


@dataclass(order=True)
class _QueueEntry:
    priority: int
    seq: int
    job_id: str = field(compare=False)
    user_id: str = field(compare=False)
    user_display_name: str = field(compare=False)
    job_type: str = field(compare=False)
    event: asyncio.Event = field(default_factory=asyncio.Event, compare=False)
    enqueued_at: float = field(default_factory=time.monotonic, compare=False)
    cancelled: bool = field(default=False, compare=False)
    vram_before_mb: float | None = field(default=None, compare=False)
    vram_after_mb: float | None = field(default=None, compare=False)
    handoff_state: str = field(default="none", compare=False)


class QueueFullError(Exception):
    """Raised when a user already has too many pending inference requests."""


class QueuePausedError(Exception):
    """Raised when the queue is paused (lockdown / maintenance) for new jobs."""


class GpuScheduler:
    """Async single-slot GPU scheduler with 4-tier priority, pause/cancel, and VRAM hand-off."""

    def __init__(
        self,
        *,
        per_user_limit: int = 3,
        vram_safety_mb: int = 768,
        concurrency: int = 1,
        oom_backoff_steps: list[int] | None = None,
        timeout_s: int = 180,
    ) -> None:
        self.per_user_limit = max(1, per_user_limit)
        self.vram_safety_mb = max(256, vram_safety_mb)
        self.concurrency = max(1, concurrency)
        self.oom_backoff_steps = oom_backoff_steps or [8192, 6144, 4096]
        self.timeout_s = max(30, timeout_s)
        self.paused = False
        self.pause_reason = ""
        self._lock = asyncio.Lock()
        self._seq = itertools.count(1)
        self._active: _QueueEntry | None = None
        self._active_started_at: float = 0.0
        self._waiting: list[_QueueEntry] = []
        self._recent_history: deque[dict[str, Any]] = deque(maxlen=60)
        self._last_handoff: str = "idle"
        self._avg_seconds: dict[str, float] = {
            "qa": 7.0,
            "edit": 6.0,
            "generate": 35.0,
            "vision": 12.0,
            "illustrate": 25.0,
        }
        # Optional hardware hand-off callbacks registered by AppState
        self.get_vram_fn: Callable[[], tuple[float | None, float | None]] | None = None
        self.unload_llm_fn: Callable[[], Awaitable[bool]] | None = None
        self.unload_comfy_fn: Callable[[], Awaitable[bool]] | None = None
        self.restore_llm_fn: Callable[[], Awaitable[bool]] | None = None

    def configure(self, *, per_user_limit: int | None = None, vram_safety_mb: int | None = None, concurrency: int | None = None, oom_backoff_steps: list[int] | None = None, timeout_s: int | None = None) -> None:
        if per_user_limit is not None:
            self.per_user_limit = max(1, int(per_user_limit))
        if vram_safety_mb is not None:
            self.vram_safety_mb = max(256, int(vram_safety_mb))
        if concurrency is not None:
            self.concurrency = max(1, min(4, int(concurrency)))
        if oom_backoff_steps is not None:
            self.oom_backoff_steps = [int(x) for x in oom_backoff_steps if int(x) >= 1024] or [8192, 6144, 4096]
        if timeout_s is not None:
            self.timeout_s = max(15, int(timeout_s))

    async def pause(self, reason: str = "Paused by admin") -> None:
        async with self._lock:
            self.paused = True
            self.pause_reason = reason

    async def resume(self) -> None:
        async with self._lock:
            self.paused = False
            self.pause_reason = ""
            if self._active is None:
                self._promote_next_locked()

    async def cancel_job(self, job_id: str) -> bool:
        async with self._lock:
            for entry in self._waiting:
                if entry.job_id == job_id and not entry.cancelled:
                    entry.cancelled = True
                    entry.event.set()
                    return True
            if self._active and self._active.job_id == job_id:
                self._active.cancelled = True
                return True
        return False

    async def cancel_all_waiting(self) -> int:
        async with self._lock:
            count = 0
            for entry in self._waiting:
                if not entry.cancelled:
                    entry.cancelled = True
                    entry.event.set()
                    count += 1
            self._waiting.clear()
            return count

    def _estimate_for(self, job_type: str) -> float:
        return float(self._avg_seconds.get(job_type, 20.0))

    def _update_avg(self, job_type: str, elapsed_s: float) -> None:
        if elapsed_s <= 0.1 or elapsed_s > 600.0:
            return
        prev = self._estimate_for(job_type)
        self._avg_seconds[job_type] = round(0.7 * prev + 0.3 * elapsed_s, 2)

    def _promote_next_locked(self) -> None:
        if self.paused:
            self._active = None
            self._active_started_at = 0.0
            return
        self._waiting = [w for w in self._waiting if not w.cancelled]
        self._waiting.sort()
        if self._waiting:
            nxt = self._waiting.pop(0)
            self._active = nxt
            self._active_started_at = time.monotonic()
            nxt.event.set()
        else:
            self._active = None
            self._active_started_at = 0.0

    def vram_allows_job(self, required_mb: float) -> bool:
        """Check current free VRAM minus safety margin."""
        if not self.get_vram_fn:
            return True
        used, total = self.get_vram_fn()
        if used is None or total is None:
            return True
        free_mb = total - used
        return (free_mb - self.vram_safety_mb) >= required_mb

    async def status_snapshot(self, for_user_id: str | None = None) -> dict[str, Any]:
        async with self._lock:
            waiting = [w for w in self._waiting if not w.cancelled]
            waiting.sort()
            active_info = None
            if self._active is not None:
                rem = max(
                    2,
                    int(round(self._estimate_for(self._active.job_type) - (time.monotonic() - self._active_started_at))),
                )
                active_info = {
                    "job_id": self._active.job_id,
                    "job_type": self._active.job_type,
                    "is_mine": bool(for_user_id and self._active.user_id == for_user_id),
                    "est_remaining_s": rem,
                    "handoff_state": self._active.handoff_state,
                    "vram_before_mb": self._active.vram_before_mb,
                }
            my_pos = None
            my_wait_s = 0
            if for_user_id:
                rem_val = active_info["est_remaining_s"] if active_info else 0
                accum: float = float(rem_val) if isinstance(rem_val, (int, float)) else 0.0
                for idx, entry in enumerate(waiting, start=1):
                    if entry.user_id == for_user_id and my_pos is None:
                        my_pos = idx
                        my_wait_s = int(round(accum))
                        break
                    accum += self._estimate_for(entry.job_type)
            return {
                "busy": self._active is not None,
                "paused": self.paused,
                "pause_reason": self.pause_reason,
                "active": active_info,
                "queue_depth": len(waiting),
                "per_user_limit": self.per_user_limit,
                "vram_safety_mb": self.vram_safety_mb,
                "concurrency": self.concurrency,
                "oom_backoff_steps": self.oom_backoff_steps,
                "timeout_s": self.timeout_s,
                "last_handoff": self._last_handoff,
                "my_position": my_pos,
                "my_est_wait_s": my_wait_s,
            }

    async def admin_queue_snapshot(self) -> dict[str, Any]:
        """Metadata-only queue view for Admin Console (never prompts or content)."""
        async with self._lock:
            now = time.monotonic()
            waiting = [w for w in self._waiting if not w.cancelled]
            waiting.sort()
            items: list[dict[str, Any]] = []
            if self._active is not None:
                a = self._active
                items.append({
                    "job_id": a.job_id,
                    "user_display_name": a.user_display_name,
                    "job_type": a.job_type,
                    "priority": a.priority,
                    "state": "running",
                    "wait_s": round(now - a.enqueued_at, 1),
                    "handoff_state": a.handoff_state,
                    "vram_before_mb": a.vram_before_mb,
                    "vram_after_mb": a.vram_after_mb,
                })
            for w in waiting:
                items.append({
                    "job_id": w.job_id,
                    "user_display_name": w.user_display_name,
                    "job_type": w.job_type,
                    "priority": w.priority,
                    "state": "queued",
                    "wait_s": round(now - w.enqueued_at, 1),
                    "handoff_state": w.handoff_state,
                    "vram_before_mb": w.vram_before_mb,
                    "vram_after_mb": w.vram_after_mb,
                })
            return {
                "paused": self.paused,
                "pause_reason": self.pause_reason,
                "last_handoff": self._last_handoff,
                "vram_safety_mb": self.vram_safety_mb,
                "concurrency": self.concurrency,
                "per_user_limit": self.per_user_limit,
                "oom_backoff_steps": self.oom_backoff_steps,
                "timeout_s": self.timeout_s,
                "items": items,
                "recent": list(self._recent_history)[::-1][:25],
            }

    @asynccontextmanager
    async def slot(
        self,
        *,
        user_id: str,
        user_display_name: str = "User",
        job_type: str = "generate",
        priority: int | None = None,
        job_id: str | None = None,
        on_queue_update: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        on_record_gpu_seconds: Callable[[str, float], None] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        if priority is None:
            priority = {
                "qa": PRIORITY_QA,
                "edit": PRIORITY_EDIT,
                "illustrate": PRIORITY_IMAGE,
            }.get(job_type, PRIORITY_GENERATE)
        jid = job_id or f"gpu_{next(self._seq):05d}"

        entry = _QueueEntry(
            priority=priority,
            seq=next(self._seq),
            job_id=jid,
            user_id=user_id,
            user_display_name=user_display_name or "User",
            job_type=job_type,
        )
        position_info: dict[str, Any] = {"position": 0, "ahead": 0, "est_wait_s": 0, "message": "", "job_id": jid}

        async with self._lock:
            if self.paused and job_type not in {"admin_test"}:
                raise QueuePausedError(self.pause_reason or "GPU queue is paused right now.")
            my_pending = sum(1 for w in self._waiting if not w.cancelled and w.user_id == user_id)
            if self._active is not None and self._active.user_id == user_id:
                my_pending += 1
            if my_pending >= self.per_user_limit:
                raise QueueFullError(
                    f"You already have {my_pending} queued or active GPU jobs (limit {self.per_user_limit}). Please wait for one to finish."
                )

            if self._active is None and not self._waiting:
                self._active = entry
                self._active_started_at = time.monotonic()
                entry.event.set()
            else:
                self._waiting.append(entry)
                self._waiting.sort()
                ahead = self._waiting.index(entry) + (1 if self._active is not None else 0)
                est_s = 0.0
                if self._active is not None:
                    est_s += max(2.0, self._estimate_for(self._active.job_type) - (time.monotonic() - self._active_started_at))
                for prev in self._waiting:
                    if prev is entry:
                        break
                    if not prev.cancelled:
                        est_s += self._estimate_for(prev.job_type)
                pos = ahead + 1
                ord_str = _ordinal(pos)
                position_info = {
                    "position": pos,
                    "ahead": ahead,
                    "est_wait_s": max(1, int(round(est_s))),
                    "job_id": jid,
                    "message": f"You're {ord_str} in line, about {max(1, int(round(est_s)))} s",
                }

        if not entry.event.is_set():
            if on_queue_update:
                await on_queue_update(position_info)
            try:
                await entry.event.wait()
            except asyncio.CancelledError:
                async with self._lock:
                    entry.cancelled = True
                    if entry in self._waiting:
                        self._waiting.remove(entry)
                raise

        if entry.cancelled:
            async with self._lock:
                if self._active is entry:
                    self._promote_next_locked()
            raise asyncio.CancelledError(f"Job {jid} was cancelled by admin.")

        t_start = time.monotonic()
        used_before, total_mb = self.get_vram_fn() if self.get_vram_fn else (None, None)
        entry.vram_before_mb = round(used_before, 0) if used_before is not None else None
        did_unload_llm = False

        # Serialize Ollama & ComfyUI so 8 GB VRAM safety margin is never breached
        try:
            if job_type == "illustrate" and self.unload_llm_fn:
                free_mb = (total_mb - used_before) if (total_mb is not None and used_before is not None) else None
                if free_mb is None or free_mb < (4200 + self.vram_safety_mb):
                    entry.handoff_state = "unloading_llm_for_image"
                    self._last_handoff = "Unloading LLM before ComfyUI image job"
                    await self.unload_llm_fn()
                    did_unload_llm = True
                    entry.handoff_state = "comfyui_running"
            elif job_type in {"generate", "vision", "qa", "edit"} and self.unload_comfy_fn:
                if not self.vram_allows_job(3200):
                    entry.handoff_state = "unloading_comfy_for_llm"
                    self._last_handoff = "Unloading ComfyUI before LLM job"
                    await self.unload_comfy_fn()
                    entry.handoff_state = "llm_running"

            yield position_info
        finally:
            if job_type == "illustrate" and self.unload_comfy_fn:
                entry.handoff_state = "unloading_comfy_after_image"
                try:
                    await self.unload_comfy_fn()
                except Exception:
                    pass
                if did_unload_llm and self.restore_llm_fn:
                    self._last_handoff = "Restoring LLM after ComfyUI image job"
                    try:
                        await self.restore_llm_fn()
                    except Exception:
                        pass
                else:
                    self._last_handoff = "ComfyUI unloaded (VRAM freed)"
            used_after, _ = self.get_vram_fn() if self.get_vram_fn else (None, None)
            entry.vram_after_mb = round(used_after, 0) if used_after is not None else None
            elapsed = max(0.0, time.monotonic() - t_start)
            self._update_avg(job_type, elapsed)
            self._recent_history.append({
                "job_id": jid,
                "user_display_name": entry.user_display_name,
                "job_type": job_type,
                "elapsed_s": round(elapsed, 2),
                "vram_before_mb": entry.vram_before_mb,
                "vram_after_mb": entry.vram_after_mb,
                "handoff_state": entry.handoff_state,
                "cancelled": entry.cancelled,
            })
            if on_record_gpu_seconds and elapsed > 0:
                try:
                    on_record_gpu_seconds(user_id, elapsed)
                except Exception:
                    pass
            async with self._lock:
                self._promote_next_locked()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"
