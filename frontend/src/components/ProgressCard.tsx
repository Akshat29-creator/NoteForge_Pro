import React, { useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  FileText,
  Loader2,
  MinusCircle,
  Sparkles,
  XCircle,
} from 'lucide-react'
import type { StageState } from './AgentTimeline'

interface ProgressCardProps {
  stages: StageState[]
  running: boolean
  defaultOpen?: boolean
}

const ORDERED_STAGES = [
  'ANALYZE', 'CLARIFY', 'LENGTH ADVISOR', 'EXTRACT', 'PLAN', 'WRITE',
  'DESIGN', 'ILLUSTRATE', 'VALIDATE', 'VERIFY', 'CRITIQUE', 'REPAIR',
  'POLISH', 'ASSEMBLE', 'RENDER',
]

const STAGE_LABELS: Record<string, string> = {
  ANALYZE: 'Analyze',
  CLARIFY: 'Clarify',
  'LENGTH ADVISOR': 'Advisor',
  EXTRACT: 'Extract',
  PLAN: 'Plan',
  WRITE: 'Write',
  DESIGN: 'Design',
  ILLUSTRATE: 'Illustrate',
  VALIDATE: 'Validate',
  VERIFY: 'Verify',
  CRITIQUE: 'Critique',
  REPAIR: 'Repair',
  POLISH: 'Polish',
  ASSEMBLE: 'Assemble',
  RENDER: 'Render',
}

export const ProgressCard: React.FC<ProgressCardProps> = ({ stages, running, defaultOpen = true }) => {
  const [open, setOpen] = useState(defaultOpen)
  if (stages.length === 0) return null

  const normalizedStages = running
    ? stages
    : stages.map((s) => (s.status === 'running' ? { ...s, status: 'done' as const } : s))
  const byName = new Map(normalizedStages.map((s) => [s.stage, s]))
  const doneCount = ORDERED_STAGES.filter((n) => byName.get(n)?.status === 'done').length
  const totalMs = normalizedStages.reduce((acc, s) => acc + (s.status === 'skipped' ? 0 : s.ms || 0), 0)
  const activeStage = normalizedStages.find((s) => s.status === 'running')

  const fmtStageTime = (ev?: StageState): string => {
    if (!ev) return ''
    if (ev.status === 'skipped') return 'skipped'
    if (ev.status === 'pending') return ''
    const ms = ev.ms ?? 0
    if (ev.status === 'running') return ev.started_at ? `started ${ev.started_at.slice(11, 19)}` : 'running…'
    if (ms <= 0) return '<1ms'
    if (ms < 100) return `${ms}ms`
    return `${(ms / 1000).toFixed(1)}s`
  }

  const fmtWallRange = (ev?: StageState): string | undefined => {
    if (!ev?.started_at) return undefined
    const s = ev.started_at.slice(11, 19)
    return ev.ended_at ? `${s} → ${ev.ended_at.slice(11, 19)}` : `${s}…`
  }

  return (
    <div
      className="rounded-2xl overflow-hidden text-[12px] nf-transition"
      style={{
        background: 'var(--nf-surface)',
        border: '1px solid var(--nf-line)',
        boxShadow: 'var(--nf-shadow-sm)',
      }}
    >
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-full px-3.5 py-2.5 flex items-center justify-between gap-2 text-left"
      >
        <div className="flex items-center gap-2 min-w-0">
          {running ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" style={{ color: 'var(--nf-accent)' }} />
          ) : (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
          )}
          <span className="font-medium truncate">
            {running
              ? `${STAGE_LABELS[activeStage?.stage ?? ''] ?? 'Working'}…`
              : `Completed ${doneCount} stages`}
          </span>
        </div>
        <div className="flex items-center gap-2 shrink-0" style={{ color: 'var(--nf-muted)' }}>
          <span className="font-mono text-[10.5px]">
            {totalMs > 0 ? (totalMs < 100 ? `${totalMs}ms` : `${(totalMs / 1000).toFixed(1)}s`) : ''}
          </span>
          {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        </div>
      </button>

      {open && (
        <div
          className="px-3.5 pb-3 pt-1.5 border-t space-y-1.5"
          style={{ borderColor: 'var(--nf-line)' }}
        >
          {ORDERED_STAGES.map((name) => {
            const ev = byName.get(name)
            const status = ev?.status ?? 'pending'
            return (
              <div key={name} className="flex items-start justify-between gap-2 text-[11.5px]">
                <div className="flex items-start gap-2 min-w-0">
                  {status === 'running' && (
                    <Loader2 className="w-3.5 h-3.5 mt-0.5 animate-spin shrink-0" style={{ color: 'var(--nf-accent)' }} />
                  )}
                  {status === 'done' && <CheckCircle2 className="w-3.5 h-3.5 mt-0.5 text-emerald-600 shrink-0" />}
                  {status === 'skipped' && <MinusCircle className="w-3.5 h-3.5 mt-0.5 opacity-45 shrink-0" />}
                  {status === 'error' && <XCircle className="w-3.5 h-3.5 mt-0.5 text-rose-500 shrink-0" />}
                  {status === 'pending' && (
                    <span
                      className="w-3 h-3 mt-1 rounded-full border shrink-0"
                      style={{ borderColor: 'var(--nf-line)' }}
                    />
                  )}
                  <div className="min-w-0">
                    <span className="font-medium">{STAGE_LABELS[name] ?? name}</span>
                    {ev?.detail && (
                      <span className="ml-1.5" style={{ color: 'var(--nf-muted)' }}>
                        {ev.detail}
                      </span>
                    )}
                  </div>
                </div>
                <span
                  className="font-mono text-[10px] shrink-0 whitespace-nowrap"
                  style={{ color: status === 'skipped' ? 'var(--nf-muted)' : 'var(--nf-ink)', opacity: status === 'skipped' ? 0.65 : 0.78 }}
                  title={fmtWallRange(ev)}
                >
                  {fmtStageTime(ev)}
                  {ev?.started_at && ev?.ended_at && status === 'done' && (
                    <span className="ml-1 opacity-55 hidden sm:inline">
                      ({ev.started_at.slice(11, 19)})
                    </span>
                  )}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

interface DocumentChipCardProps {
  title: string
  modeLabel?: string
  pages?: number | null
  wordCount?: number
  themeName?: string
  swatch?: string[]
  active?: boolean
  loading?: boolean
  onOpen: () => void
  onExportPdf: () => void
}

export const DocumentChipCard: React.FC<DocumentChipCardProps> = ({
  title,
  modeLabel,
  pages,
  wordCount,
  themeName,
  swatch,
  active,
  loading,
  onOpen,
  onExportPdf,
}) => {
  return (
    <div
      className="rounded-2xl p-3 flex items-center gap-3 nf-transition"
      style={{
        background: active ? 'var(--nf-accent-soft)' : 'var(--nf-surface)',
        border: `1px solid ${active ? 'var(--nf-accent)' : 'var(--nf-line)'}`,
        boxShadow: 'var(--nf-shadow-sm)',
      }}
    >
      <div
        className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
        style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}
      >
        <FileText className="w-4 h-4" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-[13px] font-semibold truncate flex items-center gap-1.5">
          <span className="truncate">{title || 'Study Notes'}</span>
          {active && (
            <span
              className="text-[9.5px] font-semibold px-1.5 py-0.5 rounded-full shrink-0"
              style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink)' }}
            >
              Viewing
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5 text-[11px] truncate" style={{ color: 'var(--nf-muted)' }}>
          {modeLabel && <span>{modeLabel}</span>}
          {pages ? <span>· {pages} pages</span> : wordCount ? <span>· {wordCount.toLocaleString()} words</span> : null}
          {themeName && (
            <span className="inline-flex items-center gap-1">
              ·
              {swatch && swatch.length > 0 && (
                <span className="inline-flex -space-x-0.5">
                  {swatch.slice(0, 3).map((c, idx) => (
                    <span
                      key={idx}
                      className="w-2.5 h-2.5 rounded-full border border-white/60"
                      style={{ background: c }}
                    />
                  ))}
                </span>
              )}
              <span>{themeName}</span>
            </span>
          )}
        </div>
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        <button
          onClick={onOpen}
          disabled={loading}
          className="px-2.5 py-1.5 rounded-lg text-[11.5px] font-medium inline-flex items-center gap-1 nf-transition hover:opacity-85 disabled:opacity-50"
          style={{
            background: 'var(--nf-surface-2)',
            border: '1px solid var(--nf-line)',
            color: 'var(--nf-ink)',
          }}
        >
          {loading ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
          Open
        </button>
        <button
          onClick={onExportPdf}
          disabled={loading}
          className="px-2.5 py-1.5 rounded-lg text-[11.5px] font-medium inline-flex items-center gap-1 nf-transition hover:opacity-90 disabled:opacity-50"
          style={{
            background: 'var(--nf-accent)',
            color: 'var(--nf-accent-ink)',
          }}
        >
          <Download className="w-3 h-3" />
          Export
        </button>
      </div>
    </div>
  )
}
