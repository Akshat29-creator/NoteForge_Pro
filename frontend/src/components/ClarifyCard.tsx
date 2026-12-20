import React from 'react'
import { HelpCircle } from 'lucide-react'

export interface ClarifyOption {
  id: string
  label: string
  mode: string
  length_choice: 'cheat_sheet' | 'standard' | 'deep_dive'
}

export interface ClarifyPayload {
  question: string
  options: ClarifyOption[]
}

interface ClarifyCardProps {
  clarify: ClarifyPayload
  promptText: string
  onPick: (opt: ClarifyOption) => void
  onCancel: () => void
}

export const ClarifyCard: React.FC<ClarifyCardProps> = ({ clarify, promptText, onPick, onCancel }) => {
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
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold" style={{ color: 'var(--nf-accent)' }}>
          <HelpCircle className="w-3.5 h-3.5 shrink-0" />
          <span>Quick choice</span>
        </div>
        <button
          onClick={onCancel}
          className="text-[11px] hover:underline"
          style={{ color: 'var(--nf-muted)' }}
        >
          Cancel
        </button>
      </div>
      <div className="text-[12.5px] leading-snug">
        {clarify.question}
        {promptText && (
          <span className="ml-1 opacity-70">(&ldquo;{promptText.slice(0, 60)}&rdquo;)</span>
        )}
      </div>
      <div className="flex flex-wrap gap-2 pt-1">
        {clarify.options.map((opt, idx) => (
          <button
            key={opt.id}
            onClick={() => onPick(opt)}
            className="px-3 py-1.5 rounded-lg text-[11.5px] font-medium nf-transition"
            style={
              idx === 0
                ? { background: 'var(--nf-accent)', color: 'var(--nf-accent-ink)' }
                : { background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)', color: 'var(--nf-ink)' }
            }
          >
            {opt.label}
          </button>
        ))}
      </div>
    </div>
  )
}
