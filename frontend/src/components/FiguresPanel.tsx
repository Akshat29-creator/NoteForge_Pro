import React, { useEffect, useState } from 'react'
import {
  Check,
  CheckCircle2,
  Image as ImageIcon,
  Lock,
  Minus,
  Plus,
  RefreshCw,
  Trash2,
  Unlock,
  Upload,
  XCircle,
} from 'lucide-react'

export interface ImageCandidate {
  id: string
  slot_id: string
  candidate_idx: number
  filename: string
  seed: number
  checkpoint: string
  workflow_hash: string
  cache_key: string
  decision: string
  checks: {
    passed?: boolean
    score?: number
    checks?: Record<string, { pass: boolean; [k: string]: unknown }>
  }
  vision?: { checked?: boolean; pass?: boolean; has_text_or_logo?: boolean; depicts_concept?: boolean }
}

export interface ImageLedgerSlot {
  slot_id: string
  section_title: string
  purpose: string
  concept: string
  prompt: string
  style_lock: string
  checkpoint: string
  workflow_hash: string
  aspect_ratio: string
  size_pct: number
  align: string
  caption: string
  locked: boolean
  decision: string
  selected_candidate_id: string | null
  selected_filename: string
  candidates: ImageCandidate[]
}

interface FiguresPanelProps {
  projectId: string
  sectionTitles?: string[]
  onMarkdownChange: (newMd: string) => void
  onNotify?: (msg: string) => void
}

export const FiguresPanel: React.FC<FiguresPanelProps> = ({
  projectId,
  sectionTitles = [],
  onMarkdownChange,
  onNotify,
}) => {
  const [slots, setSlots] = useState<ImageLedgerSlot[]>([])
  const [loading, setLoading] = useState(false)
  const [busySlot, setBusySlot] = useState<string | null>(null)

  const loadLedger = async () => {
    if (!projectId) return
    setLoading(true)
    try {
      const r = await fetch(`/api/images/ledger/${projectId}`)
      if (r.ok) {
        const d = await r.json()
        setSlots(d.slots || [])
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadLedger()
  }, [projectId])

  const act = async (slotId: string, action: string, extra: Record<string, unknown> = {}) => {
    setBusySlot(slotId)
    try {
      const r = await fetch(`/api/images/slot/${encodeURIComponent(slotId)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_id: projectId, action, ...extra }),
      })
      const d = await r.json()
      if (!r.ok) {
        onNotify?.(d.detail || `Action '${action}' failed`)
        return
      }
      if (Array.isArray(d.slots)) setSlots(d.slots)
      if (typeof d.markdown === 'string') onMarkdownChange(d.markdown)
      onNotify?.(`Updated figure (${action})`)
    } finally {
      setBusySlot(null)
    }
  }

  const handleReplace = async (slotId: string, file: File) => {
    setBusySlot(slotId)
    try {
      const fd = new FormData()
      fd.append('project_id', projectId)
      fd.append('file', file)
      const r = await fetch(`/api/images/slot/${encodeURIComponent(slotId)}/replace`, { method: 'POST', body: fd })
      const d = await r.json()
      if (!r.ok) {
        onNotify?.(d.detail || 'Replace failed')
        return
      }
      if (Array.isArray(d.slots)) setSlots(d.slots)
      if (typeof d.markdown === 'string') onMarkdownChange(d.markdown)
      onNotify?.('Replaced with uploaded image (locked)')
    } finally {
      setBusySlot(null)
    }
  }

  if (loading && slots.length === 0) {
    return <div className="p-4 text-[12px]" style={{ color: 'var(--nf-muted)' }}>Loading image ledger…</div>
  }

  if (slots.length === 0) {
    return (
      <div className="p-6 text-center space-y-2 text-[12.5px]" style={{ color: 'var(--nf-muted)' }}>
        <ImageIcon className="w-6 h-6 mx-auto opacity-45" />
        <p className="font-medium" style={{ color: 'var(--nf-ink)' }}>No AI illustrations in this document</p>
        <p className="text-[11.5px]">Technical diagrams use Mermaid or SVG. AI images are generated only for covers or concrete analogies when allowed by Image Policy.</p>
      </div>
    )
  }

  return (
    <div className="p-4 space-y-4 overflow-y-auto h-full text-[12px]">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-[13px]">Figures Ledger ({slots.length})</h3>
        <button onClick={loadLedger} className="text-[11px] hover:underline" style={{ color: 'var(--nf-accent)' }}>
          Refresh
        </button>
      </div>
      {slots.map((slot) => (
        <div
          key={slot.slot_id}
          className="rounded-xl p-3 space-y-2.5"
          style={{ background: 'var(--nf-surface)', border: '1px solid var(--nf-line)' }}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="font-semibold truncate">{slot.section_title}</span>
                <span
                  className="px-1.5 py-0.5 rounded text-[10px] font-mono"
                  style={{ background: 'var(--nf-surface-2)', color: 'var(--nf-muted)' }}
                >
                  {slot.purpose}
                </span>
                <span
                  className="px-1.5 py-0.5 rounded text-[10px] font-mono"
                  style={{ background: 'var(--nf-surface-2)', color: slot.decision === 'dropped' ? '#DC2626' : '#059669' }}
                >
                  {slot.decision}
                </span>
                {slot.locked && (
                  <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-500/15 text-amber-600">
                    <Lock className="w-2.5 h-2.5" /> locked
                  </span>
                )}
              </div>
              <p className="text-[11px] mt-1" style={{ color: 'var(--nf-muted)' }}>{slot.concept}</p>
            </div>
            <span className="font-mono text-[10px] shrink-0" style={{ color: 'var(--nf-muted)' }}>
              {slot.size_pct}% · {slot.aspect_ratio}
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            {slot.candidates.map((c) => {
              const isSelected = c.id === slot.selected_candidate_id || c.decision === 'selected' || c.decision === 'locked'
              const chk = c.checks?.checks || {}
              return (
                <div
                  key={c.id}
                  className="rounded-lg p-2 space-y-1.5"
                  style={{
                    background: 'var(--nf-bg)',
                    border: `1.5px solid ${isSelected ? 'var(--nf-accent)' : 'var(--nf-line)'}`,
                  }}
                >
                  <img
                    src={`/api/images/candidate/${encodeURIComponent(c.id)}/file?project_id=${encodeURIComponent(projectId)}`}
                    alt={`Candidate ${c.candidate_idx + 1}`}
                    className="w-full h-24 object-contain rounded bg-black/5"
                  />
                  <div className="flex items-center justify-between text-[10px] font-mono" style={{ color: 'var(--nf-muted)' }}>
                    <span>#{c.candidate_idx + 1} · seed {c.seed}</span>
                    <span>score {c.checks?.score ?? 0}</span>
                  </div>
                  <div className="flex flex-wrap gap-1 text-[9.5px]">
                    {Object.entries(chk).map(([k, v]) => (
                      <span
                        key={k}
                        className="inline-flex items-center gap-0.5 px-1 py-0.5 rounded"
                        style={{
                          background: v?.pass ? 'rgba(16,185,129,0.12)' : 'rgba(239,68,68,0.12)',
                          color: v?.pass ? '#059669' : '#DC2626',
                        }}
                      >
                        {v?.pass ? <CheckCircle2 className="w-2.5 h-2.5" /> : <XCircle className="w-2.5 h-2.5" />}
                        {k.replace('_', ' ')}
                      </span>
                    ))}
                  </div>
                  {c.vision?.checked && (
                    <div className="text-[9.5px]" style={{ color: 'var(--nf-muted)' }}>
                      Vision (weak): {c.vision.has_text_or_logo ? 'text?' : 'clean'} · {c.vision.depicts_concept ? 'matches' : 'weak match'}
                    </div>
                  )}
                  <button
                    disabled={busySlot === slot.slot_id || isSelected}
                    onClick={() => act(slot.slot_id, 'accept', { candidate_id: c.id })}
                    className="w-full py-1 rounded text-[10.5px] font-medium disabled:opacity-50"
                    style={
                      isSelected
                        ? { background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }
                        : { background: 'var(--nf-surface)', border: '1px solid var(--nf-line)' }
                    }
                  >
                    {isSelected ? <span className="inline-flex items-center gap-1"><Check className="w-3 h-3" /> Selected</span> : 'Accept'}
                  </button>
                </div>
              )
            })}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t" style={{ borderColor: 'var(--nf-line)' }}>
            <button
              disabled={busySlot === slot.slot_id || slot.locked}
              onClick={() => act(slot.slot_id, 'regenerate')}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border disabled:opacity-45"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
            >
              <RefreshCw className="w-3 h-3" /> Regenerate
            </button>
            <label
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border cursor-pointer"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
            >
              <Upload className="w-3 h-3" /> Replace
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) handleReplace(slot.slot_id, f)
                }}
              />
            </label>
            <button
              disabled={busySlot === slot.slot_id}
              onClick={() => act(slot.slot_id, 'resize', { delta_pct: -5 })}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
              title="Make smaller (min 50%)"
            >
              <Minus className="w-3 h-3" /> Smaller
            </button>
            <button
              disabled={busySlot === slot.slot_id}
              onClick={() => act(slot.slot_id, 'resize', { delta_pct: 5 })}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
              title="Make larger (max 65%)"
            >
              <Plus className="w-3 h-3" /> Larger
            </button>
            {sectionTitles.length > 1 && (
              <select
                value={slot.section_title}
                disabled={busySlot === slot.slot_id}
                onChange={(e) => act(slot.slot_id, 'move', { section_title: e.target.value })}
                className="px-2 py-1 rounded text-[11px] border"
                style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
              >
                {sectionTitles.map((st) => (
                  <option key={st} value={st}>Move: {st.slice(0, 26)}</option>
                ))}
              </select>
            )}
            <button
              disabled={busySlot === slot.slot_id}
              onClick={() => act(slot.slot_id, slot.locked ? 'unlock' : 'lock')}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
            >
              {slot.locked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
              {slot.locked ? 'Unlock' : 'Lock'}
            </button>
            <button
              disabled={busySlot === slot.slot_id}
              onClick={() => act(slot.slot_id, 'remove')}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] border text-rose-600 ml-auto"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
            >
              <Trash2 className="w-3 h-3" /> Remove
            </button>
          </div>
          <details className="text-[10px] font-mono" style={{ color: 'var(--nf-muted)' }}>
            <summary className="cursor-pointer">Prompt &amp; workflow metadata</summary>
            <div className="pt-1 space-y-0.5 break-all">
              <div><strong>Checkpoint:</strong> {slot.checkpoint}</div>
              <div><strong>Workflow hash:</strong> {slot.workflow_hash}</div>
              <div><strong>Prompt:</strong> {slot.prompt}</div>
            </div>
          </details>
        </div>
      ))}
    </div>
  )
}
