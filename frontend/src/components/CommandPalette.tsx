import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Command, Search } from 'lucide-react'

export interface PaletteAction {
  id: string
  label: string
  shortcut?: string
  group: string
  keywords?: string
  run: () => void
}

interface CommandPaletteProps {
  open: boolean
  actions: PaletteAction[]
  onClose: () => void
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({ open, actions, onClose }) => {
  const [query, setQuery] = useState('')
  const inputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    if (open) {
      setQuery('')
      setTimeout(() => inputRef.current?.focus(), 20)
    }
  }, [open])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return actions
    return actions.filter(
      (a) =>
        a.label.toLowerCase().includes(q) ||
        a.group.toLowerCase().includes(q) ||
        (a.keywords ?? '').toLowerCase().includes(q),
    )
  }, [actions, query])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-start justify-center pt-24 px-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-2xl border border-ink-600 bg-ink-900 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-ink-700">
          <Search className="w-4 h-4 text-indigo-400 shrink-0" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose()
              if (e.key === 'Enter' && filtered.length > 0) {
                filtered[0].run()
                onClose()
              }
            }}
            placeholder="Type a command or /slash action… (Enter to run)"
            className="w-full bg-transparent text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none"
          />
          <kbd className="px-1.5 py-0.5 rounded bg-ink-950 border border-ink-700 text-[10px] text-slate-400 font-mono">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-y-auto p-2 space-y-1">
          {filtered.length === 0 ? (
            <div className="text-xs text-slate-500 text-center py-6">No matching commands.</div>
          ) : (
            filtered.map((a) => (
              <button
                key={a.id}
                onClick={() => {
                  a.run()
                  onClose()
                }}
                className="w-full flex items-center justify-between gap-3 px-3 py-2 rounded-lg hover:bg-indigo-600/20 text-left transition"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Command className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-100 truncate">{a.label}</div>
                    <div className="text-[10px] text-slate-500">{a.group}</div>
                  </div>
                </div>
                {a.shortcut && (
                  <kbd className="px-1.5 py-0.5 rounded bg-ink-950 border border-ink-700 text-[10px] font-mono text-slate-300 shrink-0">
                    {a.shortcut}
                  </kbd>
                )}
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
