import React from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  MinusCircle,
  ShieldAlert,
  Sparkles,
  Wrench,
} from 'lucide-react'

export interface StageState {
  stage: string
  status: 'pending' | 'running' | 'done' | 'skipped' | 'error'
  ms?: number
  started_at?: string | null
  ended_at?: string | null
  detail?: string
}

export interface VerifyReport {
  sandbox_label: string
  python_checks: Array<{
    snippet_index: number
    preview_line: string
    status: string
    verified: boolean
    stdout: string
    stderr: string
    elapsed_ms: number
  }>
  complexity_warnings: Array<{ section: string; message: string }>
  formula_issues: Array<{ section: string; undefined_symbols: string[]; message: string }>
  provenance: { coverage_pct: number; linked_claims: number; flagged_claims: Array<{ excerpt: string }> }
}

interface AgentTimelineProps {
  stages: StageState[]
  verify: VerifyReport | null
  targetSummary: string | null
  busyVerify: boolean
  busyPolish: boolean
  onVerifyNow: () => void
  onPolishNow: () => void
}

export const AgentTimeline: React.FC<AgentTimelineProps> = ({
  stages,
  verify,
  targetSummary,
  busyVerify,
  busyPolish,
  onVerifyNow,
  onPolishNow,
}) => {
  return (
    <div className="space-y-3 text-xs">
      {/* Page count badge */}
      {targetSummary && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/35 px-2.5 py-2 text-[11px] font-bold text-emerald-300 text-center">
          {targetSummary}
        </div>
      )}

      {/* Quick Actions */}
      <div className="grid grid-cols-2 gap-1.5">
        <button
          disabled={busyVerify}
          onClick={onVerifyNow}
          className="inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-indigo-600/80 hover:bg-indigo-600 text-white text-[10.5px] font-semibold disabled:opacity-50"
        >
          {busyVerify ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
          Verify Now
        </button>
        <button
          disabled={busyPolish}
          onClick={onPolishNow}
          className="inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-ink-800 hover:bg-ink-700 border border-ink-600 text-slate-200 text-[10.5px] font-semibold disabled:opacity-50"
        >
          {busyPolish ? <Loader2 className="w-3 h-3 animate-spin" /> : <Wrench className="w-3 h-3" />}
          Polish Doc
        </button>
      </div>

      {/* Stage Timeline */}
      <div className="space-y-1.5">
        {stages.map((s) => {
          const icon =
            s.status === 'done' ? (
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            ) : s.status === 'running' ? (
              <Loader2 className="w-3.5 h-3.5 text-indigo-400 animate-spin shrink-0" />
            ) : s.status === 'skipped' ? (
              <MinusCircle className="w-3.5 h-3.5 text-slate-500 shrink-0" />
            ) : s.status === 'error' ? (
              <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
            ) : (
              <Circle className="w-3.5 h-3.5 text-slate-600 shrink-0" />
            )

          return (
            <div
              key={s.stage}
              className={`rounded-lg border px-2.5 py-1.5 flex items-start gap-2 ${
                s.status === 'running'
                  ? 'border-indigo-500/60 bg-indigo-500/10'
                  : s.status === 'done'
                    ? 'border-emerald-500/30 bg-ink-850'
                    : 'border-ink-700/60 bg-ink-900/40 opacity-75'
              }`}
            >
              <div className="mt-0.5">{icon}</div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-[10.5px] text-slate-200">{s.stage}</span>
                  {s.ms !== undefined && s.ms > 0 && (
                    <span className="font-mono text-[9.5px] text-slate-400">{s.ms}ms</span>
                  )}
                </div>
                {s.detail && (
                  <div className="text-[10px] text-slate-400 truncate" title={s.detail}>
                    {s.detail}
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Verification Report */}
      {verify && (
        <div className="space-y-2 pt-2 border-t border-ink-700/70">
          <div className="rounded-lg border border-amber-500/40 bg-amber-950/25 px-2.5 py-1.5 flex items-center gap-1.5 text-[10px] text-amber-200">
            <ShieldAlert className="w-3.5 h-3.5 shrink-0 text-amber-400" />
            <span>Python: <strong>{verify.sandbox_label}</strong></span>
          </div>

          {verify.python_checks.length > 0 && (
            <div className="space-y-1">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Python Snippets ({verify.python_checks.length})
              </div>
              {verify.python_checks.map((pc) => (
                <div
                  key={pc.snippet_index}
                  className="rounded-lg border border-ink-700 bg-ink-950 p-2 text-[10px] space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-slate-300 truncate">
                      #{pc.snippet_index}: {pc.preview_line}
                    </span>
                    <span
                      className={`px-1.5 py-0 rounded-full font-bold uppercase text-[8.5px] shrink-0 ${
                        pc.verified
                          ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                          : 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                      }`}
                    >
                      {pc.status}
                    </span>
                  </div>
                  {pc.stderr && <div className="text-rose-300 font-mono break-words">{pc.stderr}</div>}
                  {pc.stdout && <div className="text-emerald-300/80 font-mono truncate">out: {pc.stdout}</div>}
                </div>
              ))}
            </div>
          )}

          {verify.complexity_warnings.length > 0 && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-2 text-[10px] text-amber-200 space-y-1">
              <div className="font-bold">Complexity Sanity Check</div>
              {verify.complexity_warnings.map((w, i) => (
                <div key={i}>• <strong>{w.section}:</strong> {w.message}</div>
              ))}
            </div>
          )}

          {verify.formula_issues.length > 0 && (
            <div className="rounded-lg border border-sky-500/40 bg-sky-950/30 p-2 text-[10px] text-sky-200 space-y-1">
              <div className="font-bold">Formula Symbol Check</div>
              {verify.formula_issues.map((f, i) => (
                <div key={i}>• <strong>{f.section}:</strong> {f.message}</div>
              ))}
            </div>
          )}

          <div className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-ink-850 border border-ink-700 text-[10.5px]">
            <span className="text-slate-400">Source Provenance</span>
            <span className="font-mono font-bold text-indigo-300">
              {verify.provenance.coverage_pct}% linked
            </span>
          </div>
        </div>
      )}
    </div>
  )
}
