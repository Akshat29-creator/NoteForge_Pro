"""Core configuration, speed presets, and sampling guardrails for NoteForge Pro."""

from __future__ import annotations

import os
from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
CONFIG_DIR = ROOT_DIR / "config"
PROMPTS_DIR = ROOT_DIR / "prompts"
THEMES_DIR = ROOT_DIR / "themes"
SAMPLES_DIR = ROOT_DIR / "samples"
LENGTH_YAML_PATH = CONFIG_DIR / "length.yaml"

# Playwright Chromium launch flags enforcing zero GPU / VRAM usage.
PLAYWRIGHT_CHROMIUM_ARGS: list[str] = [
    "--disable-gpu",
    "--disable-gpu-compositing",
    "--disable-gpu-rasterization",
    "--disable-software-rasterizer",
    "--use-gl=disabled",
    "--no-sandbox",
]

# Recommended Ollama environment variables for 8 GB VRAM GPUs.
RECOMMENDED_OLLAMA_ENV: dict[str, str] = {
    "OLLAMA_FLASH_ATTENTION": "1",
    "OLLAMA_KV_CACHE_TYPE": "q8_0",
}

# Writing safety guardrail: Qwen 3.5 enters repetition loops at low temperature.
MIN_WRITING_TEMPERATURE = 0.35


class SpeedPreset(str, Enum):
    FAST = "fast"
    BALANCED = "balanced"
    THOROUGH = "thorough"
    ILLUSTRATED = "illustrated"


SPEED_PRESETS: dict[SpeedPreset, dict[str, Any]] = {
    SpeedPreset.FAST: {
        "label": "Fast",
        "description": "Quickest output. Verify OFF, Polish OFF, Deep Think OFF.",
        "verify_enabled": False,
        "polish_enabled": False,
        "deep_think_allowed": False,
        "deep_think_default": False,
        "generate_images": False,
    },
    SpeedPreset.BALANCED: {
        "label": "Balanced",
        "description": "Good quality & speed. Verify ON, Polish OFF, Deep Think OFF.",
        "verify_enabled": True,
        "polish_enabled": False,
        "deep_think_allowed": True,
        "deep_think_default": False,
        "generate_images": False,
    },
    SpeedPreset.THOROUGH: {
        "label": "Thorough (Experimental)",
        "description": "Experimental — enables Think on Plan/Critique + Polish. Much slower (~3.5 min/topic) and currently scores lower than Balanced on code verification and redundancy.",
        "experimental": True,
        "verify_enabled": True,
        "polish_enabled": True,
        "deep_think_allowed": True,
        "deep_think_default": True,
        "generate_images": False,
    },
    SpeedPreset.ILLUSTRATED: {
        "label": "Illustrated",
        "description": "Deepest breakdown + AI illustrations (ComfyUI FLUX.2 Klein 4B) + rich Mermaid diagrams. Auto-offloads LLM for VRAM safety.",
        "verify_enabled": True,
        "polish_enabled": True,
        "deep_think_allowed": True,
        "deep_think_default": True,
        "generate_images": True,
    },
}


class AppSettings(BaseModel):
    ollama_base_url: str = Field(
        default_factory=lambda: os.getenv("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
    )
    default_model: str = "qwen3.5:9b"
    num_ctx: int = Field(default=8192, ge=2048, le=16384)
    keep_alive: str = "10m"
    auto_offload_gpu: bool = True
    speed_preset: SpeedPreset = SpeedPreset.BALANCED
    deep_think: bool = False
    # Writing sampling defaults (non-thinking)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    top_p: float = Field(default=0.8, ge=0.1, le=1.0)
    top_k: int = Field(default=20, ge=1, le=100)
    presence_penalty: float = Field(default=1.2, ge=0.0, le=2.0)
    # Vision & input settings
    vision_max_edge_px: int = Field(default=1536, ge=512, le=3072)
    url_fetcher_enabled: bool = False
    faster_whisper_enabled: bool = False
    # UI / rendering defaults
    default_theme: str = "auto"
    default_note_mode: str = "auto"
    default_cs_domain: str = "auto"
    default_language: str = "auto"
    default_layout: str = "flowing"
    default_density: str = "comfortable"
    auto_design_director: bool = True
    design_medium: str = "auto"
    expand_gk_default: bool = False
    pdf_quality: str = "print"
    pdf_include_cover: bool = True
    pdf_include_toc: bool = True
    pdf_author: str = ""
    optional_pdf_credit_footer: bool = False
    ui_theme: str = "light"
    ui_accent: str = "#C2532D"
    code_theme: str = "dark"
    vram_safety_mb: int = Field(default=512, ge=128, le=4096)
    mermaid_validation_enabled: bool = True
    provenance_flags_enabled: bool = True
    complexity_check_enabled: bool = True
    verify_python_code: bool = True
    verify_non_python_enabled: bool = False
    design_overrides: dict[str, str] = Field(default_factory=dict)
    storage_dir: str = str(DATA_DIR)
    # Optional custom compiler paths (disabled unless explicitly configured)
    cpp_compiler: str = ""
    java_compiler: str = ""
    # Local ComfyUI image generation (FLUX.2 Klein 4B FP8 — auto-offloads LLM before generating!)
    comfyui_base_url: str = Field(
        default_factory=lambda: os.getenv("COMFY_URL", "http://127.0.0.1:8188")
    )
    comfyui_install_dir: str = Field(
        default_factory=lambda: os.getenv("COMFYUI_INSTALL_DIR", "")
    )
    comfyui_enabled: bool = True
    comfyui_auto_start: bool = True
    comfyui_max_images: int = Field(default=8, ge=1, le=16)
    default_image_mode: str = "balanced"  # off | cover_only | balanced | rich
    image_user_cap: int = Field(default=4, ge=0, le=12)


def load_length_config(path: Path | None = None) -> dict[str, Any]:
    """Load config/length.yaml deterministically."""
    cfg_path = path or LENGTH_YAML_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def ensure_dirs() -> None:
    """Create required local runtime directories (tolerate read-only rootfs)."""
    for directory in (DATA_DIR, CONFIG_DIR, PROMPTS_DIR, THEMES_DIR, SAMPLES_DIR):
        if directory.exists():
            continue
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            if directory == DATA_DIR:
                raise
    (DATA_DIR / "uploads").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "exports").mkdir(parents=True, exist_ok=True)


def get_ollama_env_status() -> dict[str, dict[str, str | bool | None]]:
    """Report current status of recommended Ollama env vars without mutating them."""
    status: dict[str, dict[str, str | bool | None]] = {}
    for key, recommended in RECOMMENDED_OLLAMA_ENV.items():
        current = os.environ.get(key)
        status[key] = {
            "current": current,
            "recommended": recommended,
            "is_set": current == recommended,
        }
    return status
