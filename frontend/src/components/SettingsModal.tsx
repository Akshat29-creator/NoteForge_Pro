import React, { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Check,
  CheckSquare,
  Copy,
  Database,
  FileInput,
  Info,
  Keyboard,
  Lock,
  Palette,
  RotateCcw,
  Search,
  Sliders,
  Sparkles,
  Trash2,
  X,
  Cpu,
} from 'lucide-react'
import { clearExportCache, deleteDesignOverride, fetchDiagnostics } from '../api'
import type { AppSettings, PdfLayout, SpeedPreset, SystemStatus, ThemeMeta } from '../types'
import { MiniThemeThumb } from './DesignCard'

type SectionId =
  | 'general'
  | 'model'
  | 'notes'
  | 'design'
  | 'verification'
  | 'inputs'
  | 'storage'
  | 'shortcuts'
  | 'privacy'
  | 'about'

const NAV_ITEMS: Array<{ id: SectionId; label: string; icon: React.ReactNode; keywords: string }> = [
  { id: 'general', label: 'General', icon: <Sliders className="w-4 h-4" />, keywords: 'theme light dark system accent language startup' },
  { id: 'model', label: 'Model & Performance', icon: <Cpu className="w-4 h-4" />, keywords: 'ollama model speed fast balanced thorough context vram sampling temperature thinking gpu offload' },
  { id: 'notes', label: 'Notes & Length', icon: <Sparkles className="w-4 h-4" />, keywords: 'mode auto length advisor general knowledge expand remembered' },
  { id: 'design', label: 'Design & PDF', icon: <Palette className="w-4 h-4" />, keywords: 'theme gallery auto design director parchment blueprint neural terminal midnight layout quality pdfa watermark author' },
  { id: 'verification', label: 'Verification', icon: <CheckSquare className="w-4 h-4" />, keywords: 'sandbox python mermaid provenance complexity compiler' },
  { id: 'inputs', label: 'Inputs', icon: <FileInput className="w-4 h-4" />, keywords: 'ocr vision downscale image url fetcher audio whisper' },
  { id: 'storage', label: 'Library & Storage', icon: <Database className="w-4 h-4" />, keywords: 'storage location cache clear disk' },
  { id: 'shortcuts', label: 'Shortcuts', icon: <Keyboard className="w-4 h-4" />, keywords: 'keyboard hotkey ctrl+k paste enter esc' },
  { id: 'privacy', label: 'Privacy & Diagnostics', icon: <Lock className="w-4 h-4" />, keywords: 'offline health diagnostics logs env' },
  { id: 'about', label: 'About', icon: <Info className="w-4 h-4" />, keywords: 'version fonts licenses ofl noteforge' },
]

const ACCENT_SWATCHES = [
  { label: 'Terracotta', hex: '#C2532D' },
  { label: 'Forest', hex: '#2F6F55' },
  { label: 'Cobalt', hex: '#2563EB' },
  { label: 'Plum', hex: '#6D28D9' },
  { label: 'Slate', hex: '#334155' },
]

const Row: React.FC<{ label: string; help: string; children: React.ReactNode }> = ({
  label,
  help,
  children,
}) => (
  <div
    className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 py-3 border-b"
    style={{ borderColor: 'var(--nf-line)' }}
  >
    <div className="min-w-0 max-w-md">
      <div className="text-[13px] font-medium">{label}</div>
      <div className="text-[11.5px] mt-0.5 leading-snug" style={{ color: 'var(--nf-muted)' }}>
        {help}
      </div>
    </div>
    <div className="shrink-0">{children}</div>
  </div>
)

interface SettingsModalProps {
  open: boolean
  initialSection?: SectionId
  status: SystemStatus | null
  settings: AppSettings
  themes: ThemeMeta[]
  onPatchSettings: (patch: Partial<AppSettings>) => void
  onApplyThemeNow?: (themeId: string) => void
  onRefreshStatus: () => void
  onOpenOnboarding?: () => void
  isAdmin?: boolean
  onClose: () => void
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  initialSection = 'general',
  status,
  settings,
  themes,
  onPatchSettings,
  onApplyThemeNow,
  onRefreshStatus,
  onOpenOnboarding,
  isAdmin = false,
  onClose,
}) => {
  const [lanInfo, setLanInfo] = useState<{ allow_lan: boolean; lan_urls: string[] } | null>(null)
  useEffect(() => {
    if (open && isAdmin) {
      fetch('/api/admin/settings')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && setLanInfo({ allow_lan: Boolean(d.allow_lan), lan_urls: d.lan_urls ?? [] }))
        .catch(() => {})
    }
  }, [open, isAdmin])
  const [section, setSection] = useState<SectionId>(initialSection)
  const [search, setSearch] = useState('')
  const [diag, setDiag] = useState<Record<string, unknown> | null>(null)
  const [comfyStatus, setComfyStatus] = useState<{ online?: boolean; all_models_ready?: boolean; installed?: boolean } | null>(null)
  const [savedToast, setSavedToast] = useState(false)
  const [cacheMsg, setCacheMsg] = useState('')
  const [copiedDiag, setCopiedDiag] = useState(false)

  useEffect(() => {
    if (open) {
      setSection(initialSection)
      setSearch('')
      setCacheMsg('')
      fetchDiagnostics().then(setDiag).catch(() => {})
      fetch('/api/images/status').then((r) => r.json()).then(setComfyStatus).catch(() => {})
    }
  }, [open, initialSection])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const filteredNav = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return NAV_ITEMS
    return NAV_ITEMS.filter(
      (n) => n.label.toLowerCase().includes(q) || n.keywords.includes(q),
    )
  }, [search])

  if (!open) return null

  const save = (patch: Partial<AppSettings>) => {
    onPatchSettings(patch)
    setSavedToast(true)
    window.setTimeout(() => setSavedToast(false), 1100)
  }

  const resetSection = () => {
    const defaults: Record<SectionId, Partial<AppSettings>> = {
      general: { ui_theme: 'light', ui_accent: '#C2532D', default_language: 'auto' },
      model: {
        num_ctx: 8192,
        speed_preset: 'balanced',
        temperature: 0.7,
        top_p: 0.8,
        top_k: 20,
        presence_penalty: 1.2,
        deep_think: false,
        auto_offload_gpu: true,
        vram_safety_mb: 512,
      },
      notes: { default_note_mode: 'auto', default_cs_domain: 'auto', expand_gk_default: false },
      design: {
        auto_design_director: true,
        default_theme: 'auto',
        default_layout: 'flowing',
        default_density: 'comfortable',
        code_theme: 'dark',
        pdf_quality: 'print',
        pdf_include_cover: true,
        pdf_include_toc: true,
        pdf_author: '',
      },
      verification: {
        verify_python_code: true,
        verify_non_python_enabled: false,
        mermaid_validation_enabled: true,
        provenance_flags_enabled: true,
        complexity_check_enabled: true,
      },
      inputs: { vision_max_edge_px: 1536, url_fetcher_enabled: false, faster_whisper_enabled: false },
      storage: {},
      shortcuts: {},
      privacy: {},
      about: {},
    }
    if (Object.keys(defaults[section]).length > 0) save(defaults[section])
  }

  const selectCls = 'rounded-lg px-2.5 py-1.5 text-[12.5px] min-w-[160px]'
  const selectStyle = {
    background: 'var(--nf-bg)',
    border: '1px solid var(--nf-line)',
    color: 'var(--nf-ink)',
  }
  const overrides = status?.design_overrides ?? settings.design_overrides ?? {}

  return (
    <div
      className="fixed inset-0 z-50 bg-black/45 backdrop-blur-[2px] flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Settings"
        className="w-full max-w-5xl h-[84vh] max-h-[780px] rounded-2xl flex overflow-hidden"
        style={{
          background: 'var(--nf-surface)',
          border: '1px solid var(--nf-line)',
          boxShadow: 'var(--nf-shadow-md)',
          color: 'var(--nf-ink)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Left Navigation + Search */}
        <nav
          className="w-60 shrink-0 flex flex-col border-r p-3 gap-2"
          style={{ background: 'var(--nf-surface-2)', borderColor: 'var(--nf-line)' }}
        >
          <div className="px-1.5 pt-0.5 pb-1 flex items-center justify-between">
            <h2 className="nf-serif text-[18px] font-semibold">Settings</h2>
            {savedToast && (
              <span className="inline-flex items-center gap-1 text-[10.5px] text-emerald-600 font-medium">
                <Check className="w-3 h-3" /> Saved
              </span>
            )}
          </div>
          <div
            className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg"
            style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
          >
            <Search className="w-3.5 h-3.5" style={{ color: 'var(--nf-muted)' }} />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search settings…"
              className="w-full bg-transparent text-[12px] focus:outline-none"
            />
          </div>
          <div className="flex-1 overflow-y-auto space-y-0.5 pt-1">
            {filteredNav.map((n) => {
              const active = section === n.id
              return (
                <button
                  key={n.id}
                  onClick={() => setSection(n.id)}
                  className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-[12.5px] font-medium text-left nf-transition"
                  style={{
                    background: active ? 'var(--nf-surface)' : 'transparent',
                    color: active ? 'var(--nf-ink)' : 'var(--nf-muted)',
                    boxShadow: active ? 'var(--nf-shadow-sm)' : 'none',
                  }}
                >
                  {n.icon}
                  <span className="truncate">{n.label}</span>
                </button>
              )
            })}
          </div>
        </nav>

        {/* Right content */}
        <div className="flex-1 flex flex-col min-w-0">
          <div
            className="px-6 py-4 border-b flex items-center justify-between shrink-0"
            style={{ borderColor: 'var(--nf-line)' }}
          >
            <div>
              <h3 className="text-[16px] font-semibold">
                {NAV_ITEMS.find((n) => n.id === section)?.label}
              </h3>
              <p className="text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>
                Changes autosave and apply immediately without restarting.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {!['storage', 'shortcuts', 'privacy', 'about'].includes(section) && (
                <button
                  onClick={resetSection}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11.5px] font-medium hover:bg-black/5"
                  style={{ border: '1px solid var(--nf-line)', color: 'var(--nf-muted)' }}
                >
                  <RotateCcw className="w-3 h-3" /> Reset section
                </button>
              )}
              <button
                aria-label="Close settings"
                onClick={onClose}
                className="p-1.5 rounded-lg hover:bg-black/5"
                style={{ color: 'var(--nf-muted)' }}
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-6 py-2">
            {/* 1. GENERAL */}
            {section === 'general' && (
              <div>
                <Row label="Appearance" help="Choose warm paper Light, warm charcoal Dark, or follow Windows.">
                  <select
                    value={settings.ui_theme}
                    onChange={(e) => save({ ui_theme: e.target.value })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="light">Light (warm paper)</option>
                    <option value="dark">Dark (warm charcoal)</option>
                    <option value="system">System</option>
                  </select>
                </Row>
                <Row label="Accent color" help="Applied to buttons, active chips, and focus rings.">
                  <div className="flex items-center gap-2">
                    {ACCENT_SWATCHES.map((sw) => {
                      const active = (settings.ui_accent ?? '#C2532D').toLowerCase() === sw.hex.toLowerCase()
                      return (
                        <button
                          key={sw.hex}
                          title={sw.label}
                          onClick={() => save({ ui_accent: sw.hex })}
                          className="w-6 h-6 rounded-full flex items-center justify-center border"
                          style={{
                            background: sw.hex,
                            borderColor: active ? 'var(--nf-ink)' : 'transparent',
                            transform: active ? 'scale(1.12)' : undefined,
                          }}
                        >
                          {active && <Check className="w-3.5 h-3.5 text-white" />}
                        </button>
                      )
                    })}
                  </div>
                </Row>
                <Row label="Default output language" help="Auto keeps the input language (supports Hindi Devanagari & Hinglish).">
                  <select
                    value={settings.default_language}
                    onChange={(e) => save({ default_language: e.target.value })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="auto">Auto-detect</option>
                    <option value="en">English</option>
                    <option value="hi">Hindi (Devanagari)</option>
                    <option value="hinglish">Hinglish</option>
                  </select>
                </Row>
              </div>
            )}

            {/* 2. MODEL & PERFORMANCE */}
            {section === 'model' && (
              <div>
                <Row label="Ollama model" help="Local models discovered from your running Ollama instance (/api/tags).">
                  <select
                    value={settings.default_model}
                    onChange={(e) => save({ default_model: e.target.value })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    {(status?.ollama?.models?.length
                      ? status.ollama.models
                      : [{ name: settings.default_model, size_gb: 0 }]
                    ).map((m) => (
                      <option key={m.name} value={m.name}>
                        {m.name} {m.size_gb ? `(${m.size_gb} GB)` : ''}
                      </option>
                    ))}
                  </select>
                </Row>
                <Row label="Speed preset" help="Fast skips Verify/Polish; Balanced runs Verify (recommended); Thorough is experimental (~3.5 min/topic).">
                  <select
                    value={settings.speed_preset}
                    onChange={(e) => save({ speed_preset: e.target.value as SpeedPreset })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="fast">Fast — Quick draft</option>
                    <option value="balanced">Balanced — Verify ON (recommended)</option>
                    <option value="thorough">Thorough (Experimental) — Slow, Verify + Think</option>
                    <option value="illustrated">Illustrated — Deep guide + ComfyUI AI images</option>
                  </select>
                </Row>
                <Row label={`Context window (${settings.num_ctx} tokens)`} help="8192 fits comfortably in 8 GB VRAM with qwen3.5:9b.">
                  <input
                    type="range"
                    min={4096}
                    max={16384}
                    step={1024}
                    value={settings.num_ctx}
                    onChange={(e) => save({ num_ctx: Number(e.target.value) })}
                    className="w-44 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row
                  label={`Writing temperature (${settings.temperature.toFixed(2)})`}
                  help="Automatically clamped >= 0.35 during writing to prevent Qwen 3.5 repetition loops."
                >
                  <input
                    type="range"
                    min={0.35}
                    max={1.2}
                    step={0.05}
                    value={Math.max(0.35, settings.temperature)}
                    onChange={(e) => save({ temperature: Number(e.target.value) })}
                    className="w-44 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Deep think (Plan & Verify)" help="Keeps thinking OFF during writing for speed and clean formatting.">
                  <input
                    type="checkbox"
                    checked={settings.deep_think}
                    onChange={(e) => save({ deep_think: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Auto-offload GPU when done" help="Unloads the model from VRAM after each completed generation (keep_alive: 0).">
                  <input
                    type="checkbox"
                    checked={settings.auto_offload_gpu}
                    onChange={(e) => save({ auto_offload_gpu: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label={`VRAM safety margin (${settings.vram_safety_mb ?? 512} MB)`} help="Target headroom before automatic context fallback triggers.">
                  <input
                    type="range"
                    min={256}
                    max={2048}
                    step={128}
                    value={settings.vram_safety_mb ?? 512}
                    onChange={(e) => save({ vram_safety_mb: Number(e.target.value) })}
                    className="w-44 accent-[var(--nf-accent)]"
                  />
                </Row>
              </div>
            )}

            {/* 3. NOTES & LENGTH */}
            {section === 'notes' && (
              <div>
                <Row label="Default note mode" help="Auto detects DSA, ML, System Design, Core CS, or general notes silently.">
                  <select
                    value={settings.default_note_mode}
                    onChange={(e) => save({ default_note_mode: e.target.value })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="auto">Auto (recommended)</option>
                    {status?.prompts.map((p) => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                </Row>
                <Row label="Expand with general knowledge (default)" help="Off by default to obey the strict No-Padding Rule. Additions are tagged AI-added.">
                  <input
                    type="checkbox"
                    checked={Boolean(settings.expand_gk_default)}
                    onChange={(e) => save({ expand_gk_default: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <div className="py-3 space-y-2">
                  <div className="text-[13px] font-medium">Remembered theme overrides</div>
                  <div className="text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>
                    Per-domain picks saved from the Design Director card.
                  </div>
                  {Object.keys(overrides).length === 0 ? (
                    <div className="text-[12px] italic" style={{ color: 'var(--nf-muted)' }}>
                      No overrides saved yet.
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {Object.entries(overrides).map(([dom, th]) => (
                        <span
                          key={dom}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px]"
                          style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)' }}
                        >
                          <strong className="uppercase">{dom}</strong> → {th}
                          <button
                            onClick={() => {
                              deleteDesignOverride(dom).then(() => onRefreshStatus())
                            }}
                            title="Clear override"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* 4. DESIGN & PDF (with 10-theme live thumbnail gallery!) */}
            {section === 'design' && (
              <div className="space-y-3 pb-4">
                <Row label="Auto Design Director" help="Automatically picks theme, layout, and code theme from content signals.">
                  <input
                    type="checkbox"
                    checked={settings.auto_design_director ?? true}
                    onChange={(e) => save({ auto_design_director: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <div className="pt-2 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[13px] font-medium">PDF Theme Gallery (10 design systems)</span>
                    <button
                      onClick={() => save({ default_theme: 'auto', auto_design_director: true })}
                      className="text-[11px] font-medium underline"
                      style={{ color: settings.auto_design_director !== false && settings.default_theme === 'auto' ? 'var(--nf-accent)' : 'var(--nf-muted)' }}
                    >
                      {settings.auto_design_director !== false && settings.default_theme === 'auto' ? 'Using Auto' : 'Use Auto'}
                    </button>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
                    {themes.map((t) => {
                      const active = settings.default_theme === t.id && settings.auto_design_director === false
                      return (
                        <button
                          key={t.id}
                          onClick={() => {
                            save({ default_theme: t.id, auto_design_director: false })
                            onApplyThemeNow?.(t.id)
                          }}
                          className="rounded-xl p-2 text-left nf-transition"
                          style={{
                            background: active ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                            border: active ? '1.5px solid var(--nf-accent)' : '1px solid var(--nf-line)',
                          }}
                          title={t.tagline}
                        >
                          <MiniThemeThumb swatch={t.swatch} isDark={t.is_dark_page} />
                          <div className="mt-1.5 flex items-center justify-between gap-1 text-[11px] font-semibold">
                            <span className="truncate">{t.name}</span>
                            {t.print_warning && (
                              <span title="Uses heavy ink if printed">
                                <AlertTriangle className="w-3 h-3 text-amber-500 shrink-0" />
                              </span>
                            )}
                          </div>
                        </button>
                      )
                    })}
                  </div>
                  <p className="text-[11px] flex items-center gap-1" style={{ color: 'var(--nf-muted)' }}>
                    <AlertTriangle className="w-3 h-3 text-amber-500 shrink-0" />
                    Midnight is designed for screen reading and uses heavy ink if printed.
                  </p>
                </div>
                <Row label="Default layout" help="Choose standard prose, dense multi-column cheat sheet, Cornell, or interview card.">
                  <select
                    value={settings.default_layout}
                    onChange={(e) => save({ default_layout: e.target.value as PdfLayout })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="flowing">Flowing notes</option>
                    <option value="cheatsheet_2col">2-Column cheat sheet</option>
                    <option value="cheatsheet_3col">3-Column cheat sheet</option>
                    <option value="cornell">Cornell style</option>
                    <option value="interview_card">Interview card</option>
                  </select>
                </Row>
                <Row label="Code block theme" help="Light code blocks save ink when printing on paper.">
                  <select
                    value={settings.code_theme}
                    onChange={(e) => save({ code_theme: e.target.value as 'dark' | 'light' })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="dark">Dark code cards</option>
                    <option value="light">Print-friendly light</option>
                  </select>
                </Row>
                <Row label="PDF quality" help="Print embeds crisp typography; Small compresses for quick sharing.">
                  <select
                    value={settings.pdf_quality}
                    onChange={(e) => save({ pdf_quality: e.target.value as 'screen' | 'print' | 'small' })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="print">Print (high quality)</option>
                    <option value="screen">Screen (balanced)</option>
                    <option value="small">Small file size</option>
                  </select>
                </Row>
                <Row label="Author / footer brand" help="Printed subtly on the cover page and PDF metadata.">
                  <input
                    value={settings.pdf_author}
                    onChange={(e) => save({ pdf_author: e.target.value })}
                    placeholder="Optional author name"
                    className={selectCls}
                    style={selectStyle}
                  />
                </Row>
                <Row label="AI image mode" help="Balanced adds up to floor(pages/3) concrete analogies only. Diagrams always use Mermaid/SVG.">
                  <select
                    value={settings.default_image_mode || 'balanced'}
                    onChange={(e) => save({ default_image_mode: e.target.value as 'off' | 'cover_only' | 'balanced' | 'rich' })}
                    className={selectCls}
                    style={selectStyle}
                  >
                    <option value="off">Off</option>
                    <option value="cover_only">Cover only</option>
                    <option value="balanced">Balanced (recommended)</option>
                    <option value="rich">Rich</option>
                  </select>
                </Row>
                <Row label="Max AI images per document" help="Hard cap combined with floor(target_pages / 3).">
                  <input
                    type="number"
                    min={0}
                    max={12}
                    value={settings.image_user_cap ?? 4}
                    onChange={(e) => save({ image_user_cap: Math.max(0, Math.min(12, Number(e.target.value) || 0)) })}
                    className={selectCls}
                    style={{ ...selectStyle, width: 88 }}
                  />
                </Row>
                <Row label="Optional PDF credit footer" help="Adds 'Generated with NoteForge Pro by Akshat Awasthi' subtly in the footer (off by default).">
                  <input
                    type="checkbox"
                    checked={Boolean(settings.optional_pdf_credit_footer)}
                    onChange={(e) => save({ optional_pdf_credit_footer: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
              </div>
            )}

            {/* 5. VERIFICATION */}
            {section === 'verification' && (
              <div>
                <div
                  className="my-3 rounded-xl p-3 text-[12px] flex items-start gap-2"
                  style={{ background: 'rgba(245, 158, 11, 0.12)', border: '1px solid rgba(245, 158, 11, 0.35)' }}
                >
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>
                    Python verification runs inside a <strong>restricted sandbox, for your own notes only</strong> (isolated temp dir, 5s timeout, no network). Do not run untrusted code.
                  </span>
                </div>
                <Row label="Verify Python code snippets" help="Executes Python blocks and attaches a Verified badge when output matches.">
                  <input
                    type="checkbox"
                    checked={settings.verify_python_code}
                    onChange={(e) => save({ verify_python_code: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Mermaid diagram validation" help="Renders every Mermaid diagram locally; auto-retries syntax errors up to 2 times.">
                  <input
                    type="checkbox"
                    checked={settings.mermaid_validation_enabled ?? true}
                    onChange={(e) => save({ mermaid_validation_enabled: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Source provenance flags" help="Marks claims unsupported by your input with a subtle check badge.">
                  <input
                    type="checkbox"
                    checked={settings.provenance_flags_enabled ?? true}
                    onChange={(e) => save({ provenance_flags_enabled: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Complexity sanity check" help="Flags potential mismatches between stated Big-O and shown loop/recursion structure.">
                  <input
                    type="checkbox"
                    checked={settings.complexity_check_enabled ?? true}
                    onChange={(e) => save({ complexity_check_enabled: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
              </div>
            )}

            {/* 6. INPUTS */}
            {section === 'inputs' && (
              <div>
                <Row label={`Image downscale max edge (${settings.vision_max_edge_px}px)`} help="Resizes large screenshots/scans before vision OCR to save 8 GB VRAM.">
                  <input
                    type="range"
                    min={768}
                    max={2560}
                    step={128}
                    value={settings.vision_max_edge_px}
                    onChange={(e) => save({ vision_max_edge_px: Number(e.target.value) })}
                    className="w-44 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="URL fetcher" help="Disabled by default to preserve strict 100% offline operation.">
                  <input
                    type="checkbox"
                    checked={settings.url_fetcher_enabled}
                    onChange={(e) => save({ url_fetcher_enabled: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Local audio transcription (faster-whisper)" help="Optional stub — unavailable unless faster-whisper is installed locally.">
                  <input
                    type="checkbox"
                    disabled={!status?.faster_whisper_available}
                    checked={settings.faster_whisper_enabled}
                    onChange={(e) => save({ faster_whisper_enabled: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)] disabled:opacity-40"
                  />
                </Row>
                <div className="pt-4 pb-1 text-[12px] font-semibold uppercase tracking-wider" style={{ color: 'var(--nf-muted)' }}>
                  Local Image Generation (ComfyUI · FLUX.2 Klein 4B FP8)
                </div>
                <Row
                  label="ComfyUI status"
                  help="Used automatically by Illustrated mode. Ollama LLM unloads first so both fit in 8 GB VRAM."
                >
                  <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium px-2.5 py-1 rounded-full" style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)' }}>
                    <span className="w-2 h-2 rounded-full" style={{ background: comfyStatus?.online ? '#16A34A' : comfyStatus?.all_models_ready ? '#D97706' : '#9CA3AF' }} />
                    {comfyStatus?.online ? 'Online' : comfyStatus?.all_models_ready ? 'Ready (auto-starts)' : comfyStatus?.installed ? 'Models downloading' : 'Not installed'}
                  </span>
                </Row>
                <Row label="Enable AI illustrations in Illustrated mode" help="Generates conceptual editorial images locally via http://127.0.0.1:8188.">
                  <input
                    type="checkbox"
                    checked={settings.comfyui_enabled ?? true}
                    onChange={(e) => save({ comfyui_enabled: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label="Auto-start ComfyUI headless" help="Launches the configured COMFYUI_INSTALL_DIR with --lowvram only when Illustrated mode runs.">
                  <input
                    type="checkbox"
                    checked={settings.comfyui_auto_start ?? true}
                    onChange={(e) => save({ comfyui_auto_start: e.target.checked })}
                    className="w-4 h-4 accent-[var(--nf-accent)]"
                  />
                </Row>
                <Row label={`Max auto visuals per note (${settings.comfyui_max_images ?? 8})`} help="Auto mode scales up to this cap based on PDF length (labeled SVG diagrams are instant; ComfyUI images take ~6–12s each).">
                  <input
                    type="range"
                    min={1}
                    max={16}
                    step={1}
                    value={settings.comfyui_max_images ?? 8}
                    onChange={(e) => save({ comfyui_max_images: Number(e.target.value) })}
                    className="w-40 accent-[var(--nf-accent)]"
                  />
                </Row>
              </div>
            )}

            {/* 7. LIBRARY & STORAGE */}
            {section === 'storage' && (
              <div>
                <Row label="Local data directory" help="SQLite database, uploaded source assets, and exported PDFs live here.">
                  <span className="font-mono text-[11px]">{String(diag?.storage_dir ?? settings.storage_dir)}</span>
                </Row>
                <Row label="Export & upload cache" help="Clear temporary exported PDFs from disk (does not delete your projects).">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>
                      {diag?.cache_mb != null ? `${diag.cache_mb} MB` : '—'}
                    </span>
                    <button
                      onClick={async () => {
                        const res = await clearExportCache()
                        setCacheMsg(`Removed ${res.cleared_files} cached export file(s).`)
                        fetchDiagnostics().then(setDiag).catch(() => {})
      fetch('/api/images/status').then((r) => r.json()).then(setComfyStatus).catch(() => {})
                      }}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11.5px] font-medium hover:bg-rose-500/10 text-rose-600"
                      style={{ border: '1px solid var(--nf-line)' }}
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Clear cache
                    </button>
                  </div>
                </Row>
                {cacheMsg && <p className="text-[12px] text-emerald-600 py-2">{cacheMsg}</p>}
              </div>
            )}

            {/* 8. SHORTCUTS */}
            {section === 'shortcuts' && (
              <div className="py-2 space-y-2 text-[12.5px]">
                {[
                  ['Ctrl + K', 'Open Command Palette'],
                  ['Ctrl + V', 'Paste screenshot directly as source image'],
                  ['Enter', 'Send prompt / generate notes'],
                  ['Shift + Enter', 'Insert newline in composer'],
                  ['Escape', 'Close popover, palette, or modal'],
                ].map(([k, d]) => (
                  <div
                    key={k}
                    className="flex items-center justify-between py-2.5 border-b"
                    style={{ borderColor: 'var(--nf-line)' }}
                  >
                    <span>{d}</span>
                    <kbd
                      className="px-2 py-0.5 rounded-md font-mono text-[11px]"
                      style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)' }}
                    >
                      {k}
                    </kbd>
                  </div>
                ))}
              </div>
            )}

            {/* 9. PRIVACY & DIAGNOSTICS */}
            {section === 'privacy' && (
              <div className="space-y-3 py-2">
                <Row label="100% Offline Guarantee" help="All AI inference, fonts, Mermaid, KaTeX, and PDF export run locally on Windows.">
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-700 text-[11.5px] font-semibold">
                    <Lock className="w-3.5 h-3.5" /> Offline Verified
                  </span>
                </Row>
                {isAdmin && lanInfo && (
                  <Row
                    label="Allow other devices on my network"
                    help="Warning: default bind is 127.0.0.1. Enabling requires login on every device and running start_lan.bat to bind 0.0.0.0."
                  >
                    <div className="flex flex-col items-end gap-1">
                      <input
                        type="checkbox"
                        checked={lanInfo.allow_lan}
                        onChange={async (e) => {
                          const next = e.target.checked
                          const r = await fetch('/api/admin/settings', {
                            method: 'PATCH',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ allow_lan: next }),
                          })
                          if (r.ok) setLanInfo(await r.json())
                        }}
                        className="w-4 h-4 accent-[var(--nf-accent)]"
                      />
                      {lanInfo.allow_lan && lanInfo.lan_urls.length > 0 && (
                        <span className="text-[11px] font-mono" style={{ color: 'var(--nf-accent)' }}>
                          {lanInfo.lan_urls[0]}
                        </span>
                      )}
                    </div>
                  </Row>
                )}
                <Row label="Copy diagnostics JSON" help="Copies Ollama health, env var status, cache size, and theme count.">
                  <button
                    onClick={() => {
                      navigator.clipboard?.writeText(JSON.stringify(diag ?? {}, null, 2))
                      setCopiedDiag(true)
                      window.setTimeout(() => setCopiedDiag(false), 1400)
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11.5px] font-medium"
                    style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)' }}
                  >
                    {copiedDiag ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                    {copiedDiag ? 'Copied' : 'Copy diagnostics'}
                  </button>
                </Row>
                <pre
                  className="rounded-xl p-3 text-[11px] font-mono overflow-x-auto"
                  style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
                >
                  {JSON.stringify(diag ?? { status: 'loading…' }, null, 2)}
                </pre>
              </div>
            )}

            {/* 10. ABOUT */}
            {section === 'about' && (
              <div className="py-4 space-y-3 text-[13px] leading-relaxed">
                <div className="flex items-baseline justify-between flex-wrap gap-2">
                  <div className="nf-serif text-2xl font-semibold">NoteForge Pro</div>
                  <span className="text-[12px] font-medium px-2.5 py-0.5 rounded-full" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>
                    Built by Akshat Awasthi
                  </span>
                </div>
                <p style={{ color: 'var(--nf-muted)' }}>
                  Local, offline, multi-user AI study-notes studio for Windows. Built with FastAPI, SQLite FTS5,
                  Argon2id auth &amp; per-user isolation, Ollama (<code>qwen3.5:9b</code>), Playwright Chromium (<code>--disable-gpu</code>), PyMuPDF,
                  pypdf, KaTeX, Mermaid, Chart.js, and 9 bundled OFL fonts including Devanagari.
                </p>
                {onOpenOnboarding && (
                  <button
                    onClick={() => { onClose(); onOpenOnboarding() }}
                    className="px-3.5 py-1.5 rounded-lg text-[12px] font-medium border"
                    style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}
                  >
                    Re-open onboarding wizard
                  </button>
                )}
                <div className="grid grid-cols-2 gap-2 pt-2 text-[12px]">
                  {[
                    ['PDF themes', '10 distinct design systems'],
                    ['Auto Design Director', 'config/design_rules.yaml'],
                    ['Length Advisor', 'config/length.yaml'],
                    ['Code Sandbox', 'restricted sandbox, for your own notes only'],
                  ].map(([k, v]) => (
                    <div
                      key={k}
                      className="rounded-xl p-3"
                      style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
                    >
                      <div className="text-[10.5px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-muted)' }}>
                        {k}
                      </div>
                      <div className="mt-0.5 font-medium">{v}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
