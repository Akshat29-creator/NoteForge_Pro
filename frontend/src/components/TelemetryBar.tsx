import React from 'react'
import { Cpu, HardDrive, Activity, Zap, ShieldCheck, Power } from 'lucide-react'
import type { OllamaInfo, TelemetrySnapshot } from '../types'

interface TelemetryBarProps {
  telemetry: TelemetrySnapshot | null
  ollama: OllamaInfo | null
  streaming: boolean
  activeSpeed: string
  offloading: boolean
  autoOffload: boolean
  onOffloadGpu: () => void
}

export const TelemetryBar: React.FC<TelemetryBarProps> = ({
  telemetry,
  ollama,
  streaming,
  activeSpeed,
  offloading,
  autoOffload,
  onOffloadGpu,
}) => {
  const vramPct = telemetry?.vram_pct ?? 0
  const vramColor =
    vramPct > 90 ? 'bg-rose-500' : vramPct > 75 ? 'bg-amber-500' : 'bg-emerald-500'

  return (
    <div className="flex items-center gap-3 px-3 h-9 border-b border-ink-700/80 bg-ink-900/90 text-[11px] text-slate-300 select-none shrink-0">
      <div className="flex items-center gap-1.5 text-emerald-400 font-medium shrink-0">
        <ShieldCheck className="w-3.5 h-3.5" />
        <span>100% Local</span>
      </div>

      <div className="h-3.5 w-px bg-ink-700" />

      <div className="flex items-center gap-1.5 shrink-0">
        <span
          className={`w-2 h-2 rounded-full ${
            ollama?.online ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-rose-500'
          }`}
        />
        <span className="text-slate-200 font-medium">
          {ollama?.online ? 'Ollama Online' : 'Ollama Offline'}
        </span>
        {ollama?.online && (
          <span className="text-slate-500">({ollama.models.length})</span>
        )}
      </div>

      <div className="h-3.5 w-px bg-ink-700" />

      {/* VRAM meter */}
      <div className="flex items-center gap-2 shrink-0">
        <HardDrive className="w-3.5 h-3.5 text-indigo-400" />
        <span className="text-slate-400">VRAM</span>
        {telemetry?.vram_total_mb ? (
          <>
            <div className="w-16 h-1.5 rounded-full bg-ink-700 overflow-hidden">
              <div
                className={`h-full transition-all duration-500 ${vramColor}`}
                style={{ width: `${Math.min(100, vramPct)}%` }}
              />
            </div>
            <span className="font-mono text-slate-200">
              {(telemetry.vram_used_mb! / 1024).toFixed(1)}/{(telemetry.vram_total_mb / 1024).toFixed(1)}G
            </span>
          </>
        ) : (
          <span className="text-slate-500 font-mono">n/a</span>
        )}
      </div>

      {/* RAM meter */}
      <div className="flex items-center gap-1.5 shrink-0">
        <Cpu className="w-3.5 h-3.5 text-sky-400" />
        <span className="font-mono text-slate-200">
          {telemetry ? `${telemetry.ram_used_gb}/${telemetry.ram_total_gb}G` : '--'}
        </span>
      </div>

      {/* Tokens / sec */}
      <div className="flex items-center gap-1.5 shrink-0">
        <Activity className={`w-3.5 h-3.5 ${streaming ? 'text-amber-400 animate-pulse' : 'text-slate-500'}`} />
        <span className="font-mono text-slate-200">
          {telemetry ? `${telemetry.tokens_per_sec.toFixed(1)} tok/s` : '0.0 tok/s'}
        </span>
      </div>

      <div className="flex-1" />

      {/* Manual GPU Offload button + Auto badge */}
      <button
        onClick={onOffloadGpu}
        disabled={offloading || streaming || !ollama?.online}
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-ink-600 bg-ink-800 hover:bg-ink-700 disabled:opacity-40 text-[10px] text-slate-200 font-medium transition shrink-0"
        title={
          autoOffload
            ? 'Auto-offload is ON (models unload after work finishes). Click to unload now.'
            : 'Click to immediately offload loaded models from GPU VRAM.'
        }
      >
        <Power className="w-3 h-3 text-emerald-400" />
        <span>{offloading ? 'Offloading…' : `Offload GPU${autoOffload ? ' (Auto)' : ''}`}</span>
      </button>

      {/* Speed preset pill */}
      <div className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-ink-800 border border-ink-700 text-slate-200 font-medium capitalize shrink-0">
        <Zap className="w-3 h-3 text-indigo-400" />
        <span>{activeSpeed}</span>
      </div>
    </div>
  )
}
