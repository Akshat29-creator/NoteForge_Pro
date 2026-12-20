/** Shared operations component library (used first by Admin Console; reusable by User App).
 *  Strict rules: neutral warm grays + single copper accent, >=12px type, tabular numerals,
 *  no entrance animations, 120-160ms hover/focus/popover transitions only, WCAG AA contrast. */

import {
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  createContext,
  forwardRef,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import { ArrowDown, ArrowUp, Bookmark, Check, Columns3, Copy, Download, MoreHorizontal, X } from 'lucide-react'

/* ==================== Helpers ==================== */
export function fmtBytes(b: number | null | undefined): string {
  if (!b || b <= 0) return '0 B'
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  if (b < 1024 ** 3) return `${(b / 1024 ** 2).toFixed(1)} MB`
  return `${(b / 1024 ** 3).toFixed(2)} GB`
}

export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return 'Never'
  const ts = Date.parse(iso)
  if (Number.isNaN(ts)) return iso
  const diffS = Math.round((Date.now() - ts) / 1000)
  if (diffS < 0) return 'Just now'
  if (diffS < 60) return `${diffS}s ago`
  if (diffS < 3600) return `${Math.floor(diffS / 60)}m ago`
  if (diffS < 86400) return `${Math.floor(diffS / 3600)}h ago`
  if (diffS < 86400 * 30) return `${Math.floor(diffS / 86400)}d ago`
  return iso.slice(0, 10)
}

export function absoluteTime(iso: string | null | undefined): string {
  if (!iso) return 'Never'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toISOString().replace('T', ' ').slice(0, 19) + ' UTC'
}

export function exportRowsCsv(filename: string, headers: string[], rows: (string | number | null | undefined)[][]): void {
  const esc = (v: string | number | null | undefined) => {
    const s = String(v ?? '')
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const csv = [headers.map(esc).join(','), ...rows.map((r) => r.map(esc).join(','))].join('\n')
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}

/* ==================== Core Inputs & Buttons ==================== */
export function Button({
  variant = 'secondary',
  size = 'md',
  className = '',
  type = 'button',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md'
}) {
  return (
    <button
      type={type}
      className={`ops-btn ops-btn-${variant} ${size === 'sm' ? 'ops-btn-sm' : ''} ${className}`}
      {...rest}
    />
  )
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className = '', ...rest }, ref) {
    return <input ref={ref} className={`ops-input ${className}`} {...rest} />
  },
)

export function Select({ className = '', ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={`ops-select ${className}`} {...rest} />
}

export function Textarea({ className = '', ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={`ops-textarea ${className}`} {...rest} />
}

/* ==================== StatusDot & Real StateBadge ==================== */
export type Tone = 'ok' | 'warn' | 'err' | 'muted'

export function StatusDot({ tone, title, size = 7 }: { tone: Tone; title?: string; size?: number }) {
  const color =
    tone === 'ok' ? 'var(--ops-ok)' : tone === 'warn' ? 'var(--ops-warn)' : tone === 'err' ? 'var(--ops-err)' : 'var(--ops-gray-5)'
  return (
    <span
      title={title}
      aria-label={title}
      style={{
        display: 'inline-block',
        width: size,
        height: size,
        borderRadius: '9999px',
        background: color,
        flexShrink: 0,
      }}
    />
  )
}

export function StateBadge({ label, tone = 'muted' }: { label: string; tone?: Tone }) {
  const color =
    tone === 'ok' ? 'var(--ops-ok)' : tone === 'warn' ? 'var(--ops-warn)' : tone === 'err' ? 'var(--ops-err)' : 'var(--ops-gray-6)'
  const bg =
    tone === 'ok' ? 'var(--ops-ok-tint)' : tone === 'warn' ? 'var(--ops-warn-tint)' : tone === 'err' ? 'var(--ops-err-tint)' : 'var(--ops-gray-2)'
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        padding: '2px 7px',
        borderRadius: '4px',
        fontSize: '12px',
        fontWeight: 500,
        lineHeight: 1.25,
        color,
        background: bg,
        whiteSpace: 'nowrap',
      }}
    >
      {label}
    </span>
  )
}

/* ==================== Copyable Mono ID ==================== */
export function CopyId({ value, maxLen = 12 }: { value: string; maxLen?: number }) {
  const [copied, setCopied] = useState(false)
  const shown = value.length > maxLen ? `${value.slice(0, maxLen)}…` : value
  return (
    <button
      type="button"
      title={`Copy ${value}`}
      onClick={(e) => {
        e.stopPropagation()
        navigator.clipboard?.writeText(value).catch(() => {})
        setCopied(true)
        window.setTimeout(() => setCopied(false), 1200)
      }}
      className="ops-mono"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 4,
        background: 'transparent',
        border: 0,
        padding: '1px 3px',
        borderRadius: 3,
        color: 'var(--ops-gray-6)',
        fontSize: 12,
        cursor: 'pointer',
      }}
    >
      <span>{shown}</span>
      {copied ? <Check size={12} style={{ color: 'var(--ops-ok)' }} /> : <Copy size={11} style={{ opacity: 0.6 }} />}
    </button>
  )
}

export function RelativeTime({ iso }: { iso: string | null | undefined }) {
  return (
    <span title={absoluteTime(iso)} className="ops-mono ops-num" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>
      {relativeTime(iso)}
    </span>
  )
}

/* ==================== PageHeader ==================== */
export function PageHeader({
  breadcrumb,
  title,
  description,
  actions,
  liveIndicator,
}: {
  breadcrumb?: string[]
  title: string
  description?: string
  actions?: ReactNode
  liveIndicator?: { active: boolean; tooltip: string; onToggle?: () => void }
}) {
  return (
    <div style={{ marginBottom: 20 }}>
      {breadcrumb && breadcrumb.length > 0 && (
        <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', marginBottom: 4 }}>
          {breadcrumb.join(' / ')}
        </div>
      )}
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <h1 style={{ fontSize: 20, fontWeight: 600, lineHeight: 1.25, margin: 0, color: 'var(--ops-gray-7)' }}>
              {title}
            </h1>
            {liveIndicator && (
              <button
                type="button"
                onClick={liveIndicator.onToggle}
                title={liveIndicator.tooltip}
                aria-label={liveIndicator.tooltip}
                style={{
                  background: 'transparent',
                  border: 0,
                  padding: 4,
                  display: 'inline-flex',
                  alignItems: 'center',
                  cursor: liveIndicator.onToggle ? 'pointer' : 'default',
                  borderRadius: 9999,
                }}
              >
                <StatusDot tone={liveIndicator.active ? 'ok' : 'muted'} size={8} title={liveIndicator.tooltip} />
              </button>
            )}
          </div>
          {description && (
            <p style={{ fontSize: 13, color: 'var(--ops-gray-5)', margin: '4px 0 0 0' }}>{description}</p>
          )}
        </div>
        {actions && <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>{actions}</div>}
      </div>
    </div>
  )
}

/* ==================== EmptyState ==================== */
export function EmptyState({ message, action }: { message: string; action?: ReactNode }) {
  return (
    <div
      style={{
        padding: '32px 16px',
        textAlign: 'center',
        fontSize: 13,
        color: 'var(--ops-gray-5)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 10,
      }}
    >
      <span>{message}</span>
      {action}
    </div>
  )
}

/* ==================== Tabs ==================== */
export function Tabs({
  items,
  active,
  onChange,
}: {
  items: { id: string; label: string }[]
  active: string
  onChange: (id: string) => void
}) {
  return (
    <div
      role="tablist"
      style={{ display: 'flex', gap: 16, borderBottom: '1px solid var(--ops-gray-3)', marginBottom: 16 }}
    >
      {items.map((it) => {
        const isOn = it.id === active
        return (
          <button
            key={it.id}
            role="tab"
            type="button"
            aria-selected={isOn}
            onClick={() => onChange(it.id)}
            style={{
              background: 'transparent',
              border: 0,
              borderBottom: isOn ? '2px solid var(--ops-accent)' : '2px solid transparent',
              marginBottom: -1,
              padding: '8px 2px',
              fontSize: 13,
              fontWeight: isOn ? 500 : 400,
              color: isOn ? 'var(--ops-gray-7)' : 'var(--ops-gray-5)',
              cursor: 'pointer',
            }}
          >
            {it.label}
          </button>
        )
      })}
    </div>
  )
}

/* ==================== Dialog & ConfirmDialog ==================== */
export function Dialog({
  title,
  onClose,
  children,
  width = 460,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  width?: number
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 60,
        background: 'rgba(0, 0, 0, 0.42)',
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'center',
        padding: '10vh 16px 24px',
        overflowY: 'auto',
      }}
    >
      <div
        className="ops-popover"
        onClick={(e) => e.stopPropagation()}
        style={{ width: '100%', maxWidth: width, padding: 20 }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
          <h2 style={{ fontSize: 16, fontWeight: 600, margin: 0, color: 'var(--ops-gray-7)' }}>{title}</h2>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close dialog">
            <X size={15} />
          </Button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function ConfirmDangerDialog({
  title,
  impact,
  confirmPhrase,
  confirmLabel,
  onConfirm,
  onClose,
}: {
  title: string
  impact: string
  confirmPhrase: string
  confirmLabel: string
  onConfirm: () => Promise<void> | void
  onClose: () => void
}) {
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const ok = typed.trim() === confirmPhrase
  return (
    <Dialog title={title} onClose={onClose} width={440}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <p style={{ margin: 0, fontSize: 13, color: 'var(--ops-gray-6)' }}>{impact}</p>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 13 }}>
          <span>
            Type <code className="ops-mono" style={{ color: 'var(--ops-gray-7)', fontWeight: 600 }}>{confirmPhrase}</code> to confirm
          </span>
          <Input autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
        </label>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button
            variant="danger"
            disabled={!ok || busy}
            onClick={async () => {
              setBusy(true)
              try {
                await onConfirm()
                onClose()
              } finally {
                setBusy(false)
              }
            }}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}

/* ==================== Right-Side Drawer ==================== */
export function Drawer({
  title,
  subtitle,
  onClose,
  children,
  width = 480,
}: {
  title: string
  subtitle?: string
  onClose: () => void
  children: ReactNode
  width?: number
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      role="dialog"
      aria-label={title}
      style={{
        position: 'fixed',
        top: 0,
        right: 0,
        bottom: 0,
        width: `min(100vw, ${width}px)`,
        zIndex: 50,
        background: 'var(--ops-gray-1)',
        borderLeft: '1px solid var(--ops-gray-3)',
        boxShadow: 'var(--ops-shadow-float)',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      <div
        style={{
          padding: '14px 18px',
          borderBottom: '1px solid var(--ops-gray-3)',
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: 12,
        }}
      >
        <div style={{ minWidth: 0 }}>
          <h2 style={{ fontSize: 16, fontWeight: 600, margin: 0, color: 'var(--ops-gray-7)', overflowWrap: 'anywhere' }}>
            {title}
          </h2>
          {subtitle && (
            <div className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)', marginTop: 2 }}>
              {subtitle}
            </div>
          )}
        </div>
        <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close panel">
          <X size={15} />
        </Button>
      </div>
      <div style={{ flex: 1, overflowY: 'auto', padding: 18 }}>{children}</div>
    </div>
  )
}

/* ==================== Toast Context ==================== */
interface ToastItem {
  id: number
  text: string
  tone: Tone
}

const ToastCtx = createContext<{ push: (text: string, tone?: Tone) => void }>({ push: () => {} })

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const seq = useRef(0)

  const push = useCallback((text: string, tone: Tone = 'muted') => {
    const id = ++seq.current
    setItems((prev) => [...prev.slice(-3), { id, text, tone }])
    window.setTimeout(() => {
      setItems((prev) => prev.filter((x) => x.id !== id))
    }, 4200)
  }, [])

  return (
    <ToastCtx.Provider value={{ push }}>
      {children}
      <div
        aria-live="polite"
        style={{
          position: 'fixed',
          right: 16,
          bottom: 16,
          zIndex: 80,
          display: 'flex',
          flexDirection: 'column',
          gap: 8,
          maxWidth: 380,
        }}
      >
        {items.map((t) => (
          <div
            key={t.id}
            className="ops-popover"
            style={{
              padding: '9px 12px',
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              fontSize: 13,
              color: 'var(--ops-gray-7)',
            }}
          >
            <StatusDot tone={t.tone} size={7} />
            <span style={{ flex: 1 }}>{t.text}</span>
            <button
              type="button"
              onClick={() => setItems((prev) => prev.filter((x) => x.id !== t.id))}
              style={{ background: 'transparent', border: 0, color: 'var(--ops-gray-5)', cursor: 'pointer', padding: 2 }}
              aria-label="Dismiss notification"
            >
              <X size={13} />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

export function useToast() {
  return useContext(ToastCtx)
}

/* ==================== Row Action Menu ==================== */
export interface MenuAction {
  label: string
  danger?: boolean
  disabled?: boolean
  onClick: () => void
}

export function RowActionMenu({ actions, label = 'Row actions' }: { actions: MenuAction[]; label?: string }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!actions.length) return null
  return (
    <div ref={ref} style={{ position: 'relative', display: 'inline-block' }} onClick={(e) => e.stopPropagation()}>
      <Button
        variant="ghost"
        size="sm"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <MoreHorizontal size={15} />
      </Button>
      {open && (
        <div
          className="ops-popover"
          role="menu"
          style={{
            position: 'absolute',
            right: 0,
            top: 'calc(100% + 4px)',
            minWidth: 168,
            padding: 4,
            zIndex: 40,
          }}
        >
          {actions.map((a) => (
            <button
              key={a.label}
              type="button"
              role="menuitem"
              disabled={a.disabled}
              onClick={() => {
                setOpen(false)
                a.onClick()
              }}
              style={{
                display: 'block',
                width: '100%',
                textAlign: 'left',
                padding: '6px 10px',
                borderRadius: 4,
                border: 0,
                background: 'transparent',
                fontSize: 13,
                color: a.danger ? 'var(--ops-err)' : 'var(--ops-gray-7)',
                cursor: a.disabled ? 'not-allowed' : 'pointer',
                opacity: a.disabled ? 0.45 : 1,
              }}
              onMouseEnter={(e) => {
                if (!a.disabled) e.currentTarget.style.background = a.danger ? 'var(--ops-err-tint)' : 'var(--ops-gray-2)'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = 'transparent'
              }}
            >
              {a.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/* ==================== Dense DataTable ==================== */
export interface TableColumn<T> {
  id: string
  header: string
  align?: 'left' | 'right'
  defaultHidden?: boolean
  sortValue?: (row: T) => string | number
  csvValue?: (row: T) => string | number
  render: (row: T) => ReactNode
}

export function DataTable<T>({
  tableId,
  rows,
  rowKey,
  columns,
  emptyMessage,
  searchPlaceholder,
  searchValue,
  onSearchChange,
  filterSlot,
  savedFilters,
  selectable,
  selectedIds,
  onSelectionChange,
  bulkActions,
  onRowOpen,
  csvFilename,
  maxHeight,
}: {
  tableId: string
  rows: T[]
  rowKey: (row: T) => string
  columns: TableColumn<T>[]
  emptyMessage: string
  searchPlaceholder?: string
  searchValue?: string
  onSearchChange?: (v: string) => void
  filterSlot?: ReactNode
  savedFilters?: { id: string; label: string; apply: () => void; active?: boolean }[]
  selectable?: boolean
  selectedIds?: string[]
  onSelectionChange?: (ids: string[]) => void
  bulkActions?: ReactNode
  onRowOpen?: (row: T) => void
  csvFilename?: string
  maxHeight?: number | string
}) {
  const [sortId, setSortId] = useState<string>('')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc')
  const [hiddenCols, setHiddenCols] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem(`ops_cols_${tableId}`)
      if (raw) return JSON.parse(raw)
    } catch {}
    return columns.filter((c) => c.defaultHidden).map((c) => c.id)
  })
  const [colMenuOpen, setColMenuOpen] = useState(false)
  const [focusedIdx, setFocusedIdx] = useState<number>(-1)
  const searchRef = useRef<HTMLInputElement>(null)
  const colMenuRef = useRef<HTMLDivElement>(null)

  const toggleCol = (id: string) => {
    setHiddenCols((prev) => {
      const next = prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
      try {
        localStorage.setItem(`ops_cols_${tableId}`, JSON.stringify(next))
      } catch {}
      return next
    })
  }

  const visibleCols = useMemo(() => columns.filter((c) => !hiddenCols.includes(c.id)), [columns, hiddenCols])

  const sortedRows = useMemo(() => {
    if (!sortId) return rows
    const col = columns.find((c) => c.id === sortId)
    if (!col?.sortValue) return rows
    return [...rows].sort((a, b) => {
      const av = col.sortValue!(a)
      const bv = col.sortValue!(b)
      const cmp =
        typeof av === 'number' && typeof bv === 'number'
          ? av - bv
          : String(av).localeCompare(String(bv), undefined, { numeric: true })
      return sortDir === 'asc' ? cmp : -cmp
    })
  }, [rows, columns, sortId, sortDir])

  // Keyboard navigation: j / k moves focus, Enter opens drawer, / focuses search
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      const inField = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)
      if (inField) return
      if (e.key === '/' && searchRef.current) {
        e.preventDefault()
        searchRef.current.focus()
      } else if (e.key === 'j' && sortedRows.length) {
        e.preventDefault()
        setFocusedIdx((i) => Math.min(sortedRows.length - 1, i + 1))
      } else if (e.key === 'k' && sortedRows.length) {
        e.preventDefault()
        setFocusedIdx((i) => Math.max(0, i - 1))
      } else if (e.key === 'Enter' && focusedIdx >= 0 && sortedRows[focusedIdx] && onRowOpen) {
        e.preventDefault()
        onRowOpen(sortedRows[focusedIdx])
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [sortedRows, focusedIdx, onRowOpen])

  useEffect(() => {
    if (!colMenuOpen) return
    const onDoc = (e: MouseEvent) => {
      if (colMenuRef.current && !colMenuRef.current.contains(e.target as Node)) setColMenuOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [colMenuOpen])

  const allSelected = Boolean(selectable && selectedIds && sortedRows.length > 0 && selectedIds.length === sortedRows.length)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {(onSearchChange || filterSlot || savedFilters || csvFilename || columns.length > 3) && (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
          {onSearchChange && (
            <Input
              ref={searchRef}
              value={searchValue || ''}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={searchPlaceholder || 'Filter rows (/ to focus)'}
              aria-label={searchPlaceholder || 'Filter table'}
              style={{ width: 250 }}
            />
          )}
          {filterSlot}
          {savedFilters && savedFilters.length > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
              {savedFilters.map((sf) => (
                <Button
                  key={sf.id}
                  size="sm"
                  variant={sf.active ? 'secondary' : 'ghost'}
                  onClick={sf.apply}
                  style={sf.active ? { borderColor: 'var(--ops-accent)', color: 'var(--ops-accent-text)' } : undefined}
                >
                  <Bookmark size={12} /> {sf.label}
                </Button>
              ))}
            </div>
          )}
          <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 6 }}>
            {selectable && selectedIds && selectedIds.length > 0 && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginRight: 4, fontSize: 12, color: 'var(--ops-gray-6)' }}>
                <span>{selectedIds.length} selected</span>
                {bulkActions}
              </div>
            )}
            <div ref={colMenuRef} style={{ position: 'relative' }}>
              <Button size="sm" variant="secondary" onClick={() => setColMenuOpen((v) => !v)}>
                <Columns3 size={13} /> Columns
              </Button>
              {colMenuOpen && (
                <div
                  className="ops-popover"
                  style={{ position: 'absolute', right: 0, top: 'calc(100% + 4px)', minWidth: 168, padding: 8, zIndex: 30, display: 'flex', flexDirection: 'column', gap: 4 }}
                >
                  {columns.map((c) => (
                    <label key={c.id} style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 12, color: 'var(--ops-gray-7)', padding: '2px 4px', cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={!hiddenCols.includes(c.id)}
                        onChange={() => toggleCol(c.id)}
                      />
                      <span>{c.header}</span>
                    </label>
                  ))}
                </div>
              )}
            </div>
            {csvFilename && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  const hdrs = visibleCols.map((c) => c.header)
                  const body = sortedRows.map((r) => visibleCols.map((c) => (c.csvValue ? c.csvValue(r) : c.sortValue ? c.sortValue(r) : '')))
                  exportRowsCsv(csvFilename, hdrs, body)
                }}
              >
                <Download size={13} /> Export CSV
              </Button>
            )}
          </div>
        </div>
      )}

      <div className="ops-surface" style={{ overflow: 'auto', maxHeight }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              {selectable && (
                <th className="ops-th" style={{ width: 34, textAlign: 'center', padding: '0 6px' }}>
                  <input
                    type="checkbox"
                    aria-label="Select all rows"
                    checked={allSelected}
                    onChange={(e) => onSelectionChange?.(e.target.checked ? sortedRows.map(rowKey) : [])}
                  />
                </th>
              )}
              {visibleCols.map((c) => (
                <th
                  key={c.id}
                  className="ops-th"
                  style={{ textAlign: c.align || 'left', cursor: c.sortValue ? 'pointer' : 'default' }}
                  onClick={() => {
                    if (!c.sortValue) return
                    if (sortId === c.id) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
                    else {
                      setSortId(c.id)
                      setSortDir('asc')
                    }
                  }}
                >
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                    {c.header}
                    {sortId === c.id && (sortDir === 'asc' ? <ArrowUp size={11} /> : <ArrowDown size={11} />)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sortedRows.map((r, idx) => {
              const id = rowKey(r)
              const checked = Boolean(selectedIds?.includes(id))
              return (
                <tr
                  key={id}
                  className="ops-tr"
                  data-focused={idx === focusedIdx}
                  onClick={() => {
                    setFocusedIdx(idx)
                    onRowOpen?.(r)
                  }}
                  style={{ cursor: onRowOpen ? 'pointer' : 'default' }}
                >
                  {selectable && (
                    <td className="ops-td" style={{ textAlign: 'center', padding: '0 6px' }} onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        aria-label={`Select row ${id}`}
                        checked={checked}
                        onChange={(e) => {
                          if (!onSelectionChange || !selectedIds) return
                          onSelectionChange(e.target.checked ? [...selectedIds, id] : selectedIds.filter((x) => x !== id))
                        }}
                      />
                    </td>
                  )}
                  {visibleCols.map((c) => (
                    <td key={c.id} className="ops-td" style={{ textAlign: c.align || 'left' }}>
                      {c.render(r)}
                    </td>
                  ))}
                </tr>
              )
            })}
            {sortedRows.length === 0 && (
              <tr>
                <td colSpan={visibleCols.length + (selectable ? 1 : 0)} style={{ padding: 0 }}>
                  <EmptyState message={emptyMessage} />
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ==================== Form Layout, Dirty Bar & Danger Zone ==================== */
export function FormRow({
  label,
  help,
  dirty,
  children,
}: {
  label: string
  help?: string
  dirty?: boolean
  children: ReactNode
}) {
  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'minmax(200px, 280px) minmax(0, 1fr)',
        gap: 20,
        alignItems: 'start',
        padding: '14px 0',
        borderBottom: '1px solid var(--ops-gray-3)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, paddingTop: 6 }}>
        <span style={{ fontSize: 13, fontWeight: 500, color: 'var(--ops-gray-7)' }}>{label}</span>
        {dirty && <span title="Unsaved change" style={{ width: 6, height: 6, borderRadius: 9999, background: 'var(--ops-accent)', display: 'inline-block' }} />}
      </div>
      <div>
        {children}
        {help && <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', marginTop: 4 }}>{help}</div>}
      </div>
    </div>
  )
}

export function DirtySaveBar({
  dirtyCount,
  onSave,
  onDiscard,
  saving,
}: {
  dirtyCount: number
  onSave: () => void
  onDiscard: () => void
  saving?: boolean
}) {
  if (dirtyCount <= 0) return null
  return (
    <div
      className="ops-popover"
      style={{
        position: 'sticky',
        bottom: 16,
        zIndex: 25,
        marginTop: 16,
        padding: '10px 14px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 12,
      }}
    >
      <span style={{ fontSize: 13, color: 'var(--ops-gray-7)' }}>
        <strong className="ops-num">{dirtyCount}</strong> unsaved {dirtyCount === 1 ? 'change' : 'changes'}
      </span>
      <div style={{ display: 'flex', gap: 8 }}>
        <Button variant="secondary" onClick={onDiscard} disabled={saving}>Discard</Button>
        <Button variant="primary" onClick={onSave} disabled={saving}>
          {saving ? 'Saving…' : 'Save changes'}
        </Button>
      </div>
    </div>
  )
}

export function DangerZone({ children }: { children: ReactNode }) {
  return (
    <section
      style={{
        marginTop: 28,
        padding: '16px 18px',
        border: '1px solid var(--ops-err-border)',
        borderRadius: 'var(--ops-radius-md)',
        background: 'var(--ops-gray-1)',
      }}
    >
      <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 12px 0', color: 'var(--ops-err)' }}>
        Danger zone
      </h2>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>{children}</div>
    </section>
  )
}

export function DangerRow({
  title,
  description,
  actionLabel,
  onAction,
  disabled,
}: {
  title: string
  description: string
  actionLabel: string
  onAction: () => void
  disabled?: boolean
}) {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
      <div>
        <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--ops-gray-7)' }}>{title}</div>
        <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{description}</div>
      </div>
      <Button variant="danger" disabled={disabled} onClick={onAction}>
        {actionLabel}
      </Button>
    </div>
  )
}
