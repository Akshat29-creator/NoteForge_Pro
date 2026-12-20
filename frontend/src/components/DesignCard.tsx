import React, { useState } from 'react'
import { AlertTriangle, Check, Palette } from 'lucide-react'
import type { DesignDecision } from '../types'

interface MiniThemeThumbProps {
  swatch: string[]
  isDark?: boolean
  projectId?: string
  themeId?: string
  layout?: string
  codeTheme?: string
  cacheBust?: string
}

export const MiniThemeThumb: React.FC<MiniThemeThumbProps> = ({
  swatch,
  isDark,
  projectId,
  themeId,
  layout = 'flowing',
  codeTheme = 'dark',
  cacheBust,
}) => {
  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const bg = isDark ? swatch[0] || '#0E1424' : '#FFFFFF'
  const acc = swatch[1] || swatch[0] || '#C2532D'
  const acc2 = swatch[2] || acc

  const thumbUrl =
    projectId && themeId
      ? `/api/projects/${encodeURIComponent(projectId)}/theme-thumb/${encodeURIComponent(themeId)}?layout=${encodeURIComponent(layout)}&code_theme=${encodeURIComponent(codeTheme)}${cacheBust ? `&v=${encodeURIComponent(cacheBust)}` : ''}`
      : null

  if (thumbUrl && !failed) {
    return (
      <div
        className="w-full h-16 rounded-md overflow-hidden border relative"
        style={{ background: bg, borderColor: 'rgba(120,120,120,0.22)' }}
      >
        {!loaded && (
          <div className="absolute inset-0 p-1.5 flex flex-col justify-between animate-pulse">
            <div className="flex items-center gap-1">
              <div className="h-1.5 w-6 rounded-full" style={{ background: acc }} />
              <div className="h-1.5 w-2 rounded-full opacity-70" style={{ background: acc2 }} />
            </div>
            <div className="space-y-1">
              <div className="h-1 w-full rounded-full opacity-20" style={{ background: isDark ? '#E6EAF2' : '#1F1E1D' }} />
              <div className="h-1 w-4/5 rounded-full opacity-15" style={{ background: isDark ? '#E6EAF2' : '#1F1E1D' }} />
            </div>
          </div>
        )}
        <img
          src={thumbUrl}
          alt={`${themeId} real document preview`}
          loading="lazy"
          onLoad={() => setLoaded(true)}
          onError={() => setFailed(true)}
          className={`w-full h-full object-cover object-top transition-opacity duration-200 ${loaded ? 'opacity-100' : 'opacity-0'}`}
        />
      </div>
    )
  }

  return (
    <div
      className="w-full h-11 rounded-md overflow-hidden border p-1.5 flex flex-col justify-between"
      style={{
        background: bg,
        borderColor: 'rgba(120,120,120,0.2)',
      }}
    >
      <div className="flex items-center gap-1">
        <div className="h-1.5 w-6 rounded-full" style={{ background: acc }} />
        <div className="h-1.5 w-2 rounded-full opacity-70" style={{ background: acc2 }} />
      </div>
      <div className="space-y-1">
        <div className="h-1 w-full rounded-full opacity-25" style={{ background: isDark ? '#E6EAF2' : '#1F1E1D' }} />
        <div className="h-1 w-4/5 rounded-full opacity-18" style={{ background: isDark ? '#E6EAF2' : '#1F1E1D' }} />
      </div>
    </div>
  )
}

interface DesignCardProps {
  decision: DesignDecision
  activeTheme: string
  domain: string
  projectId?: string
  contentHash?: string
  onSelectTheme: (themeId: string, rememberOverride: boolean) => void
}

export const DesignCard: React.FC<DesignCardProps> = ({
  decision,
  activeTheme,
  domain,
  projectId,
  contentHash,
  onSelectTheme,
}) => {
  const [remember, setRemember] = useState(false)
  const rawOptions = [decision.chosen_meta, ...(decision.alternatives || [])]
  const seen = new Set<string>()
  const options = rawOptions.filter((o) => {
    if (!o?.id || seen.has(o.id)) return false
    seen.add(o.id)
    return true
  }).slice(0, 3)

  return (
    <div
      className="rounded-2xl p-3 space-y-2.5 text-[12px]"
      style={{
        background: 'var(--nf-surface)',
        border: '1px solid var(--nf-line)',
        boxShadow: 'var(--nf-shadow-sm)',
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-[12px]">
          <Palette className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} />
          <span>Design Director</span>
        </div>
        <span className="font-mono text-[10px]" style={{ color: 'var(--nf-muted)' }}>
          {decision.layout} · {decision.code_theme} code
        </span>
      </div>

      <p className="text-[11.5px] leading-snug" style={{ color: 'var(--nf-muted)' }}>
        {decision.reason}
      </p>

      <div className="grid grid-cols-3 gap-2">
        {options.map((opt) => {
          const selected = activeTheme === opt.id
          return (
            <button
              key={opt.id}
              onClick={() => onSelectTheme(opt.id, remember)}
              className="rounded-xl p-1.5 text-left nf-transition relative"
              style={{
                background: selected ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                border: selected ? '1.5px solid var(--nf-accent)' : '1px solid var(--nf-line)',
              }}
              title={opt.tagline}
            >
              <MiniThemeThumb
                swatch={opt.swatch}
                isDark={opt.id === 'midnight'}
                projectId={projectId}
                themeId={opt.id}
                layout={decision.layout}
                codeTheme={decision.code_theme}
                cacheBust={contentHash}
              />
              <div className="mt-1 flex items-center justify-between gap-1 px-0.5">
                <span className="text-[10.5px] font-semibold truncate">{opt.name}</span>
                {selected && <Check className="w-3 h-3 shrink-0" style={{ color: 'var(--nf-accent)' }} />}
                {opt.print_warning && !selected && (
                  <span title="High ink usage if printed">
                    <AlertTriangle className="w-3 h-3 text-amber-500 shrink-0" />
                  </span>
                )}
              </div>
            </button>
          )
        })}
      </div>

      <label
        className="flex items-center gap-1.5 text-[11px] cursor-pointer select-none"
        style={{ color: 'var(--nf-muted)' }}
      >
        <input
          type="checkbox"
          checked={remember}
          onChange={(e) => setRemember(e.target.checked)}
          className="accent-[var(--nf-accent)]"
        />
        Always remember my pick for {(domain || 'general').toUpperCase()}
      </label>
    </div>
  )
}
