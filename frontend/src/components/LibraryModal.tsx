import React, { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  BookCopy,
  CalendarDays,
  Check,
  Copy,
  Download,
  ExternalLink,
  FileArchive,
  FileCode,
  FileJson,
  FileText,
  Image as ImgIcon,
  Layers,
  Loader2,
  Search,
  Trash2,
  X,
} from 'lucide-react'
import type { Project } from '../types'

interface LibraryModalProps {
  open: boolean
  projects: Project[]
  activeProjectId: string | null
  onSelectProject: (p: Project) => void
  onRefreshProjects: (query?: string) => Promise<void>
  onClose: () => void
}

interface PlannerDay {
  day: number
  date: string
  pages_to_read: number
  page_range: string
  topics: Array<{ title: string; domain: string; pages: number }>
}

function parseFilenameFromHeader(hdr: string | null, fallback: string): string {
  if (!hdr) return fallback
  const utf8 = hdr.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8) {
    try {
      return decodeURIComponent(utf8[1])
    } catch {
      // fall through
    }
  }
  const plain = hdr.match(/filename="([^"]+)"/i)
  return plain ? plain[1] : fallback
}

export const LibraryModal: React.FC<LibraryModalProps> = ({
  open,
  projects,
  activeProjectId,
  onSelectProject,
  onRefreshProjects,
  onClose,
}) => {
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [checkedIds, setCheckedIds] = useState<string[]>([])
  const [bookTitle, setBookTitle] = useState('Master CS Notes Book')
  const [busyBook, setBusyBook] = useState<'book' | 'cheat' | null>(null)
  const [busyExport, setBusyExport] = useState<string | null>(null)
  const [busyPlan, setBusyPlan] = useState(false)
  const [copiedPlan, setCopiedPlan] = useState(false)
  const [confirmDelId, setConfirmDelId] = useState<string | null>(null)
  const [bookResult, setBookResult] = useState<{
    filename: string
    page_count: number
    download_url: string
    inline_url?: string
  } | null>(null)
  const [days, setDays] = useState(5)
  const [plan, setPlan] = useState<PlannerDay[] | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [statusMsg, setStatusMsg] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setErrorMsg(null)
    setStatusMsg(null)
    setConfirmDelId(null)
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return projects
    return projects.filter(
      (p) =>
        p.title.toLowerCase().includes(q) ||
        (p.cs_domain ?? '').toLowerCase().includes(q) ||
        p.tags.some((t) => t.toLowerCase().includes(q)),
    )
  }, [projects, query])

  if (!open) return null

  const toggleId = (id: string) =>
    setCheckedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))

  const allFilteredChecked = filtered.length > 0 && filtered.every((p) => checkedIds.includes(p.id))
  const targetIds = checkedIds.length > 0 ? checkedIds : activeProjectId ? [activeProjectId] : []
  const activeProj = projects.find((p) => p.id === activeProjectId) ?? null

  const runSearch = async (q: string) => {
    setSearching(true)
    setErrorMsg(null)
    try {
      await onRefreshProjects(q)
    } catch (e) {
      setErrorMsg(`Search failed: ${(e as Error).message}`)
    } finally {
      setSearching(false)
    }
  }

  const handleExport = async (fmt: string, label: string) => {
    if (!activeProjectId) return
    setBusyExport(fmt)
    setErrorMsg(null)
    setStatusMsg(null)
    try {
      const res = await fetch(`/api/projects/${activeProjectId}/export/${fmt}`)
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Export failed (HTTP ${res.status})` }))
        setErrorMsg(String(err.detail || `Failed to export ${label}.`))
        return
      }
      const blob = await res.blob()
      const extMap: Record<string, string> = {
        md: '.md',
        html: '.html',
        docx: '.docx',
        png: ' - Pages PNG.zip',
        anki: ' - Flashcards.csv',
        json: '.json',
        zip: '.zip',
      }
      const fallback = `${activeProj?.title || 'notes'}${extMap[fmt] || ''}`
      const filename = parseFilenameFromHeader(res.headers.get('Content-Disposition'), fallback)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 4000)
      setStatusMsg(`Downloaded ${filename}`)
    } catch (e) {
      setErrorMsg(`Export failed: ${(e as Error).message}`)
    } finally {
      setBusyExport(null)
    }
  }

  const buildBook = async (cheatSheetMode: boolean) => {
    if (!targetIds.length) {
      setErrorMsg('Select at least one project first.')
      return
    }
    setBusyBook(cheatSheetMode ? 'cheat' : 'book')
    setBookResult(null)
    setErrorMsg(null)
    setStatusMsg(null)
    try {
      const chosenTitle = cheatSheetMode
        ? (bookTitle.trim() === 'Master CS Notes Book' || !bookTitle.trim()
            ? 'Cheat Sheet of Cheat Sheets'
            : bookTitle.trim())
        : (bookTitle.trim() || 'Master CS Notes Book')
      const res = await fetch('/api/library/master-book', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project_ids: targetIds,
          cheat_sheet_mode: cheatSheetMode,
          title: chosenTitle,
          theme: cheatSheetMode ? 'mono_press' : 'academic_ink',
        }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setErrorMsg(String(data.detail || `Failed to build PDF (HTTP ${res.status}).`))
        return
      }
      setBookResult(data)
      setStatusMsg(`Ready: ${data.filename} (${data.page_count}p)`)
    } catch (e) {
      setErrorMsg(`Merge failed: ${(e as Error).message}`)
    } finally {
      setBusyBook(null)
    }
  }

  const buildPlan = async () => {
    if (!targetIds.length) {
      setErrorMsg('Select at least one project first.')
      return
    }
    setBusyPlan(true)
    setErrorMsg(null)
    setStatusMsg(null)
    try {
      const clampedDays = Math.max(1, Math.min(60, Number(days) || 5))
      setDays(clampedDays)
      const res = await fetch('/api/library/revision-planner', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_ids: targetIds, days: clampedDays }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setErrorMsg(String(data.detail || `Could not build schedule (HTTP ${res.status}).`))
        return
      }
      setPlan(data.schedule || [])
      setStatusMsg(`Generated ${data.days}-day schedule (${data.total_pages}p total)`)
    } catch (e) {
      setErrorMsg(`Planner failed: ${(e as Error).message}`)
    } finally {
      setBusyPlan(false)
    }
  }

  const handleCopyPlan = async () => {
    if (!plan) return
    const md = plan
      .map((d) => `### Day ${d.day} (${d.date}) — ${d.page_range}\n` + d.topics.map((t) => `- ${t.title} (${t.pages}p)`).join('\n'))
      .join('\n\n')
    await navigator.clipboard?.writeText(md)
    setCopiedPlan(true)
    window.setTimeout(() => setCopiedPlan(false), 1600)
  }

  const handleDuplicate = async (pid: string) => {
    setErrorMsg(null)
    try {
      const r = await fetch(`/api/projects/${pid}/duplicate`, { method: 'POST' })
      if (!r.ok) {
        setErrorMsg('Could not duplicate project.')
        return
      }
      await onRefreshProjects()
      setStatusMsg('Project duplicated')
    } catch (e) {
      setErrorMsg(`Duplicate failed: ${(e as Error).message}`)
    }
  }

  const handleDelete = async (pid: string) => {
    if (projects.length <= 1) return
    setErrorMsg(null)
    try {
      const r = await fetch(`/api/projects/${pid}`, { method: 'DELETE' })
      if (!r.ok) {
        setErrorMsg('Could not delete project.')
        return
      }
      setCheckedIds((prev) => prev.filter((x) => x !== pid))
      setConfirmDelId(null)
      await onRefreshProjects()
      setStatusMsg('Project & pages deleted from database')
    } catch (e) {
      setErrorMsg(`Delete failed: ${(e as Error).message}`)
    }
  }

  const exports = [
    ['md', 'Markdown', FileText],
    ['html', 'HTML (single)', FileCode],
    ['docx', 'DOCX', FileText],
    ['png', 'PNG Pages ZIP', ImgIcon],
    ['anki', 'Anki CSV', Layers],
    ['json', 'JSON', FileJson],
    ['zip', 'Project ZIP', FileArchive],
  ] as const

  return (
    <div
      className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-4xl max-h-[86vh] rounded-2xl flex flex-col overflow-hidden text-xs"
        style={{
          background: 'var(--nf-surface)',
          border: '1px solid var(--nf-line)',
          boxShadow: 'var(--nf-shadow-lg)',
          color: 'var(--nf-ink)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          className="px-5 py-3.5 flex items-center justify-between border-b"
          style={{ borderColor: 'var(--nf-line)' }}
        >
          <div className="flex items-center gap-2 text-[14px] font-semibold">
            <BookCopy className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} />
            Library, Exports &amp; Master Notes Book
          </div>
          <button
            onClick={onClose}
            aria-label="Close Library"
            className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
            style={{ color: 'var(--nf-muted)' }}
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Inline feedback banner */}
        {(errorMsg || statusMsg) && (
          <div
            className="mx-4 mt-3 px-3 py-2 rounded-xl text-[11.5px] flex items-center justify-between gap-2"
            style={
              errorMsg
                ? {
                    background: 'rgba(220, 38, 38, 0.1)',
                    border: '1px solid rgba(220, 38, 38, 0.35)',
                    color: '#DC2626',
                  }
                : {
                    background: 'var(--nf-accent-soft)',
                    border: '1px solid var(--nf-line)',
                    color: 'var(--nf-accent)',
                  }
            }
          >
            <span className="flex items-center gap-1.5 min-w-0 truncate">
              {errorMsg ? <AlertCircle className="w-3.5 h-3.5 shrink-0" /> : <Check className="w-3.5 h-3.5 shrink-0" />}
              <span className="truncate">{errorMsg || statusMsg}</span>
            </span>
            <button
              onClick={() => {
                setErrorMsg(null)
                setStatusMsg(null)
              }}
              className="opacity-70 hover:opacity-100"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        )}

        <div className="flex-1 flex flex-col md:flex-row min-h-0">
          {/* Left: Searchable FTS5 Library */}
          <div
            className="flex-1 md:border-r p-3.5 flex flex-col min-h-0 gap-2.5"
            style={{ borderColor: 'var(--nf-line)' }}
          >
            <div className="flex gap-2">
              <div
                className="flex-1 flex items-center gap-2 rounded-xl px-3 py-1.5"
                style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
              >
                <Search className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--nf-muted)' }} />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') void runSearch(query)
                  }}
                  placeholder="Full-text search all notes (Enter for FTS5)…"
                  className="w-full bg-transparent text-xs focus:outline-none"
                  style={{ color: 'var(--nf-ink)' }}
                />
                {query && (
                  <button
                    onClick={() => {
                      setQuery('')
                      void runSearch('')
                    }}
                    title="Clear search"
                    style={{ color: 'var(--nf-muted)' }}
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
              <button
                onClick={() => void runSearch(query)}
                disabled={searching}
                className="px-3.5 py-1.5 rounded-xl text-[11.5px] font-medium inline-flex items-center gap-1.5 nf-transition hover:opacity-90 disabled:opacity-50"
                style={{
                  background: 'var(--nf-bg)',
                  border: '1px solid var(--nf-line)',
                  color: 'var(--nf-ink)',
                }}
              >
                {searching && <Loader2 className="w-3 h-3 animate-spin" />}
                Search
              </button>
            </div>

            <div className="flex items-center justify-between text-[10.5px] px-0.5" style={{ color: 'var(--nf-muted)' }}>
              <button
                onClick={() =>
                  setCheckedIds(allFilteredChecked ? [] : filtered.map((p) => p.id))
                }
                className="hover:underline font-medium"
                style={{ color: 'var(--nf-accent)' }}
              >
                {allFilteredChecked ? 'Clear selection' : `Select all (${filtered.length})`}
              </button>
              <span>
                {checkedIds.length > 0 ? `${checkedIds.length} selected for merge/planner` : 'Check projects to merge'}
              </span>
            </div>

            <div className="flex-1 overflow-y-auto space-y-1.5 pr-1">
              {filtered.length === 0 ? (
                <div className="text-center py-10 text-xs" style={{ color: 'var(--nf-muted)' }}>
                  No matching projects found.
                </div>
              ) : (
                filtered.map((p) => {
                  const isActive = p.id === activeProjectId
                  const isChk = checkedIds.includes(p.id)
                  const confirming = confirmDelId === p.id
                  return (
                    <div
                      key={p.id}
                      className="rounded-xl p-2.5 flex items-center gap-2.5 nf-transition"
                      style={{
                        background: isActive ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                        border: `1px solid ${isActive ? 'var(--nf-accent)' : 'var(--nf-line)'}`,
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={isChk}
                        onChange={() => toggleId(p.id)}
                        className="accent-[var(--nf-accent)] shrink-0 cursor-pointer"
                      />
                      <button
                        onClick={() => {
                          onSelectProject(p)
                          onClose()
                        }}
                        className="flex-1 text-left min-w-0"
                      >
                        <div className="font-semibold truncate" style={{ color: 'var(--nf-ink)' }}>
                          {p.title}
                        </div>
                        <div
                          className="text-[10px] flex gap-2 mt-0.5 font-mono"
                          style={{ color: 'var(--nf-muted)' }}
                        >
                          <span className="uppercase font-semibold" style={{ color: 'var(--nf-accent)' }}>
                            {p.cs_domain || 'general'}
                          </span>
                          <span>{p.word_count}w</span>
                          {p.page_count ? <span>{p.page_count}p</span> : null}
                        </div>
                      </button>

                      {confirming ? (
                        <div className="flex items-center gap-1 shrink-0">
                          <button
                            onClick={() => void handleDelete(p.id)}
                            className="px-2 py-0.5 rounded-md text-[10px] font-semibold text-white bg-rose-600 hover:bg-rose-500"
                          >
                            Delete
                          </button>
                          <button
                            onClick={() => setConfirmDelId(null)}
                            className="px-1.5 py-0.5 rounded-md text-[10px]"
                            style={{ color: 'var(--nf-muted)' }}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <>
                          <button
                            onClick={() => void handleDuplicate(p.id)}
                            title="Duplicate project"
                            className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
                            style={{ color: 'var(--nf-muted)' }}
                          >
                            <Copy className="w-3.5 h-3.5" />
                          </button>
                          <button
                            onClick={() => setConfirmDelId(p.id)}
                            disabled={projects.length <= 1}
                            title="Delete project"
                            className="p-1.5 rounded-lg hover:bg-rose-500/10 hover:text-rose-600 disabled:opacity-25 nf-transition"
                            style={{ color: 'var(--nf-muted)' }}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  )
                })
              )}
            </div>
          </div>

          {/* Right: Active Exports + Master Book + Revision Planner */}
          <div className="w-full md:w-[340px] shrink-0 p-3.5 overflow-y-auto space-y-4">
            {/* Exports for Active Project */}
            <div className="space-y-2">
              <div
                className="font-semibold text-[10.5px] uppercase tracking-wider"
                style={{ color: 'var(--nf-muted)' }}
              >
                Export Active Project
              </div>
              {activeProjectId ? (
                <div className="grid grid-cols-2 gap-1.5">
                  {exports.map(([fmt, label, Icon]) => {
                    const isBusy = busyExport === fmt
                    return (
                      <button
                        key={fmt}
                        disabled={Boolean(busyExport)}
                        onClick={() => void handleExport(fmt, label)}
                        className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-xl font-medium nf-transition hover:opacity-90 disabled:opacity-50 text-left"
                        style={{
                          background: 'var(--nf-bg)',
                          border: '1px solid var(--nf-line)',
                          color: 'var(--nf-ink)',
                        }}
                      >
                        {isBusy ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" style={{ color: 'var(--nf-accent)' }} />
                        ) : (
                          <Icon className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--nf-accent)' }} />
                        )}
                        <span className="truncate">{label}</span>
                      </button>
                    )
                  })}
                </div>
              ) : (
                <div style={{ color: 'var(--nf-muted)' }}>No project selected.</div>
              )}
            </div>

            {/* Master Book / Cheat Sheet of Cheat Sheets */}
            <div
              className="space-y-2 pt-3 border-t"
              style={{ borderColor: 'var(--nf-line)' }}
            >
              <div
                className="font-semibold text-[10.5px] uppercase tracking-wider"
                style={{ color: 'var(--nf-muted)' }}
              >
                Merge Selected ({targetIds.length})
              </div>
              <input
                value={bookTitle}
                onChange={(e) => setBookTitle(e.target.value)}
                placeholder="Book PDF title…"
                className="w-full rounded-xl px-3 py-1.5 text-[11.5px] focus:outline-none"
                style={{
                  background: 'var(--nf-bg)',
                  border: '1px solid var(--nf-line)',
                  color: 'var(--nf-ink)',
                }}
              />
              <button
                disabled={Boolean(busyBook) || !targetIds.length}
                onClick={() => void buildBook(false)}
                className="w-full py-2 rounded-xl font-semibold flex items-center justify-center gap-1.5 text-white nf-transition hover:opacity-90 disabled:opacity-45"
                style={{ background: 'var(--nf-accent)' }}
              >
                {busyBook === 'book' ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <BookCopy className="w-3.5 h-3.5" />
                )}
                Master Notes Book PDF
              </button>
              <button
                disabled={Boolean(busyBook) || !targetIds.length}
                onClick={() => void buildBook(true)}
                className="w-full py-2 rounded-xl font-semibold flex items-center justify-center gap-1.5 nf-transition hover:opacity-90 disabled:opacity-45"
                style={{
                  background: 'var(--nf-bg)',
                  border: '1px solid var(--nf-line)',
                  color: 'var(--nf-ink)',
                }}
              >
                {busyBook === 'cheat' && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Cheat Sheet of Cheat Sheets (3-Col)
              </button>
              {bookResult && (
                <div
                  className="rounded-xl p-2.5 space-y-1.5"
                  style={{
                    background: 'var(--nf-accent-soft)',
                    border: '1px solid var(--nf-accent)',
                  }}
                >
                  <div className="font-semibold text-[11.5px] truncate" style={{ color: 'var(--nf-ink)' }}>
                    {bookResult.filename}{' '}
                    <span className="font-mono font-normal" style={{ color: 'var(--nf-muted)' }}>
                      ({bookResult.page_count}p)
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <a
                      href={bookResult.inline_url || `${bookResult.download_url}?inline=1`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex-1 inline-flex items-center justify-center gap-1 py-1 rounded-lg text-[11px] font-semibold nf-transition hover:opacity-90"
                      style={{
                        background: 'var(--nf-surface)',
                        border: '1px solid var(--nf-line)',
                        color: 'var(--nf-ink)',
                      }}
                    >
                      <ExternalLink className="w-3 h-3" /> Open
                    </a>
                    <a
                      href={bookResult.download_url}
                      download={bookResult.filename}
                      className="flex-1 inline-flex items-center justify-center gap-1 py-1 rounded-lg text-[11px] font-semibold text-white nf-transition hover:opacity-90"
                      style={{ background: 'var(--nf-accent)' }}
                    >
                      <Download className="w-3 h-3" /> Download
                    </a>
                  </div>
                </div>
              )}
            </div>

            {/* Revision Planner */}
            <div
              className="space-y-2 pt-3 border-t"
              style={{ borderColor: 'var(--nf-line)' }}
            >
              <div className="flex items-center justify-between">
                <span
                  className="font-semibold text-[10.5px] uppercase tracking-wider flex items-center gap-1.5"
                  style={{ color: 'var(--nf-muted)' }}
                >
                  <CalendarDays className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} />
                  Revision Planner
                </span>
                <label className="flex items-center gap-1 text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>
                  Days
                  <input
                    type="number"
                    min={1}
                    max={60}
                    value={days}
                    onChange={(e) => setDays(Math.max(1, Math.min(60, Number(e.target.value) || 1)))}
                    className="w-12 rounded-lg px-1.5 py-0.5 text-center font-mono focus:outline-none"
                    style={{
                      background: 'var(--nf-bg)',
                      border: '1px solid var(--nf-line)',
                      color: 'var(--nf-ink)',
                    }}
                  />
                </label>
              </div>
              <button
                disabled={busyPlan || !targetIds.length}
                onClick={() => void buildPlan()}
                className="w-full py-2 rounded-xl font-semibold flex items-center justify-center gap-1.5 nf-transition hover:opacity-90 disabled:opacity-45"
                style={{
                  background: 'var(--nf-accent-soft)',
                  border: '1px solid var(--nf-accent)',
                  color: 'var(--nf-accent)',
                }}
              >
                {busyPlan && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Generate {days}-Day Study Schedule
              </button>
              {plan && (
                <div className="space-y-1.5">
                  <div className="flex justify-end">
                    <button
                      onClick={() => void handleCopyPlan()}
                      className="inline-flex items-center gap-1 text-[10.5px] font-medium hover:underline"
                      style={{ color: 'var(--nf-accent)' }}
                    >
                      {copiedPlan ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                      {copiedPlan ? 'Copied Markdown' : 'Copy schedule'}
                    </button>
                  </div>
                  <div className="space-y-1.5 max-h-44 overflow-y-auto pr-0.5">
                    {plan.map((d) => (
                      <div
                        key={d.day}
                        className="rounded-xl p-2 text-[10.5px]"
                        style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
                      >
                        <div className="flex justify-between font-semibold" style={{ color: 'var(--nf-accent)' }}>
                          <span>Day {d.day} · {d.date}</span>
                          <span className="font-mono">{d.page_range}</span>
                        </div>
                        <div className="mt-0.5" style={{ color: 'var(--nf-ink)' }}>
                          {d.topics.map((t) => `${t.title} (${t.pages}p)`).join(', ')}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
