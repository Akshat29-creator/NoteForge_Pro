import React, { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  Camera,
  ChevronDown,
  FileText,
  Gauge,
  Image as ImageIcon,
  Layers,
  MessageSquare,
  Paperclip,
  Plus,
  Ruler,
  ScanEye,
  Square,
  Trash2,
  X,
} from 'lucide-react'
import type { IncludeMode, PromptTemplate, SourceItem, SpeedPreset, SpeedPresetMeta } from '../types'

interface ComposerProps {
  value: string
  onChange: (val: string) => void
  onSubmit: () => void
  onStop: () => void
  generating: boolean
  starting?: boolean
  sources: SourceItem[]
  onAttachFiles: (files: FileList) => void
  onPasteScreenshotHint: () => void
  onUpdateSource: (id: string, patch: { caption?: string; include_mode?: IncludeMode }) => void
  onDeleteSource: (id: string) => void
  onRunVision: (id: string) => void
  qaMode: boolean
  onToggleQaMode: () => void
  skipAiFormat: boolean
  onToggleSkipAi: () => void
  selectedMode: string
  onSelectMode: (modeId: string) => void
  prompts: PromptTemplate[]
  lengthPref: 'auto' | 'cheat_sheet' | 'standard' | 'deep_dive'
  onSelectLength: (pref: 'auto' | 'cheat_sheet' | 'standard' | 'deep_dive') => void
  speedPreset: SpeedPreset
  speedPresets: Record<SpeedPreset, SpeedPresetMeta>
  onSelectSpeed: (p: SpeedPreset) => void
  large?: boolean
  placeholder?: string
}

export const Composer: React.FC<ComposerProps> = ({
  value,
  onChange,
  onSubmit,
  onStop,
  generating,
  starting = false,
  sources,
  onAttachFiles,
  onPasteScreenshotHint,
  onUpdateSource,
  onDeleteSource,
  onRunVision,
  qaMode,
  onToggleQaMode,
  skipAiFormat,
  onToggleSkipAi,
  selectedMode,
  onSelectMode,
  prompts,
  lengthPref,
  onSelectLength,
  speedPreset,
  speedPresets,
  onSelectSpeed,
  large = false,
  placeholder,
}) => {
  const taRef = useRef<HTMLTextAreaElement | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)
  const [openMenu, setOpenMenu] = useState<'plus' | 'mode' | 'length' | 'speed' | null>(null)
  const [editingSrcId, setEditingSrcId] = useState<string | null>(null)
  const [captionDraft, setCaptionDraft] = useState('')
  const rootRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const el = taRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(large ? 220 : 170, Math.max(large ? 76 : 44, el.scrollHeight))}px`
  }, [value, large])

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpenMenu(null)
        setEditingSrcId(null)
      }
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenu(null)
        setEditingSrcId(null)
      }
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [])

  const activeModeLabel =
    selectedMode === 'auto'
      ? 'Auto'
      : prompts.find((p) => p.id === selectedMode)?.name ?? selectedMode

  const lengthLabels = {
    auto: 'Auto',
    cheat_sheet: 'Cheat Sheet',
    standard: 'Standard',
    deep_dive: 'Deep Dive',
  }

  return (
    <div ref={rootRef} className="w-full space-y-2 relative">
      {/* Hidden file picker */}
      <input
        ref={fileRef}
        type="file"
        multiple
        className="hidden"
        accept=".pdf,.docx,.pptx,.xlsx,.csv,.json,.txt,.md,.py,.cpp,.java,.js,.ts,.sql,.html,.epub,image/*"
        onChange={(e) => {
          if (e.target.files && e.target.files.length > 0) onAttachFiles(e.target.files)
          e.target.value = ''
        }}
      />

      {/* Main rounded composer surface (attachment chips live INSIDE, above the text box!) */}
      <div
        className={`rounded-2xl nf-transition ${large ? 'p-3.5' : 'p-2.5'}`}
        style={{
          background: 'var(--nf-surface)',
          border: '1px solid var(--nf-line)',
          boxShadow: large ? 'var(--nf-shadow-md)' : 'var(--nf-shadow-sm)',
        }}
      >
        {sources.length > 0 && (
          <div
            className="flex flex-wrap gap-1.5 pb-2 mb-2 border-b"
            style={{ borderColor: 'var(--nf-line)' }}
            data-testid="composer-attachment-chips"
          >
            {sources.map((src) => {
              const isImg = src.source_type === 'image'
              const isOpen = editingSrcId === src.id
              return (
                <div key={src.id} className="relative">
                  <button
                    onClick={() => {
                      if (isOpen) {
                        setEditingSrcId(null)
                      } else {
                        setCaptionDraft(src.caption ?? '')
                        setEditingSrcId(src.id)
                        setOpenMenu(null)
                      }
                    }}
                    className="inline-flex items-center gap-1.5 pl-2 pr-2 py-1 rounded-lg text-[11.5px] max-w-[200px] nf-transition"
                    style={{
                      background:
                        src.include_mode === 'ignore'
                          ? 'var(--nf-surface-2)'
                          : 'var(--nf-bg)',
                      border: '1px solid var(--nf-line)',
                      color: src.include_mode === 'ignore' ? 'var(--nf-muted)' : 'var(--nf-ink)',
                      opacity: src.include_mode === 'ignore' ? 0.65 : 1,
                      textDecoration: src.include_mode === 'ignore' ? 'line-through' : 'none',
                    }}
                    title={`${src.filename} — click to edit inclusion or caption`}
                  >
                    {isImg ? (
                      <ImageIcon className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--nf-accent)' }} />
                    ) : (
                      <FileText className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--nf-muted)' }} />
                    )}
                    <span className="truncate">{src.filename}</span>
                  </button>

                  {isOpen && (
                    <div
                      className="absolute bottom-full left-0 mb-2 z-50 w-64 rounded-2xl p-3 space-y-2.5 text-[12px]"
                      style={{
                        background: 'var(--nf-surface)',
                        border: '1px solid var(--nf-line)',
                        boxShadow: 'var(--nf-shadow-md)',
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold truncate">{src.filename}</span>
                        <button
                          onClick={() => {
                            onDeleteSource(src.id)
                            setEditingSrcId(null)
                          }}
                          className="p-1 rounded hover:bg-rose-500/10 text-rose-600"
                          title="Remove attachment"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                      <div className="grid grid-cols-3 gap-1">
                        {([
                          ['must_include', 'Must include'],
                          ['reference_only', 'Reference'],
                          ['ignore', 'Ignore'],
                        ] as const).map(([m, lbl]) => (
                          <button
                            key={m}
                            onClick={() => onUpdateSource(src.id, { include_mode: m })}
                            className="py-1 px-1.5 rounded-lg text-[10.5px] font-medium nf-transition"
                            style={{
                              background: src.include_mode === m ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                              border: src.include_mode === m ? '1px solid var(--nf-accent)' : '1px solid var(--nf-line)',
                              color: src.include_mode === m ? 'var(--nf-accent)' : 'var(--nf-ink)',
                            }}
                          >
                            {lbl}
                          </button>
                        ))}
                      </div>
                      {isImg && (
                        <div className="space-y-1.5">
                          <label className="text-[10.5px] font-medium" style={{ color: 'var(--nf-muted)' }}>
                            Caption
                          </label>
                          <input
                            value={captionDraft}
                            onChange={(e) => setCaptionDraft(e.target.value)}
                            onBlur={() => onUpdateSource(src.id, { caption: captionDraft })}
                            placeholder="Short figure caption…"
                            className="w-full px-2.5 py-1.5 rounded-lg text-[12px] bg-transparent focus:outline-none"
                            style={{ border: '1px solid var(--nf-line)', background: 'var(--nf-bg)' }}
                          />
                          <button
                            onClick={() => {
                              onRunVision(src.id)
                              setEditingSrcId(null)
                            }}
                            className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11.5px] font-medium"
                            style={{
                              background: 'var(--nf-surface-2)',
                              border: '1px solid var(--nf-line)',
                            }}
                          >
                            <ScanEye className="w-3.5 h-3.5" /> Run Vision OCR
                          </button>
                        </div>
                      )}
                      <button
                        onClick={() => setEditingSrcId(null)}
                        className="w-full text-[11px] py-1 rounded-lg hover:bg-black/5"
                        style={{ color: 'var(--nf-muted)' }}
                      >
                        Done
                      </button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
        {(qaMode || skipAiFormat) && (
          <div className="flex items-center gap-1.5 mb-2 px-1">
            {qaMode && (
              <span
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}
              >
                <MessageSquare className="w-3 h-3" /> Q&amp;A Mode
                <button onClick={onToggleQaMode} aria-label="Exit Q&A mode"><X className="w-3 h-3" /></button>
              </span>
            )}
            {skipAiFormat && (
              <span
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                style={{ background: 'var(--nf-surface-2)', color: 'var(--nf-ink)', border: '1px solid var(--nf-line)' }}
              >
                Skip AI: format as-is
                <button onClick={onToggleSkipAi} aria-label="Disable format as-is"><X className="w-3 h-3" /></button>
              </span>
            )}
          </div>
        )}

        <textarea
          ref={taRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              if (generating) onStop()
              else if (!starting && (value.trim() || sources.length > 0)) onSubmit()
            }
          }}
          placeholder={
            placeholder ??
            (qaMode
              ? 'Ask a question about your sources…'
              : skipAiFormat
                ? 'Paste typed notes to format straight into a PDF…'
                : 'Paste lecture notes, an outline, or drop files…')
          }
          className={`w-full resize-none bg-transparent focus:outline-none leading-relaxed ${large ? 'text-[15px] px-1' : 'text-[13.5px] px-1'}`}
          style={{ color: 'var(--nf-ink)' }}
        />

        {/* Composer bottom bar: + menu, quiet spacer, Send/Stop */}
        <div className="flex items-center justify-between gap-2 pt-2">
          <div className="flex items-center gap-1 relative">
            <button
              aria-label="Add files or options"
              onClick={() => setOpenMenu(openMenu === 'plus' ? null : 'plus')}
              className="w-8 h-8 rounded-xl flex items-center justify-center hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
              style={{ color: 'var(--nf-muted)', border: '1px solid var(--nf-line)' }}
            >
              <Plus className="w-4 h-4" />
            </button>

            {openMenu === 'plus' && (
              <div
                className="absolute bottom-full left-0 mb-2 z-50 w-56 rounded-2xl p-1.5 text-[12.5px] space-y-0.5"
                style={{
                  background: 'var(--nf-surface)',
                  border: '1px solid var(--nf-line)',
                  boxShadow: 'var(--nf-shadow-md)',
                }}
              >
                <button
                  onClick={() => {
                    fileRef.current?.click()
                    setOpenMenu(null)
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/5 text-left"
                >
                  <Paperclip className="w-4 h-4" style={{ color: 'var(--nf-muted)' }} /> Attach files
                </button>
                <button
                  onClick={() => {
                    onPasteScreenshotHint()
                    setOpenMenu(null)
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/5 text-left"
                >
                  <Camera className="w-4 h-4" style={{ color: 'var(--nf-muted)' }} /> Paste screenshot (Ctrl+V)
                </button>
                <div className="my-1 border-t" style={{ borderColor: 'var(--nf-line)' }} />
                <button
                  onClick={() => {
                    onToggleQaMode()
                    setOpenMenu(null)
                  }}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/5 text-left"
                >
                  <span className="flex items-center gap-2.5">
                    <MessageSquare className="w-4 h-4" style={{ color: 'var(--nf-muted)' }} /> Q&amp;A mode
                  </span>
                  {qaMode && <span className="text-[10.5px] font-semibold" style={{ color: 'var(--nf-accent)' }}>ON</span>}
                </button>
                <button
                  onClick={() => {
                    onToggleSkipAi()
                    setOpenMenu(null)
                  }}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/5 text-left"
                >
                  <span>Skip AI: format as-is</span>
                  {skipAiFormat && <span className="text-[10.5px] font-semibold" style={{ color: 'var(--nf-accent)' }}>ON</span>}
                </button>
              </div>
            )}
          </div>

          <button
            aria-label={generating ? 'Stop generation' : starting ? 'Starting…' : 'Generate notes'}
            onClick={generating ? onStop : onSubmit}
            disabled={starting || (!generating && !value.trim() && sources.length === 0)}
            className="w-8 h-8 rounded-xl flex items-center justify-center nf-transition disabled:opacity-35 disabled:cursor-not-allowed"
            style={{
              background: generating ? '#DC2626' : 'var(--nf-accent)',
              color: generating ? '#FFFFFF' : 'var(--nf-accent-ink)',
            }}
          >
            {generating ? <Square className="w-3.5 h-3.5 fill-current" /> : <ArrowUp className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Subtle chips under input: Mode (Auto), Length (Auto), Speed */}
      <div className="flex flex-wrap items-center gap-1.5 px-1 text-[11.5px] relative">
        {/* Mode chip */}
        <div className="relative">
          <button
            onClick={() => setOpenMenu(openMenu === 'mode' ? null : 'mode')}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full nf-transition hover:bg-black/5 dark:hover:bg-white/5"
            style={{ color: 'var(--nf-muted)', border: '1px solid var(--nf-line)' }}
          >
            <Layers className="w-3 h-3" />
            <span>Mode: <strong className="font-medium" style={{ color: 'var(--nf-ink)' }}>{activeModeLabel}</strong></span>
            <ChevronDown className="w-3 h-3" />
          </button>
          {openMenu === 'mode' && (
            <div
              className="absolute bottom-full left-0 mb-2 z-50 w-64 max-h-72 overflow-y-auto rounded-2xl p-1.5 text-[12px] space-y-0.5"
              style={{
                background: 'var(--nf-surface)',
                border: '1px solid var(--nf-line)',
                boxShadow: 'var(--nf-shadow-md)',
              }}
            >
              <button
                onClick={() => {
                  onSelectMode('auto')
                  setOpenMenu(null)
                }}
                className="w-full text-left px-3 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/5"
                style={{
                  background: selectedMode === 'auto' ? 'var(--nf-accent-soft)' : undefined,
                }}
              >
                <div className="font-semibold">Auto (recommended)</div>
                <div className="text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>
                  Detects DSA, ML, System Design, Core CS, or general notes silently
                </div>
              </button>
              <div className="my-1 border-t" style={{ borderColor: 'var(--nf-line)' }} />
              {prompts.map((p) => (
                <button
                  key={p.id}
                  onClick={() => {
                    onSelectMode(p.id)
                    setOpenMenu(null)
                  }}
                  className="w-full text-left px-3 py-1.5 rounded-xl hover:bg-black/5 dark:hover:bg-white/5"
                  style={{
                    background: selectedMode === p.id ? 'var(--nf-accent-soft)' : undefined,
                  }}
                >
                  <div className="font-medium truncate">{p.name}</div>
                  <div className="text-[10px] truncate" style={{ color: 'var(--nf-muted)' }}>{p.category}</div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Length chip */}
        <div className="relative">
          <button
            onClick={() => setOpenMenu(openMenu === 'length' ? null : 'length')}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full nf-transition hover:bg-black/5 dark:hover:bg-white/5"
            style={{ color: 'var(--nf-muted)', border: '1px solid var(--nf-line)' }}
          >
            <Ruler className="w-3 h-3" />
            <span>Length: <strong className="font-medium" style={{ color: 'var(--nf-ink)' }}>{lengthLabels[lengthPref]}</strong></span>
            <ChevronDown className="w-3 h-3" />
          </button>
          {openMenu === 'length' && (
            <div
              className="absolute bottom-full left-0 mb-2 z-50 w-56 rounded-2xl p-1.5 text-[12px] space-y-0.5"
              style={{
                background: 'var(--nf-surface)',
                border: '1px solid var(--nf-line)',
                boxShadow: 'var(--nf-shadow-md)',
              }}
            >
              {([
                ['auto', 'Auto', 'Runs Length Advisor card first'],
                ['cheat_sheet', 'Cheat Sheet', 'Dense 2–3 col revision summary'],
                ['standard', 'Standard', 'Balanced explanations & examples'],
                ['deep_dive', 'Deep Dive', 'Full derivations, code & dry runs'],
              ] as const).map(([k, lbl, desc]) => (
                <button
                  key={k}
                  onClick={() => {
                    onSelectLength(k)
                    setOpenMenu(null)
                  }}
                  className="w-full text-left px-3 py-1.5 rounded-xl hover:bg-black/5 dark:hover:bg-white/5"
                  style={{ background: lengthPref === k ? 'var(--nf-accent-soft)' : undefined }}
                >
                  <div className="font-medium">{lbl}</div>
                  <div className="text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>{desc}</div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Speed chip */}
        <div className="relative">
          <button
            onClick={() => setOpenMenu(openMenu === 'speed' ? null : 'speed')}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full nf-transition hover:bg-black/5 dark:hover:bg-white/5"
            style={{ color: 'var(--nf-muted)', border: '1px solid var(--nf-line)' }}
          >
            <Gauge className="w-3 h-3" />
            <span><strong className="font-medium" style={{ color: 'var(--nf-ink)' }}>{speedPresets[speedPreset]?.label ?? speedPreset}</strong></span>
            <ChevronDown className="w-3 h-3" />
          </button>
          {openMenu === 'speed' && (
            <div
              className="absolute bottom-full left-0 mb-2 z-50 w-60 rounded-2xl p-1.5 text-[12px] space-y-0.5"
              style={{
                background: 'var(--nf-surface)',
                border: '1px solid var(--nf-line)',
                boxShadow: 'var(--nf-shadow-md)',
              }}
            >
              {(['fast', 'balanced', 'thorough', 'illustrated'] as SpeedPreset[]).map((k) => (
                <button
                  key={k}
                  onClick={() => {
                    onSelectSpeed(k)
                    setOpenMenu(null)
                  }}
                  className="w-full text-left px-3 py-2 rounded-xl hover:bg-black/5 dark:hover:bg-white/5"
                  style={{ background: speedPreset === k ? 'var(--nf-accent-soft)' : undefined }}
                >
                  <div className="font-medium flex items-center justify-between">
                    <span>{speedPresets[k]?.label ?? k}</span>
                    {k === 'illustrated' && (
                      <span
                        className="text-[9.5px] font-bold uppercase px-1.5 py-0 rounded-full"
                        style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}
                      >
                        AI Images
                      </span>
                    )}
                  </div>
                  <div className="text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>
                    {speedPresets[k]?.description}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
