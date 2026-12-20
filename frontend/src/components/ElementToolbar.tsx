import React, { useEffect, useState } from 'react'
import { History, Loader2, RotateCcw, Sparkles, X } from 'lucide-react'

const ACTIONS = [
  ['rewrite', 'Rewrite'],
  ['shorten', 'Shorten'],
  ['expand', 'Expand'],
  ['eli5', 'ELI5'],
  ['formal', 'Formal'],
  ['add_example', '+ Example'],
  ['to_table', '→ Table'],
  ['to_diagram', '→ Diagram'],
  ['add_mnemonic', '+ Mnemonic'],
  ['translate', 'Translate HI'],
  ['fix_grammar', 'Fix Grammar'],
] as const

interface ElementToolbarProps {
  selectedMd: string
  busy: boolean
  activeAction?: string
  errorMsg?: string | null
  onAction: (action: string, customInstruction?: string) => void
  onClose: () => void
}

export const ElementToolbar: React.FC<ElementToolbarProps> = ({
  selectedMd,
  busy,
  activeAction,
  errorMsg,
  onAction,
  onClose,
}) => {
  const [custom, setCustom] = useState('')

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !busy) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onClose])

  const submitCustom = () => {
    const q = custom.trim()
    if (!q || busy) return
    onAction('custom', q)
    setCustom('')
  }

  return (
    <div
      className="sticky top-2 z-30 mx-auto max-w-[780px] mb-3 rounded-2xl p-3 space-y-2.5 text-xs backdrop-blur-md nf-transition"
      style={{
        background: 'var(--nf-surface)',
        border: '1px solid var(--nf-line)',
        boxShadow: 'var(--nf-shadow-lg)',
        color: 'var(--nf-ink)',
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <div
          className="flex items-center gap-1.5 font-semibold text-[11.5px] min-w-0"
          style={{ color: 'var(--nf-accent)' }}
        >
          {busy ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
          ) : (
            <Sparkles className="w-3.5 h-3.5 shrink-0" />
          )}
          <span className="truncate">
            {busy
              ? `Applying ${activeAction || 'edit'}…`
              : `Selected block (${selectedMd.replace(/\s+/g, ' ').trim().slice(0, 52)}${selectedMd.length > 52 ? '…' : ''})`}
          </span>
        </div>
        <button
          onClick={onClose}
          disabled={busy}
          title="Close (Esc)"
          aria-label="Close block editor"
          className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 disabled:opacity-40 nf-transition"
          style={{ color: 'var(--nf-muted)' }}
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {ACTIONS.map(([id, lbl]) => {
          const isRunning = busy && activeAction === id
          return (
            <button
              key={id}
              disabled={busy}
              onClick={() => onAction(id)}
              className="px-2.5 py-1 rounded-lg text-[11px] font-medium nf-transition hover:opacity-90 disabled:opacity-45"
              style={{
                background: isRunning ? 'var(--nf-accent)' : 'var(--nf-bg)',
                border: `1px solid ${isRunning ? 'var(--nf-accent)' : 'var(--nf-line)'}`,
                color: isRunning ? '#FFFFFF' : 'var(--nf-ink)',
              }}
            >
              {lbl}
            </button>
          )
        })}
      </div>

      <div className="flex gap-2">
        <input
          value={custom}
          disabled={busy}
          onChange={(e) => setCustom(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') submitCustom()
          }}
          placeholder="Ask AI… (edit only this block in place)"
          className="flex-1 rounded-xl px-3 py-1.5 text-[11.5px] focus:outline-none disabled:opacity-50"
          style={{
            background: 'var(--nf-bg)',
            border: '1px solid var(--nf-line)',
            color: 'var(--nf-ink)',
          }}
        />
        <button
          disabled={busy || !custom.trim()}
          onClick={submitCustom}
          className="px-3.5 py-1.5 rounded-xl text-[11.5px] font-semibold nf-transition hover:opacity-90 disabled:opacity-40"
          style={{
            background: 'var(--nf-accent)',
            color: '#FFFFFF',
          }}
        >
          {busy && activeAction === 'custom' ? 'Working…' : 'Apply'}
        </button>
      </div>

      {errorMsg && (
        <div
          className="rounded-lg px-2.5 py-1.5 text-[11px]"
          style={{
            background: 'rgba(220, 38, 38, 0.1)',
            border: '1px solid rgba(220, 38, 38, 0.35)',
            color: '#EF4444',
          }}
        >
          {errorMsg}
        </div>
      )}
    </div>
  )
}

export interface VersionItem {
  id: string
  summary: string
  page_count: number | null
  char_len: number
  created_at: string
}

interface VersionModalProps {
  open: boolean
  versions: VersionItem[]
  diffText: string
  onSelectDiff: (versionId: string) => void
  onRestore: (versionId: string) => void
  onClose: () => void
}

export const VersionHistoryModal: React.FC<VersionModalProps> = ({
  open,
  versions,
  diffText,
  onSelectDiff,
  onRestore,
  onClose,
}) => {
  if (!open) return null
  return (
    <div
      className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl max-h-[82vh] rounded-2xl flex flex-col overflow-hidden"
        style={{
          background: 'var(--nf-surface)',
          border: '1px solid var(--nf-line)',
          boxShadow: 'var(--nf-shadow-lg)',
          color: 'var(--nf-ink)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="px-4 py-3 flex items-center justify-between border-b"
          style={{ borderColor: 'var(--nf-line)' }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <History className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} />
            Version History &amp; Diff
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/5"
            style={{ color: 'var(--nf-muted)' }}
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 flex min-h-0">
          <div
            className="w-64 border-r overflow-y-auto p-2.5 space-y-2"
            style={{ borderColor: 'var(--nf-line)' }}
          >
            {versions.length === 0 ? (
              <div className="text-xs p-3 text-center" style={{ color: 'var(--nf-muted)' }}>
                No versions saved yet.
              </div>
            ) : (
              versions.map((v) => (
                <div
                  key={v.id}
                  className="rounded-xl p-2.5 text-[11px] space-y-1.5"
                  style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
                >
                  <div className="font-semibold truncate">{v.summary}</div>
                  <div className="text-[10px] font-mono" style={{ color: 'var(--nf-muted)' }}>
                    {v.char_len} chars {v.page_count ? `· ${v.page_count}p` : ''}
                  </div>
                  <div className="flex gap-1.5 pt-0.5">
                    <button
                      onClick={() => onSelectDiff(v.id)}
                      className="px-2.5 py-0.5 rounded-lg text-[10.5px] font-medium nf-transition hover:opacity-85"
                      style={{
                        background: 'var(--nf-surface)',
                        border: '1px solid var(--nf-line)',
                        color: 'var(--nf-ink)',
                      }}
                    >
                      Diff
                    </button>
                    <button
                      onClick={() => onRestore(v.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-lg text-[10.5px] font-medium text-white nf-transition hover:opacity-90"
                      style={{ background: 'var(--nf-accent)' }}
                    >
                      <RotateCcw className="w-2.5 h-2.5" /> Restore
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
          <div
            className="flex-1 overflow-auto p-3.5 font-mono text-[11px] whitespace-pre-wrap leading-relaxed"
            style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}
          >
            {diffText || 'Select a version on the left to preview its unified diff against the current document.'}
          </div>
        </div>
      </div>
    </div>
  )
}
