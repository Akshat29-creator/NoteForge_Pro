"""Pydantic data models shared across API routes, store, and pipeline."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.config import SpeedPreset


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    folder: str = "General"
    tags: list[str] = Field(default_factory=list)
    note_mode: str = "auto"
    cs_domain: str | None = None
    theme: str = "auto"
    language: str = "auto"


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    folder: str | None = None
    tags: list[str] | None = None
    note_mode: str | None = None
    cs_domain: str | None = None
    theme: str | None = None
    language: str | None = None


class ProjectOut(BaseModel):
    id: str
    title: str
    folder: str
    tags: list[str]
    note_mode: str
    cs_domain: str | None
    theme: str
    language: str
    created_at: str
    updated_at: str
    word_count: int = 0
    page_count: int | None = None


class ChatMessageIn(BaseModel):
    project_id: str
    content: str = Field(min_length=1)
    model: str | None = None
    num_ctx: int | None = Field(default=None, ge=2048, le=16384)
    speed_preset: SpeedPreset | None = None
    deep_think: bool = False
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.1, le=1.0)
    top_k: int | None = Field(default=None, ge=1, le=100)
    presence_penalty: float | None = Field(default=None, ge=0.0, le=2.0)
    purpose: Literal["chat", "write", "plan", "verify", "edit"] = "write"
    note_mode: str | None = None
    cs_domain: str | None = None
    prompt_id: str | None = None
    document_mode: bool = True  # true = also stream into live document preview
    resume_from_text: str | None = None
    request_id: str | None = None
    include_source_ids: list[str] | None = None


class ChatMessageOut(BaseModel):
    id: str
    project_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    model: str | None = None
    stats_json: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class DocumentUpdate(BaseModel):
    markdown: str
    summary: str = "Manual edit"
    page_count: int | None = None


class DocumentOut(BaseModel):
    project_id: str
    markdown: str
    word_count: int
    page_count: int | None
    updated_at: str


class NotePreferenceIn(BaseModel):
    note_type: str
    choice: Literal["cheat_sheet", "standard", "deep_dive"]
    options_json: dict[str, Any] = Field(default_factory=dict)


class SettingsPatch(BaseModel):
    ollama_base_url: str | None = None
    default_model: str | None = None
    num_ctx: int | None = Field(default=None, ge=2048, le=16384)
    keep_alive: str | None = None
    auto_offload_gpu: bool | None = None
    speed_preset: SpeedPreset | None = None
    deep_think: bool | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.1, le=1.0)
    top_k: int | None = Field(default=None, ge=1, le=100)
    presence_penalty: float | None = Field(default=None, ge=0.0, le=2.0)
    vision_max_edge_px: int | None = Field(default=None, ge=512, le=3072)
    url_fetcher_enabled: bool | None = None
    faster_whisper_enabled: bool | None = None
    default_theme: str | None = None
    default_note_mode: str | None = None
    default_cs_domain: str | None = None
    default_language: str | None = None
    default_layout: str | None = None
    default_density: str | None = None
    auto_design_director: bool | None = None
    design_medium: str | None = None
    expand_gk_default: bool | None = None
    pdf_quality: str | None = None
    pdf_include_cover: bool | None = None
    pdf_include_toc: bool | None = None
    pdf_author: str | None = None
    optional_pdf_credit_footer: bool | None = None
    ui_theme: str | None = None
    ui_accent: str | None = None
    code_theme: str | None = None
    vram_safety_mb: int | None = Field(default=None, ge=128, le=4096)
    mermaid_validation_enabled: bool | None = None
    provenance_flags_enabled: bool | None = None
    complexity_check_enabled: bool | None = None
    verify_python_code: bool | None = None
    verify_non_python_enabled: bool | None = None
    design_overrides: dict[str, str] | None = None
    cpp_compiler: str | None = None
    java_compiler: str | None = None
    comfyui_base_url: str | None = None
    comfyui_install_dir: str | None = None
    comfyui_enabled: bool | None = None
    comfyui_auto_start: bool | None = None
    comfyui_max_images: int | None = Field(default=None, ge=1, le=16)
    default_image_mode: Literal["off", "cover_only", "balanced", "rich"] | None = None
    image_user_cap: int | None = Field(default=None, ge=0, le=12)


class SourceUpdate(BaseModel):
    caption: str | None = None
    include_mode: Literal["must_include", "reference_only", "ignore"] | None = None


class PdfExportRequest(BaseModel):
    project_id: str
    markdown: str | None = None  # optional override for "Notes -> PDF Only"
    persist: bool = True  # false when exporting an earlier chat turn snapshot so latest active doc stays intact
    title: str | None = None
    subtitle: str | None = None
    author: str | None = None
    subject_badge: str | None = None
    theme: str = "auto"
    layout: Literal["flowing", "codex_margin", "cheatsheet_2col", "cheatsheet_3col", "cornell", "interview_card"] = "flowing"
    code_theme: Literal["dark", "light"] = "dark"
    density_level: int = Field(default=0, ge=-1, le=4)
    medium: str = "auto"
    target_min: int | None = None
    target_max: int | None = None
    page_size: Literal["A4", "Letter"] = "A4"
    quality: Literal["screen", "print", "small"] = "print"
    include_cover: bool = True
    include_toc: bool = True
    include_glossary: bool = False
    include_formula_sheet: bool = False
    include_top_ten: bool = False
    include_key_dates: bool = False
    include_selftest: bool = False
    include_srs: bool = False
    include_qr: bool = False
    colorblind_safe: bool = False
    accent_override: str | None = None
    logo_data_uri: str | None = None
    watermark_text: str | None = None
    header_text: str | None = None
    pdfa_best_effort: bool = False


class TelemetrySnapshot(BaseModel):

    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None
    vram_pct: float | None = None
    gpu_name: str | None = None
    gpu_temp_c: float | None = None
    ram_used_gb: float
    ram_total_gb: float
    ram_pct: float
    cpu_pct: float
    tokens_per_sec: float = 0.0
    active_model: str | None = None
    active_num_ctx: int | None = None
