import React, { useEffect, useRef } from 'react'
import { Cpu, HardDrive, Power, ShieldCheck, Zap } from 'lucide-react'
import type { SystemStatus } from '../types'

interface StatusPopoverProps {
  open: boolean
  status: SystemStatus | null
  model: string
  loadedCount: number
  onOffloadGpu: () => void
  onClose: () => void
}

export const StatusPopover: React.FC<StatusPopoverProps> = ({
  open,
  status,
  model,
  loadedCount,
  onOffloadGpu,
  onClose,
}) => {
  const ref = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose()
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open, onClose])

  if (!open) return null

  const online = Boolean(status?.ollama?.online)
  const t = status?.telemetry
  const vramUsedGb = t?.vram_used_mb != null ? t.vram_used_mb / 1024 : null
  const vramTotalGb = t?.vram_total_mb != null ? t.vram_total_mb / 1024 : null

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label="System and Ollama status"
      className="absolute right-0 top-full mt-2 z-50 w-[300px] rounded-2xl p-4 space-y-3 text-[12px]"
      style={{
        background: 'var(--nf-surface)',
        border: '1px solid var(--nf-line)',
        boxShadow: 'var(--nf-shadow-md)',
        color: 'var(--nf-ink)',
      }}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 font-semibold">
          <span
            className="w-2 h-2 rounded-full"
            style={{ background: online ? '#16A34A' : '#DC2626' }}
          />
          <span>{online ? 'Ollama Connected' : 'Ollama Offline'}</span>
        </div>
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium"
          style={{ background: 'var(--nf-surface-2)', color: 'var(--nf-muted)' }}
        >
          <ShieldCheck className="w-3 h-3 text-emerald-600" />
          100% Local
        </span>
      </div>

      <div
        className="rounded-xl p-2.5 space-y-1.5"
        style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
      >
        <div className="flex items-center justify-between">
          <span style={{ color: 'var(--nf-muted)' }}>Model</span>
          <span className="font-mono text-[11px] font-medium truncate max-w-[175px]">{model}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1" style={{ color: 'var(--nf-muted)' }}>
            <Zap className="w-3 h-3" /> Speed
          </span>
          <span className="font-mono text-[11px]">
            {t && t.tokens_per_sec > 0 ? `${t.tokens_per_sec.toFixed(1)} tok/s` : 'Idle'}
          </span>
        </div>
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1" style={{ color: 'var(--nf-muted)' }}>
            <Cpu className="w-3 h-3" /> Context
          </span>
          <span className="font-mono text-[11px]">{status?.settings?.num_ctx ?? 8192}</span>
        </div>
      </div>

      {/* VRAM meter */}
      <div className="space-y-1">
        <div className="flex items-center justify-between text-[11px]">
          <span style={{ color: 'var(--nf-muted)' }}>
            VRAM {t?.gpu_name ? `(${t.gpu_name.replace('NVIDIA GeForce ', '')})` : ''}
          </span>
          <span className="font-mono">
            {vramUsedGb != null && vramTotalGb != null
              ? `${vramUsedGb.toFixed(1)} / ${vramTotalGb.toFixed(1)} GB`
              : 'N/A'}
          </span>
        </div>
        <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--nf-surface-2)' }}>
          <div
            className="h-full rounded-full nf-transition"
            style={{
              width: `${Math.min(100, Math.max(0, t?.vram_pct ?? 0))}%`,
              background: (t?.vram_pct ?? 0) > 85 ? '#DC2626' : 'var(--nf-accent)',
            }}
          />
        </div>
      </div>

      {/* RAM meter */}
      <div className="space-y-1">
        <div className="flex items-center justify-between text-[11px]">
          <span className="inline-flex items-center gap-1" style={{ color: 'var(--nf-muted)' }}>
            <HardDrive className="w-3 h-3" /> RAM
          </span>
          <span className="font-mono">
            {t ? `${t.ram_used_gb.toFixed(1)} / ${t.ram_total_gb.toFixed(1)} GB` : '—'}
          </span>
        </div>
        <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--nf-surface-2)' }}>
          <div
            className="h-full rounded-full nf-transition"
            style={{
              width: `${Math.min(100, Math.max(0, t?.ram_pct ?? 0))}%`,
              background: '#3E6B5A',
            }}
          />
        </div>
      </div>

      <button
        onClick={onOffloadGpu}
        className="w-full flex items-center justify-center gap-1.5 py-2 rounded-xl text-[12px] font-medium nf-transition hover:opacity-90"
        style={{
          background: 'var(--nf-surface-2)',
          border: '1px solid var(--nf-line)',
          color: 'var(--nf-ink)',
        }}
      >
        <Power className="w-3.5 h-3.5" />
        {loadedCount > 0 ? `Offload GPU (${loadedCount} loaded)` : 'GPU Offload (clear VRAM)'}
      </button>
    </div>
  )
}
