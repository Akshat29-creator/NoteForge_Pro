export type SpeedPreset = 'fast' | 'balanced' | 'thorough' | 'illustrated'
export type PdfLayout = 'flowing' | 'cheatsheet_2col' | 'cheatsheet_3col' | 'cornell' | 'interview_card'
export type IncludeMode = 'must_include' | 'reference_only' | 'ignore'

export interface OllamaModel {
  name: string
  size_gb: number
  modified_at?: string
  family?: string
  parameter_size?: string
  quantization_level?: string
}

export interface ApiErrorPayload {
  code: string
  message: string
  hint?: string | null
  command?: string | null
  partial_text?: string
}

export interface OllamaInfo {
  online: boolean
  base_url: string
  models: OllamaModel[]
  error?: ApiErrorPayload
}

export interface EnvVarStatus {
  current: string | null
  recommended: string
  is_set: boolean
}

export interface TelemetrySnapshot {
  timestamp: string
  vram_used_mb: number | null
  vram_total_mb: number | null
  vram_pct: number | null
  gpu_name: string | null
  ram_used_gb: number
  ram_total_gb: number
  ram_pct: number
  cpu_pct: number
  tokens_per_sec: number
  active_model: string | null
  active_num_ctx: number | null
}

export interface AppSettings {
  ollama_base_url: string
  default_model: string
  num_ctx: number
  keep_alive: string
  auto_offload_gpu: boolean
  speed_preset: SpeedPreset
  deep_think: boolean
  temperature: number
  top_p: number
  top_k: number
  presence_penalty: number
  vision_max_edge_px: number
  url_fetcher_enabled: boolean
  faster_whisper_enabled: boolean
  default_theme: string
  default_note_mode: string
  default_cs_domain: string
  default_language: string
  default_layout: PdfLayout
  pdf_quality: 'screen' | 'print' | 'small'
  pdf_include_cover: boolean
  pdf_include_toc: boolean
  pdf_author: string
  optional_pdf_credit_footer?: boolean
  ui_theme: string
  ui_accent?: string
  auto_design_director?: boolean
  design_medium?: string
  default_density?: string
  expand_gk_default?: boolean
  vram_safety_mb?: number
  mermaid_validation_enabled?: boolean
  provenance_flags_enabled?: boolean
  complexity_check_enabled?: boolean
  code_theme: 'dark' | 'light'
  verify_python_code: boolean
  verify_non_python_enabled: boolean
  design_overrides?: Record<string, string>
  cpp_compiler?: string
  java_compiler?: string
  default_image_mode?: 'off' | 'cover_only' | 'balanced' | 'rich'
  image_user_cap?: number
  comfyui_base_url?: string
  comfyui_install_dir?: string
  comfyui_enabled?: boolean
  comfyui_auto_start?: boolean
  comfyui_max_images?: number
  storage_dir: string
}

export interface SpeedPresetMeta {
  label: string
  description: string
  verify_enabled: boolean
  polish_enabled: boolean
  deep_think_allowed: boolean
  deep_think_default: boolean
  generate_images?: boolean
}

export interface ThemeMeta {
  id: string
  name: string
  tagline: string
  swatch: string[]
  is_dark_page: boolean
  print_warning?: boolean
  cover_style?: string
  default_code_theme?: 'dark' | 'light'
  bg?: string
  surface?: string
  ink?: string
  muted?: string
  accent?: string
  accent2?: string
  border?: string
  heading_font?: string
  body_font?: string
  mono_font?: string
  table_head_bg?: string
  table_head_ink?: string
  zebra_bg?: string
}

export interface DesignAlternative {
  id: string
  name: string
  swatch: string[]
  tagline: string
  print_warning?: boolean
}

export interface DesignDecision {
  theme: string
  theme_name: string
  accent: string
  layout: PdfLayout
  density: string
  code_theme: 'dark' | 'light'
  cover_style: string
  reason: string
  alternatives: DesignAlternative[]
  chosen_meta: {
    id: string
    name: string
    swatch: string[]
    tagline: string
    print_warning?: boolean
  }
  inputs_summary?: Record<string, unknown>
}

export interface LintWarning {
  code: string
  message: string
}

export interface LintResult {
  passed: boolean
  page_count: number
  target_min?: number | null
  target_max?: number | null
  checks: Record<string, boolean>
  warnings: LintWarning[]
  fonts_count?: number
  density_level_used?: number
}

export interface PromptTemplate {
  id: string
  name: string
  category: string
  description: string
  default_theme: string
  default_layout: PdfLayout
  starter_prompt: string
  system_prompt: string
}

export interface SourceItem {
  id: string
  project_id: string
  filename: string
  source_type: string
  mime_type?: string | null
  size_bytes: number
  language: string
  est_tokens: number
  warnings: string[]
  metadata: Record<string, unknown>
  extracted_text: string
  include_mode: IncludeMode
  caption: string | null
  storage_path: string | null
  created_at: string
}

export interface PdfExportResult {
  pdf_path: string
  filename: string
  page_count: number
  size_kb: number
  pdfa_note: string | null
  download_url: string
  inline_url: string
  theme_id: string
  images_used: string[]
  warnings: string[]
  lint?: LintResult
}

export interface SystemStatus {
  offline_mode: boolean
  ollama: OllamaInfo
  loaded_models: Array<{ name: string }>
  ollama_env: Record<string, EnvVarStatus>
  telemetry: TelemetrySnapshot
  settings: AppSettings
  speed_presets: Record<SpeedPreset, SpeedPresetMeta>
  themes: ThemeMeta[]
  prompts: PromptTemplate[]
  design_overrides?: Record<string, string>
  sandbox_notice: string
  faster_whisper_available: boolean
}

export interface Project {
  id: string
  title: string
  folder: string
  tags: string[]
  note_mode: string
  cs_domain: string | null
  theme: string
  language: string
  created_at: string
  updated_at: string
  word_count: number
  page_count: number | null
}

export interface ChatMessage {
  id: string
  project_id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  model?: string | null
  stats_json?: Record<string, unknown>
  created_at: string
}

export interface DocumentState {
  project_id: string
  markdown: string
  word_count: number
  page_count: number | null
  updated_at: string
}
