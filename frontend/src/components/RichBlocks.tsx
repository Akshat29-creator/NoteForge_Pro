import React, { useEffect, useMemo, useRef, useState } from 'react'
import katex from 'katex'
import mermaid from 'mermaid'
import Chart from 'chart.js/auto'
import hljs from 'highlight.js'
import { AlertTriangle, Check, Copy, Loader2, RefreshCw, Sparkles } from 'lucide-react'
import { sanitizeMermaid } from '../utils/mermaidSanitize'

function detectMermaidLabel(src: string): string {
  const low = src.trim().toLowerCase()
  if (low.startsWith('sequencediagram')) return 'SEQUENCE DIAGRAM'
  if (low.startsWith('classdiagram')) return 'CLASS DIAGRAM'
  if (low.startsWith('erdiagram')) return 'ER DIAGRAM'
  if (low.startsWith('statediagram')) return 'STATE DIAGRAM'
  if (low.startsWith('mindmap')) return 'MIND MAP'
  if (low.startsWith('timeline')) return 'TIMELINE'
  if (low.includes('subgraph')) return 'ARCHITECTURE'
  return 'FLOWCHART'
}

function initMermaidWithTheme(dark: boolean, accent = '#C2532D', accent2 = '#3E6B5A', surface = '#F3F0E8', ink = '#1F1E1D', border = '#E8E4DA', bg = '#FFFFFF') {
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'strict',
    theme: 'base',
    themeVariables: {
      background: bg,
      primaryColor: surface,
      primaryTextColor: ink,
      primaryBorderColor: accent,
      secondaryColor: dark ? '#162038' : '#FFFFFF',
      secondaryTextColor: ink,
      secondaryBorderColor: accent2,
      tertiaryColor: surface,
      tertiaryTextColor: ink,
      tertiaryBorderColor: border,
      lineColor: accent,
      textColor: ink,
      clusterBkg: dark ? '#131C31' : '#FAF9F5',
      clusterBorder: border,
      edgeLabelBackground: dark ? '#162038' : '#FFFFFF',
      actorBkg: surface,
      actorBorder: accent,
      actorTextColor: ink,
      signalColor: accent,
      noteBkgColor: surface,
      noteTextColor: ink,
      noteBorderColor: accent2,
      fontFamily: "'Inter', 'Noto Sans Devanagari', sans-serif",
      fontSize: '13px',
    },
    flowchart: { curve: 'basis', nodeSpacing: 44, rankSpacing: 52, padding: 14, useMaxWidth: true },
    sequence: { actorMargin: 44, messageMargin: 32, mirrorActors: false, useMaxWidth: true },
    er: { useMaxWidth: true },
    class: { useMaxWidth: true },
  })
}

export const BlockSkeleton: React.FC<{ label: string }> = ({ label }) => (
  <div className="my-3 rounded-xl border border-slate-200 bg-slate-50 p-4 animate-pulse">
    <div className="flex items-center gap-2 text-xs font-medium text-slate-400 mb-2">
      <Loader2 className="w-3.5 h-3.5 animate-spin text-indigo-400" />
      <span>Rendering {label}…</span>
    </div>
    <div className="h-3 bg-slate-200 rounded w-3/4 mb-2" />
    <div className="h-3 bg-slate-200 rounded w-1/2" />
  </div>
)

export const KatexMath: React.FC<{ latex: string; display?: boolean }> = ({
  latex,
  display = false,
}) => {
  const html = useMemo(() => {
    try {
      return katex.renderToString(latex, {
        displayMode: display,
        throwOnError: false,
        strict: false,
      })
    } catch {
      return latex
    }
  }, [latex, display])

  if (display) {
    return (
      <div
        className="my-3 px-4 py-3 rounded-xl bg-slate-50 border border-slate-200 text-center overflow-x-auto"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    )
  }
  return <span dangerouslySetInnerHTML={{ __html: html }} />
}

export const MermaidBlock: React.FC<{
  code: string
  closed: boolean
  streaming: boolean
  onAutoFixCode?: (oldCode: string, newCodeOrFallback: string, isFallback: boolean) => void
}> = ({ code, closed, streaming, onAutoFixCode }) => {
  const [svg, setSvg] = useState('')
  const [err, setErr] = useState('')
  const [fixing, setFixing] = useState(false)
  const [copiedSrc, setCopiedSrc] = useState(false)
  const [fallbackMd, setFallbackMd] = useState<string | null>(null)
  const idRef = useRef(`mmd_${Math.random().toString(36).slice(2, 10)}`)
  const counterRef = useRef(0)

  useEffect(() => {
    if (!closed) return
    let alive = true
    const cs = getComputedStyle(document.querySelector('[data-doc-dark]') ?? document.documentElement)
    const isDark = Boolean(document.querySelector('[data-doc-dark="true"]'))
    const accent = cs.getPropertyValue('--doc-accent').trim() || '#C2532D'
    const accent2 = cs.getPropertyValue('--doc-accent2').trim() || '#3E6B5A'
    const surface = cs.getPropertyValue('--doc-surface').trim() || '#F3F0E8'
    const ink = cs.getPropertyValue('--doc-ink').trim() || '#1F1E1D'
    const border = cs.getPropertyValue('--doc-border').trim() || '#E8E4DA'
    const bg = cs.getPropertyValue('--doc-bg').trim() || '#FFFFFF'
    initMermaidWithTheme(isDark, accent, accent2, surface, ink, border, bg)
    const cleanCode = sanitizeMermaid(code.trim())
    ;(async () => {
      try {
        await mermaid.parse(cleanCode)
        counterRef.current += 1
        const rendered = await mermaid.render(`${idRef.current}_${counterRef.current}`, cleanCode)
        if (alive) {
          setSvg(rendered.svg)
          setErr('')
          setFallbackMd(null)
        }
      } catch (e) {
        if (alive) {
          setSvg('')
          setErr(String((e as Error)?.message || e))
        }
      }
    })()
    return () => {
      alive = false
    }
  }, [code, closed])

  if (!closed && streaming) {
    return <BlockSkeleton label="Mermaid diagram" />
  }

  const handleValidateFix = async () => {
    setFixing(true)
    try {
      const isDarkNow = Boolean(document.querySelector('[data-doc-dark="true"]'))
      const res = await fetch('/api/render/mermaid-validate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: sanitizeMermaid(code), auto_fix: true, dark_theme: isDarkNow }),
      })
      const data = await res.json()
      if (data.ok && data.svg) {
        setSvg(data.svg)
        setErr('')
        if (data.code && data.code !== code) {
          onAutoFixCode?.(code, data.code, false)
        }
      } else if (data.fallback_md) {
        setFallbackMd(data.fallback_md)
        onAutoFixCode?.(code, data.fallback_md, true)
      }
    } finally {
      setFixing(false)
    }
  }

  if (fallbackMd) {
    return (
      <div className="my-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
        <div className="font-bold text-[10px] uppercase tracking-wider mb-1 text-amber-700">
          Diagram Fallback (Bullet List)
        </div>
        <pre className="whitespace-pre-wrap font-sans text-xs">{fallbackMd}</pre>
      </div>
    )
  }

  if (err) {
    return (
      <div className="my-3 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs space-y-2">
        <div className="flex items-start justify-between gap-2 text-rose-800">
          <div className="flex items-start gap-1.5 font-semibold">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
            <span>Mermaid syntax error: {err.slice(0, 180)}</span>
          </div>
          <button
            onClick={() => void handleValidateFix()}
            disabled={fixing}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-600 hover:bg-rose-500 text-white text-[10.5px] font-medium shrink-0 disabled:opacity-50"
          >
            {fixing ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
            Auto-Fix (2 retries)
          </button>
        </div>
        <pre className="text-[10.5px] font-mono bg-white border border-rose-200 rounded p-2 overflow-x-auto text-slate-700">
          {code}
        </pre>
      </div>
    )
  }

  if (!svg) return <BlockSkeleton label="Mermaid diagram" />

  const kindLabel = detectMermaidLabel(code)

  return (
    <div
      className="my-4 rounded-2xl overflow-hidden shadow-sm"
      style={{
        border: '1.5px solid var(--doc-border, #DDD4C4)',
        background: 'var(--doc-bg, #FFFFFF)',
      }}
    >
      <div
        className="px-3.5 py-2 flex items-center justify-between border-b"
        style={{
          borderColor: 'var(--doc-border, #DDD4C4)',
          background: 'var(--doc-surface, #F3F0E8)',
        }}
      >
        <span
          className="px-2 py-0.5 rounded-full text-[9.5px] font-bold tracking-wider text-white"
          style={{ background: 'var(--doc-accent, #C2532D)' }}
        >
          {kindLabel}
        </span>
        <button
          onClick={() => {
            navigator.clipboard?.writeText(code)
            setCopiedSrc(true)
            window.setTimeout(() => setCopiedSrc(false), 1200)
          }}
          className="inline-flex items-center gap-1 text-[10.5px] font-medium px-2 py-0.5 rounded-md hover:bg-black/5"
          style={{ color: 'var(--doc-muted, #6B675F)' }}
          title="Copy Mermaid source"
        >
          {copiedSrc ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
          {copiedSrc ? 'Copied' : 'Source'}
        </button>
      </div>
      <div
        className="p-4 overflow-x-auto w-full flex justify-center [&>svg]:w-full [&>svg]:max-w-[680px] [&>svg]:h-auto"
        dangerouslySetInnerHTML={{ __html: svg }}
      />
    </div>
  )
}

export const ChartBlock: React.FC<{ jsonSpec: string; closed: boolean; streaming: boolean }> = ({
  jsonSpec,
  closed,
  streaming,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const chartRef = useRef<Chart | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!closed || !canvasRef.current) return
    chartRef.current?.destroy()
    try {
      const cfg = JSON.parse(jsonSpec)
      const palette = ['#4f46e5', '#0891b2', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6', '#ea580c']
      const datasets = (cfg.datasets || []).map((ds: Record<string, unknown>, i: number) => ({
        ...ds,
        backgroundColor:
          ds.backgroundColor ||
          (cfg.type === 'pie' || cfg.type === 'doughnut' ? palette : palette[i % palette.length]),
        borderColor: ds.borderColor || palette[i % palette.length],
        borderWidth: ds.borderWidth ?? 2,
      }))
      chartRef.current = new Chart(canvasRef.current, {
        type: cfg.type || 'bar',
        data: { labels: cfg.labels || [], datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            title: cfg.title ? { display: true, text: String(cfg.title) } : undefined,
          },
        },
      })
      setErr('')
    } catch (e) {
      setErr(String((e as Error)?.message || e))
    }
    return () => {
      chartRef.current?.destroy()
    }
  }, [jsonSpec, closed])

  if (!closed && streaming) return <BlockSkeleton label="Chart.js visual" />
  if (err) {
    return (
      <div className="my-3 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800">
        Invalid chart JSON: {err}
      </div>
    )
  }
  return (
    <div className="my-3 rounded-xl border border-slate-200 bg-white p-3 h-[240px]">
      <canvas ref={canvasRef} />
    </div>
  )
}

export const SvgDsBlock: React.FC<{ spec: string; closed: boolean; streaming: boolean }> = ({
  spec,
  closed,
  streaming,
}) => {
  const [svg, setSvg] = useState('')
  useEffect(() => {
    if (!closed) return
    let alive = true
    fetch('/api/render/svg-ds', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spec }),
    })
      .then((r) => r.json())
      .then((d) => {
        if (alive && d.svg) setSvg(d.svg)
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [spec, closed])

  if (!closed && streaming) return <BlockSkeleton label="data structure diagram" />
  if (!svg) return <BlockSkeleton label="SVG diagram" />
  return (
    <div
      className="my-3 text-center overflow-x-auto"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  )
}

function parseHlLines(spec: string): Set<number> {
  const out = new Set<number>()
  for (const part of spec.split(',')) {
    const t = part.trim()
    if (t.includes('-')) {
      const [a, b] = t.split('-').map((x) => parseInt(x.trim(), 10))
      if (!Number.isNaN(a) && !Number.isNaN(b)) {
        for (let i = a; i <= b; i++) out.add(i)
      }
    } else {
      const n = parseInt(t, 10)
      if (!Number.isNaN(n)) out.add(n)
    }
  }
  return out
}

export const HighlightCodeBlock: React.FC<{
  langHeader: string
  code: string
  closed: boolean
  streaming: boolean
  codeTheme: 'dark' | 'light'
}> = ({ langHeader, code, closed, streaming, codeTheme }) => {
  const [copied, setCopied] = useState(false)

  const { lang, hlSet } = useMemo(() => {
    let clean = langHeader.trim()
    let hl = new Set<number>()
    const m = clean.match(/(?:hl|key-lines)=["']?([0-9,\s-]+)["']?/)
    if (m) {
      hl = parseHlLines(m[1])
      clean = clean.replace(m[0], '').trim()
    }
    const bm = clean.match(/\{(?:hl:)?([0-9,\s-]+)\}/)
    if (bm) {
      hl = parseHlLines(bm[1])
      clean = clean.replace(bm[0], '').trim()
    }
    return { lang: (clean.split(/\s+/)[0] || 'plaintext').toLowerCase(), hlSet: hl }
  }, [langHeader])

  const highlightedLines = useMemo(() => {
    try {
      const validLang = hljs.getLanguage(lang) ? lang : 'plaintext'
      const res = hljs.highlight(code, { language: validLang }).value
      return res.split('\n')
    } catch {
      return code.split('\n').map((l) => l.replace(/&/g, '&amp;').replace(/</g, '&lt;'))
    }
  }, [code, lang])

  const isDark = codeTheme === 'dark'

  return (
    <div
      className={`my-3 rounded-[10px] overflow-hidden border ${
        isDark ? 'border-slate-700 bg-[#0f172a] text-slate-100' : 'border-slate-300 bg-slate-50 text-slate-800'
      }`}
    >
      <div
        className={`flex items-center justify-between px-3 py-1 text-[10.5px] font-mono border-b ${
          isDark ? 'bg-slate-800 border-slate-700 text-slate-300' : 'bg-slate-200 border-slate-300 text-slate-700'
        }`}
      >
        <div className="flex items-center gap-2">
          <span className="font-bold uppercase tracking-wider">{lang}</span>
          <span className="opacity-60">{highlightedLines.length} lines</span>
          {!closed && streaming && (
            <span className="text-indigo-400 animate-pulse">streaming…</span>
          )}
        </div>
        <button
          onClick={() => {
            void navigator.clipboard.writeText(code)
            setCopied(true)
            setTimeout(() => setCopied(false), 1200)
          }}
          className="inline-flex items-center gap-1 opacity-75 hover:opacity-100"
          title="Copy code"
        >
          {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <div
        className="py-2 font-mono text-[12.2px] leading-[1.52] overflow-x-auto"
        style={{ fontVariantLigatures: 'none' }}
      >
        {highlightedLines.map((lineHtml, idx) => {
          const lineNo = idx + 1
          const isHl = hlSet.has(lineNo)
          return (
            <div
              key={idx}
              className={`flex px-0 pr-3 whitespace-pre ${
                isHl
                  ? isDark
                    ? 'bg-amber-400/20 border-l-[3px] border-amber-400'
                    : 'bg-amber-200/50 border-l-[3px] border-amber-500'
                  : 'border-l-[3px] border-transparent'
              }`}
            >
              <span className="w-8 pr-2.5 text-right select-none opacity-40 shrink-0 text-[10.5px]">
                {lineNo}
              </span>
              <span dangerouslySetInnerHTML={{ __html: lineHtml || '&nbsp;' }} />
            </div>
          )
        })}
      </div>
    </div>
  )
}

export const PrereqMapBlock: React.FC<{ raw: string }> = ({ raw }) => {
  try {
    const spec = JSON.parse(raw)
    const before: string[] = spec.before || []
    const current: string = spec.current || 'Topic'
    const next: string[] = spec.next || []
    return (
      <div className="my-3 rounded-xl border border-indigo-200 bg-indigo-50/70 p-3 flex items-center justify-between gap-3">
        <div className="flex-1">
          <div className="text-[9.5px] font-extrabold uppercase tracking-wider text-slate-500 mb-1">
            Prerequisites
          </div>
          <div className="flex flex-wrap gap-1">
            {before.length ? (
              before.map((b, i) => (
                <span key={i} className="px-2 py-0.5 rounded-full bg-white border border-slate-300 text-[11px] font-semibold text-slate-700">
                  {b}
                </span>
              ))
            ) : (
              <span className="text-[11px] text-slate-400">None</span>
            )}
          </div>
        </div>
        <span className="text-indigo-500 font-bold text-lg">→</span>
        <div className="text-center">
          <div className="text-[9.5px] font-extrabold uppercase tracking-wider text-indigo-600 mb-1">
            This Topic
          </div>
          <span className="px-3 py-1 rounded-full bg-indigo-600 text-white text-[11.5px] font-bold">
            {current}
          </span>
        </div>
        <span className="text-indigo-500 font-bold text-lg">→</span>
        <div className="flex-1 text-right">
          <div className="text-[9.5px] font-extrabold uppercase tracking-wider text-slate-500 mb-1">
            Study Next
          </div>
          <div className="flex flex-wrap gap-1 justify-end">
            {next.map((n, i) => (
              <span key={i} className="px-2 py-0.5 rounded-full bg-emerald-100 border border-emerald-300 text-[11px] font-semibold text-emerald-800">
                {n}
              </span>
            ))}
          </div>
        </div>
      </div>
    )
  } catch {
    return <BlockSkeleton label="prerequisite map" />
  }
}

export const StatCardsBlock: React.FC<{ raw: string }> = ({ raw }) => {
  try {
    const items = JSON.parse(raw) as Array<{ value: string; label: string; note?: string }>
    return (
      <div className="my-3 grid grid-cols-2 md:grid-cols-4 gap-2.5">
        {items.map((it, i) => (
          <div
            key={i}
            className="rounded-xl border border-slate-200 border-t-[3px] border-t-indigo-600 bg-slate-50 p-2.5"
          >
            <div className="text-xl font-black text-indigo-700 leading-tight">{it.value}</div>
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mt-0.5">
              {it.label}
            </div>
            {it.note && <div className="text-[10px] text-slate-400 mt-0.5">{it.note}</div>}
          </div>
        ))}
      </div>
    )
  } catch {
    return <BlockSkeleton label="stat cards" />
  }
}

export const TimelineBlock: React.FC<{ raw: string }> = ({ raw }) => {
  try {
    const items = JSON.parse(raw) as Array<{ time?: string; date?: string; title: string; detail?: string }>
    return (
      <div className="my-3 ml-2 pl-4 border-l-[3px] border-indigo-500 space-y-2.5">
        {items.map((it, i) => (
          <div key={i} className="relative">
            <span className="w-2.5 h-2.5 rounded-full bg-indigo-600 border-2 border-white absolute -left-[22px] top-1" />
            <div className="text-[10px] font-extrabold uppercase text-indigo-600">
              {it.time || it.date}
            </div>
            <div className="text-xs font-bold text-slate-800">{it.title}</div>
            {it.detail && <div className="text-[11.5px] text-slate-600">{it.detail}</div>}
          </div>
        ))}
      </div>
    )
  } catch {
    return <BlockSkeleton label="timeline" />
  }
}

export const StepsBlock: React.FC<{ raw: string }> = ({ raw }) => {
  const lines = raw
    .split('\n')
    .map((l) => l.trim().replace(/^[-*0-9.)]+\s*/, ''))
    .filter(Boolean)
  return (
    <div className="my-3 space-y-1.5">
      {lines.map((txt, i) => (
        <div
          key={i}
          className="flex items-center gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs"
        >
          <span className="w-5 h-5 rounded-full bg-indigo-600 text-white text-[10px] font-extrabold flex items-center justify-center shrink-0">
            {i + 1}
          </span>
          <span className="text-slate-800">{txt}</span>
        </div>
      ))}
    </div>
  )
}

export const RefreshIcon = RefreshCw
