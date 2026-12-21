import React, { useCallback, useEffect, useState } from 'react'
import { AlertCircle, AlertTriangle, Check, EyeOff, Info, RefreshCw, ShieldCheck } from 'lucide-react'

interface RuleFinding {
  rule_id: string
  category: string
  severity: 'error' | 'warn' | 'info'
  scope: string
  location: string
  message: string
  excerpt: string
  auto_fix: string
  fix_applied: string
  suggested_fix: string
  status: 'open' | 'fixed' | 'accepted' | 'ignored'
}

interface QualityReportData {
  stage: string
  findings: RuleFinding[]
  applied_fixes: string[]
  error_count: number
  warn_count: number
  info_count: number
  export_blocked: boolean
  rule_count: number
}

interface QualityReportPanelProps {
  markdown: string
  onApplyFixes?: (fixedMd: string) => void
}

export const QualityReportPanel: React.FC<QualityReportPanelProps> = ({ markdown, onApplyFixes }) => {
  const [report, setReport] = useState<QualityReportData | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const runCheck = useCallback(async (autoFix = false) => {
    setLoading(true)
    setErr(null)
    try {
      const r = await fetch('/api/rules/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ markdown, auto_fix: autoFix }),
      })
      if (!r.ok) {
        throw new Error(`HTTP ${r.status}`)
      }
      const data = await r.json()
      setReport(data)
      if (autoFix && onApplyFixes && typeof data.markdown === 'string' && data.markdown !== markdown) {
        onApplyFixes(data.markdown)
      }
    } catch (e) {
      setErr(String(e))
    } finally {
      setLoading(false)
    }
  }, [markdown, onApplyFixes])

  useEffect(() => {
    if (markdown.trim()) {
      void runCheck(false)
    }
  }, [markdown, runCheck])

  const setAction = async (f: RuleFinding, action: 'accepted' | 'ignored') => {
    setErr(null)
    const r = await fetch('/api/rules/finding-action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ rule_id: f.rule_id, location: f.location, action }),
    })
    if (!r.ok) {
      const d = await r.json().catch(() => ({}))
      setErr(d.detail || `Could not update finding (${r.status}).`)
      return
    }
    void runCheck(false)
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b" style={{ borderColor: 'var(--nf-line)' }}>
        <div>
          <h3 className="text-sm font-semibold" style={{ color: 'var(--nf-ink)' }}>
            Quality report
          </h3>
          <p className="text-xs" style={{ color: 'var(--nf-muted)' }}>
            {report
              ? `${report.rule_count} rules · ${report.error_count} error · ${report.warn_count} warn · ${report.info_count} info`
              : 'Checks content, summary, style, math/code, structure, layout, and images.'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void runCheck(true)}
            disabled={loading}
            className="px-2.5 py-1.5 rounded-lg text-xs font-medium border nf-transition"
            style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-ink)', background: 'var(--nf-surface)' }}
          >
            Auto-fix safe issues
          </button>
          <button
            onClick={() => void runCheck(false)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium nf-transition"
            style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Re-check
          </button>
        </div>
      </div>

      {err && (
        <div className="text-xs px-3 py-2 rounded-lg border border-red-500/30 bg-red-500/10 text-red-600">
          {err}
        </div>
      )}

      {report?.export_blocked && (
        <div className="text-xs px-3 py-2 rounded-lg border border-red-500/30 bg-red-500/10 text-red-600">
          Export is blocked until error-severity findings are resolved.
        </div>
      )}

      {report && report.applied_fixes.length > 0 && (
        <div className="text-xs px-3 py-2 rounded-lg border" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface-2)', color: 'var(--nf-ink)' }}>
          <div className="font-semibold mb-1">Fixes applied ({report.applied_fixes.length})</div>
          <ul className="list-disc pl-4 space-y-0.5">
            {report.applied_fixes.map((fx, i) => (
              <li key={i}>{fx}</li>
            ))}
          </ul>
        </div>
      )}

      {report && report.findings.length === 0 ? (
        <div className="flex items-center gap-2 text-sm py-8 justify-center" style={{ color: 'var(--nf-muted)' }}>
          <ShieldCheck className="w-4 h-4 text-emerald-600" />
          No rule findings for the current document.
        </div>
      ) : (
        <div className="space-y-2">
          {(report?.findings ?? []).map((f, idx) => {
            const Icon = f.severity === 'error' ? AlertCircle : f.severity === 'warn' ? AlertTriangle : Info
            const sevColor =
              f.severity === 'error' ? 'text-red-600' : f.severity === 'warn' ? 'text-amber-600' : 'text-sky-600'
            return (
              <div
                key={`${f.rule_id}-${idx}`}
                className="p-3 rounded-xl border text-xs space-y-1.5"
                style={{
                  borderColor: 'var(--nf-line)',
                  background: 'var(--nf-surface)',
                  opacity: f.status === 'ignored' ? 0.55 : 1,
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Icon className={`w-3.5 h-3.5 shrink-0 ${sevColor}`} />
                    <span className="font-mono font-semibold" style={{ color: 'var(--nf-ink)' }}>
                      {f.rule_id}
                    </span>
                    <span className="uppercase text-[10px] tracking-wide px-1.5 py-0.5 rounded bg-black/5" style={{ color: 'var(--nf-muted)' }}>
                      {f.category}
                    </span>
                    <span className="text-[11px]" style={{ color: 'var(--nf-muted)' }}>
                      {f.location}
                    </span>
                  </div>
                  <div className="flex items-center gap-1">
                    {f.severity !== 'error' && (
                      <>
                        <button
                          onClick={() => void setAction(f, 'accepted')}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded border nf-transition"
                          style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
                          title="Accept finding"
                        >
                          <Check className="w-3 h-3" /> Accept
                        </button>
                        <button
                          onClick={() => void setAction(f, 'ignored')}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded border nf-transition"
                          style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}
                          title="Ignore warn/info finding"
                        >
                          <EyeOff className="w-3 h-3" /> Ignore
                        </button>
                      </>
                    )}
                  </div>
                </div>
                <p style={{ color: 'var(--nf-ink)' }}>{f.message}</p>
                {f.suggested_fix && (
                  <p className="text-[11px]" style={{ color: 'var(--nf-muted)' }}>
                    Suggested fix: {f.suggested_fix}
                  </p>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
