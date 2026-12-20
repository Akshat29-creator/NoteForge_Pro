"""Sampling option builder enforcing Qwen 3.5 anti-loop guardrails."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.config import MIN_WRITING_TEMPERATURE, SPEED_PRESETS, AppSettings, SpeedPreset


@dataclass
class ResolvedSampling:
    options: dict[str, Any]
    think: bool
    warnings: list[str]


def build_ollama_options(
    settings: AppSettings,
    *,
    purpose: str = "write",
    num_ctx_override: int | None = None,
    temperature_override: float | None = None,
    top_p_override: float | None = None,
    top_k_override: int | None = None,
    presence_penalty_override: float | None = None,
    deep_think_requested: bool = False,
    speed_preset_override: SpeedPreset | None = None,
) -> ResolvedSampling:
    """Resolve safe Ollama sampling options and thinking toggle.

    Enforces:
    - Writing defaults: temp=0.7, top_p=0.8, top_k=20, presence_penalty=1.2, think=False.
    - Never allows temperature <= 0.3 for writing/chat/edit (prevents repetition loops).
    - Thinking mode is OFF for writing; only allowed for 'plan' and 'verify' when
      permitted by the active Speed preset.
    """
    warnings: list[str] = []
    preset = speed_preset_override or settings.speed_preset
    preset_cfg = SPEED_PRESETS[preset]

    temp = temperature_override if temperature_override is not None else settings.temperature
    top_p = top_p_override if top_p_override is not None else settings.top_p
    top_k = top_k_override if top_k_override is not None else settings.top_k
    presence_penalty = (
        presence_penalty_override
        if presence_penalty_override is not None
        else settings.presence_penalty
    )
    num_ctx = num_ctx_override if num_ctx_override is not None else settings.num_ctx
    num_ctx = max(2048, min(16384, int(num_ctx)))

    if purpose in {"write", "chat", "edit"} and temp <= 0.3:
        warnings.append(
            f"Clamped temperature from {temp:.2f} to {MIN_WRITING_TEMPERATURE:.2f} "
            "to prevent repetition loops on Qwen 3.5."
        )
        temp = MIN_WRITING_TEMPERATURE

    # Keep presence penalty in effective range for non-thinking writing
    if purpose in {"write", "chat", "edit"} and presence_penalty < 0.8:
        warnings.append(
            f"Raised presence_penalty from {presence_penalty:.2f} to 1.00 "
            "for anti-repetition stability."
        )
        presence_penalty = 1.0

    # Deep think strictly gated to plan / verify steps and speed preset
    allow_think = purpose in {"plan", "verify"} and bool(preset_cfg["deep_think_allowed"])
    think = allow_think and (deep_think_requested or bool(preset_cfg["deep_think_default"]))
    if deep_think_requested and purpose not in {"plan", "verify"}:
        warnings.append("Deep Think is restricted to Plan/Verify steps and stays OFF for writing.")

    options: dict[str, Any] = {
        "num_ctx": num_ctx,
        "temperature": round(float(temp), 3),
        "top_p": round(float(top_p), 3),
        "top_k": int(top_k),
        "presence_penalty": round(float(presence_penalty), 3),
    }
    return ResolvedSampling(options=options, think=think, warnings=warnings)
