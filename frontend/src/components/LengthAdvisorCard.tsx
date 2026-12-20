import React, { useEffect, useState } from 'react'
import { AlertTriangle, Bookmark, Check, Sparkles } from 'lucide-react'

export interface AdvisorOption {
  key: 'cheat_sheet' | 'standard' | 'deep_dive'
  label: string
  description: string
  min_pages: number
  max_pages: number
  range_label: string
  layout: string
  recommended: boolean
  reason?: string | null
}

export interface AdvisorData {
  summary_sentence: string
  metrics: {
    word_count: number
    est_tokens: number
    distinct_topics: number
    code_blocks: number
    code_lines: number
    equations: number
    tables: number
    uploaded_images: number
    diagrams_detected: number
    input_type: string
    cs_domain: string
  }
  options: AdvisorOption[]
  recommended: 'cheat_sheet' | 'standard' | 'deep_dive'
  recommended_reason: string
  supported_min_pages: number
  supported_max_pages: number
  no_padding_warning: string | null
  needs_expansion_opt_in: boolean
  image_mode?: 'off' | 'cover_only' | 'balanced' | 'rich'
  image_budget?: { mode: string; allow_cover: boolean; max_body_images: number; reason: string }
  clarify_required?: boolean
  clarify?: { question: string; options: Array<{ id: string; label: string; mode: string; length_choice: 'cheat_sheet' | 'standard' | 'deep_dive' }> } | null
}

export interface AdvisorDecision {
  choice: 'cheat_sheet' | 'standard' | 'deep_dive'
  target_min: number
  target_max: number
  expand_general_knowledge: boolean
  remember_default: boolean
  image_mode?: 'off' | 'cover_only' | 'balanced' | 'rich'
  ai_image_count?: 'auto' | number
  toggles: Record<string, boolean>
}

interface LengthAdvisorCardProps {
  data: AdvisorData
  defaultAiImages?: boolean
  onApprove: (decision: AdvisorDecision) => void
  onCancel: () => void
  onRecheckTarget: (requestedPages: number) => void
}

export const LengthAdvisorCard: React.FC<LengthAdvisorCardProps> = ({
  data,
  defaultAiImages = false,
  onApprove,
  onCancel,
  onRecheckTarget,
}) => {
  const [selected, setSelected] = useState<'cheat_sheet' | 'standard' | 'deep_dive'>(data.recommended)
  const [exactEnabled, setExactEnabled] = useState(false)
  const recOpt = data.options.find((o) => o.key === selected) ?? data.options[1]
  const [manualPages, setManualPages] = useState(recOpt.max_pages)
  const [expandGk, setExpandGk] = useState(false)
  const [remember, setRemember] = useState(false)
  const [imageMode, setImageMode] = useState<'off' | 'cover_only' | 'balanced' | 'rich'>(
    data.image_mode || 'balanced',
  )
  const [aiImgCount, setAiImgCount] = useState<'auto' | number>('auto')
  const [toggles, setToggles] = useState<Record<string, boolean>>({
    code: true,
    diagrams: true,
    interview_questions: selected !== 'cheat_sheet',
    practice_problems: selected === 'deep_dive',
    glossary: selected !== 'cheat_sheet',
    cover_page: selected !== 'cheat_sheet',
    ai_images: (data.image_mode || 'balanced') === 'balanced' || (data.image_mode || 'balanced') === 'rich',
  })

  useEffect(() => {
    const opt = data.options.find((o) => o.key === selected)
    if (opt && !exactEnabled) {
      setManualPages(opt.max_pages)
    }
  }, [selected, data.options, exactEnabled])

  const domainLabel = (data.metrics.cs_domain || 'notes').toUpperCase()
  const needsOptIn =
    manualPages > data.supported_max_pages * 1.25 && manualPages > data.supported_max_pages + 1

  const handleSlider = (val: number) => {
    setManualPages(val)
    setExactEnabled(true)
    onRecheckTarget(val)
  }

  return (
    <div
      className="rounded-2xl p-3.5 space-y-2.5 text-xs"
      style={{
        background: 'var(--nf-surface)',
        border: '1px solid var(--nf-line)',
        boxShadow: 'var(--nf-shadow-sm)',
        color: 'var(--nf-ink)',
      }}
    >
      {/* Summary Header */}
      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold" style={{ color: 'var(--nf-accent)' }}>
            <Sparkles className="w-3.5 h-3.5" />
            Length Advisor
          </span>
          <span
            className="px-2 py-0.5 rounded-full text-[10px] font-mono"
            style={{ background: 'var(--nf-surface-2)', color: 'var(--nf-muted)' }}
          >
            {data.metrics.input_type.replace('_', ' ')} · {domainLabel}
          </span>
        </div>
        <p className="text-[12px] font-medium leading-snug">
          {data.summary_sentence}
        </p>
      </div>

      {/* 3 Selectable Options */}
      <div className="space-y-1.5">
        {data.options.map((opt) => {
          const isSel = selected === opt.key && !exactEnabled
          return (
            <button
              key={opt.key}
              onClick={() => {
                setSelected(opt.key)
                setExactEnabled(false)
                setManualPages(opt.max_pages)
              }}
              className="w-full text-left rounded-xl p-2.5 nf-transition"
              style={{
                background: isSel ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                border: isSel ? '1.5px solid var(--nf-accent)' : '1px solid var(--nf-line)',
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold">{opt.label}</span>
                  {opt.recommended && (
                    <span className="px-1.5 py-0 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-700 text-[9px] font-bold uppercase">
                      Recommended
                    </span>
                  )}
                </div>
                <span className="font-mono text-[11px] font-semibold shrink-0" style={{ color: 'var(--nf-accent)' }}>
                  {opt.range_label}
                </span>
              </div>
              <p className="text-[10.5px] mt-0.5 leading-snug" style={{ color: 'var(--nf-muted)' }}>{opt.description}</p>
              {opt.recommended && opt.reason && (
                <p className="text-[10.5px] text-emerald-700 mt-1 italic">{opt.reason}</p>
              )}
            </button>
          )
        })}
      </div>

      {/* Manual Page Slider & Fit Exactly N Pages */}
      <div
        className="rounded-xl p-2.5 space-y-1.5"
        style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
      >
        <div className="flex items-center justify-between text-[11px]">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={exactEnabled}
              onChange={(e) => setExactEnabled(e.target.checked)}
              className="accent-[var(--nf-accent)]"
            />
            Fit exactly <strong className="font-mono" style={{ color: 'var(--nf-accent)' }}>{manualPages}</strong> pages
          </label>
          <span className="text-[10px]" style={{ color: 'var(--nf-muted)' }}>
            Source supports ~{data.supported_min_pages}-{data.supported_max_pages}p
          </span>
        </div>
        <input
          type="range"
          min={1}
          max={25}
          step={1}
          value={manualPages}
          onChange={(e) => handleSlider(Number(e.target.value))}
          className="w-full accent-[var(--nf-accent)]"
        />
      </div>

      {/* No-Padding Rule Warning */}
      {(needsOptIn || data.no_padding_warning) && (
        <div
          className="rounded-xl p-2.5 space-y-1.5 text-[11px]"
          style={{
            background: 'rgba(245, 158, 11, 0.12)',
            border: '1px solid rgba(217, 119, 6, 0.35)',
            color: 'var(--nf-ink)',
          }}
        >
          <div className="flex items-start gap-1.5 font-medium">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-600" />
            <span>
              {data.no_padding_warning ||
                `Your input supports about ${data.supported_min_pages}-${data.supported_max_pages} pages. For ${manualPages} pages I would need to add general knowledge.`}
            </span>
          </div>
          <label className="flex items-start gap-1.5 pl-5 text-[10.5px] cursor-pointer leading-snug" style={{ color: 'var(--nf-muted)' }}>
            <input
              type="checkbox"
              checked={expandGk}
              onChange={(e) => setExpandGk(e.target.checked)}
              className="accent-[var(--nf-accent)] mt-0.5 shrink-0"
            />
            <span>
              Expand with general knowledge (tagged <strong>AI-added</strong>, 1-click removable)
            </span>
          </label>
        </div>
      )}

      {/* Element Toggles */}
      <div className="grid grid-cols-2 gap-1 text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>
        {([
          ['code', 'Code blocks'],
          ['diagrams', 'Diagrams'],
          ['interview_questions', 'Interview Qs'],
          ['practice_problems', 'Practice probs'],
          ['glossary', 'Glossary'],
          ['cover_page', 'Cover page'],
        ] as const).map(([k, lbl]) => (
          <label key={k} className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={toggles[k]}
              onChange={(e) => setToggles((t) => ({ ...t, [k]: e.target.checked }))}
              className="accent-[var(--nf-accent)]"
            />
            {lbl}
          </label>
        ))}
      </div>

      {/* AI Image Opt-In Question (OFF by default — user decides per PDF in every mode!) */}
      <div
        className="rounded-xl p-2.5 space-y-1.5 text-[11px]"
        style={{
          background: toggles.ai_images ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
          border: toggles.ai_images ? '1px solid var(--nf-accent)' : '1px solid var(--nf-line)',
        }}
      >
        <div className="flex items-start justify-between gap-2">
          <label className="flex items-start gap-2 cursor-pointer leading-snug">
            <input
              type="checkbox"
              checked={Boolean(toggles.ai_images)}
              onChange={(e) => setToggles((t) => ({ ...t, ai_images: e.target.checked }))}
              className="accent-[var(--nf-accent)] mt-0.5 shrink-0"
            />
            <span>
              <strong className="font-semibold">Generate AI illustrations?</strong>{' '}
              <span style={{ color: 'var(--nf-muted)' }}>
                (Optional — off by default. Uses local ComfyUI, ~10–25s)
              </span>
            </span>
          </label>
          {toggles.ai_images && (
            <div className="inline-flex rounded-lg overflow-hidden shrink-0 border" style={{ borderColor: 'var(--nf-line)' }}>
              {(['auto', 1, 2, 3, 5] as const).map((n) => (
                <button
                  key={String(n)}
                  type="button"
                  onClick={() => setAiImgCount(n)}
                  className="px-2 py-0.5 text-[10.5px] font-mono font-semibold"
                  style={{
                    background: aiImgCount === n ? 'var(--nf-accent)' : 'var(--nf-surface)',
                    color: aiImgCount === n ? '#FFFFFF' : 'var(--nf-ink)',
                  }}
                >
                  {n === 'auto' ? 'Auto' : n}
                </button>
              ))}
            </div>
          )}
        </div>
        <p className="pl-5 text-[10px]" style={{ color: 'var(--nf-muted)' }}>
          {toggles.ai_images && aiImgCount === 'auto'
            ? 'Auto mode scales with your PDF size (can exceed 3): crisp labeled SVG diagrams for algorithms/math + text-free ComfyUI illustrations for real-world analogies.'
            : ['hld', 'lld', 'aiml', 'dsa'].includes((data.metrics.cs_domain || '').toLowerCase()) || selected === 'deep_dive'
              ? `AI suggestion: Adds clear visuals for ${domainLabel} ${selected.replace('_', ' ')} notes — leave unchecked for faster text/diagram-only PDFs.`
              : 'Leave unchecked for fast text & Mermaid-only PDFs. You can also add visuals anytime after generation.'}
        </p>
      </div>

      {/* Deterministic Image Policy Mode & Budget */}
      <div className="rounded-xl px-2.5 py-2 space-y-1.5" style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)' }}>
        <div className="flex items-center justify-between gap-2 text-[11px]">
          <span className="font-medium">Illustrations</span>
          <span className="font-mono text-[10px]" style={{ color: 'var(--nf-muted)' }}>
            {imageMode === 'off'
              ? '0 illustrations'
              : imageMode === 'cover_only'
                ? 'Cover art only'
                : selected === 'cheat_sheet'
                  ? '0 illustrations (Cheat Sheet)'
                  : `${Math.max(0, Math.min(imageMode === 'rich' ? 8 : 4, Math.floor((exactEnabled ? manualPages : recOpt.max_pages) / 3)))} illustration(s) planned`}
          </span>
        </div>
        <div className="grid grid-cols-4 gap-1">
          {([
            ['off', 'Off'],
            ['cover_only', 'Cover only'],
            ['balanced', 'Balanced'],
            ['rich', 'Rich'],
          ] as const).map(([mId, mLbl]) => (
            <button
              key={mId}
              type="button"
              onClick={() => {
                setImageMode(mId)
                setToggles((t) => ({ ...t, ai_images: mId === 'balanced' || mId === 'rich' }))
              }}
              className="py-1 rounded-md text-[10.5px] font-medium nf-transition"
              style={
                imageMode === mId
                  ? { background: 'var(--nf-accent)', color: 'var(--nf-accent-ink)' }
                  : { background: 'var(--nf-surface)', border: '1px solid var(--nf-line)', color: 'var(--nf-ink)' }
              }
            >
              {mLbl}
            </button>
          ))}
        </div>
      </div>

      {/* Remember Choice */}
      <label className="flex items-center gap-1.5 text-[10.5px] cursor-pointer" style={{ color: 'var(--nf-muted)' }}>
        <Bookmark className="w-3 h-3" style={{ color: 'var(--nf-accent)' }} />
        <input
          type="checkbox"
          checked={remember}
          onChange={(e) => setRemember(e.target.checked)}
          className="accent-[var(--nf-accent)]"
        />
        Remember: Always {selected.replace('_', ' ')} for {domainLabel}
      </label>

      {/* Actions */}
      <div className="flex items-center gap-2 pt-1">
        <button
          disabled={needsOptIn && !expandGk}
          onClick={() =>
            onApprove({
              choice: selected,
              target_min: exactEnabled ? manualPages : recOpt.min_pages,
              target_max: exactEnabled ? manualPages : recOpt.max_pages,
              expand_general_knowledge: expandGk,
              remember_default: remember,
              image_mode: imageMode,
              ai_image_count: toggles.ai_images ? aiImgCount : 0,
              toggles: { ...toggles, ai_images: imageMode === 'balanced' || imageMode === 'rich' },
            })
          }
          className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-xl disabled:opacity-40 disabled:cursor-not-allowed font-medium nf-transition"
          style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}
          title={needsOptIn && !expandGk ? 'Lower page count or opt in to Expand with general knowledge' : ''}
        >
          <Check className="w-3.5 h-3.5" />
          Approve &amp; Run Pipeline
        </button>
        <button
          onClick={onCancel}
          className="px-3 py-2 rounded-xl font-medium"
          style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)', color: 'var(--nf-ink)' }}
        >
          Cancel
        </button>
      </div>
    </div>
  )
}
