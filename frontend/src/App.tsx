import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import 'katex/dist/katex.min.css'
import 'highlight.js/styles/github-dark.css'
import '@fontsource/source-serif-4/400.css'
import '@fontsource/source-serif-4/600.css'
import '@fontsource/space-grotesk/500.css'
import '@fontsource/space-grotesk/700.css'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/600.css'
import '@fontsource/ibm-plex-mono/400.css'
import '@fontsource/poppins/600.css'
import '@fontsource/noto-sans-devanagari/400.css'
import '@fontsource/noto-sans-devanagari/700.css'
import {
  ChevronDown,
  ChevronUp,
  PanelLeft,
  PanelRightOpen,
  Settings,
  Trash2,
  Upload,
} from 'lucide-react'
import {
  appendProjectMessage,
  cancelStream,
  createProject,
  deleteProject,
  deleteSource,
  directDesign,
  duplicateProject,
  exportPdf,
  fetchProjectBundle,
  fetchSystemStatus,
  fetchTelemetry,
  lintPdfDocument,
  listProjects,
  patchSettings,
  runSourceVision,
  saveDesignOverride,
  saveDocument,
  streamChat,
  unloadGpuModels,
  updateProject,
  updateSource,
  uploadSourceFile,
} from './api'
import type { StageState } from './components/AgentTimeline'
import { CommandPalette, type PaletteAction } from './components/CommandPalette'
import { Composer } from './components/Composer'
import { DesignCard } from './components/DesignCard'
import { DocumentPanel } from './components/DocumentPanel'
import { VersionHistoryModal, type VersionItem } from './components/ElementToolbar'
import { ClarifyCard, type ClarifyOption } from './components/ClarifyCard'
import {
  LengthAdvisorCard,
  type AdvisorData,
  type AdvisorDecision,
} from './components/LengthAdvisorCard'
import { LibraryModal } from './components/LibraryModal'
import { DocumentChipCard, ProgressCard } from './components/ProgressCard'
import { SettingsModal } from './components/SettingsModal'
import { Sidebar } from './components/Sidebar'
import { StatusPopover } from './components/StatusPopover'
import type {
  AppSettings,
  ChatMessage,
  DesignDecision,
  IncludeMode,
  LintResult,
  PdfLayout,
  Project,
  SourceItem,
  SpeedPreset,
  SystemStatus,
} from './types'

const EXAMPLE_CHIPS = [
  {
    label: 'Binary search outline (DSA)',
    text: 'Binary search outline: intuition, sorted invariant, iterative vs recursive template, time/space complexity, off-by-one edge cases, and lower_bound / upper_bound variations.',
  },
  {
    label: 'ML lecture notes (KaTeX + diagrams)',
    text: 'Explain logistic regression and gradient descent with intuition first, binary cross-entropy loss formula with all symbols defined, regularization (L1/L2), overfitting vs underfitting, and minimal scikit-learn code.',
  },
  {
    label: 'System design URL shortener',
    text: 'Design a scalable URL shortener (HLD): functional & non-functional requirements, line-by-line capacity math for 100M writes/month, API endpoints, schema, architecture diagram, Redis caching, sharding, and CAP trade-offs.',
  },
]

const UserBubble: React.FC<{ content: string; onDelete?: () => void }> = ({ content, onDelete }) => {
  const isLong = content.length > 280 || content.split('\n').length > 5
  const [expanded, setExpanded] = useState(false)
  const previewText =
    isLong && !expanded
      ? content.slice(0, 260).trimEnd() + '…'
      : content
  return (
    <div className="group flex items-start justify-end gap-1.5">
      {onDelete && (
        <button
          onClick={onDelete}
          title="Delete message from database"
          aria-label="Delete message"
          className="opacity-0 group-hover:opacity-100 focus:opacity-100 mt-1.5 p-1 rounded-md hover:bg-rose-500/10 text-rose-600 nf-transition"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      )}
      <div
        className="max-w-[88%] rounded-2xl px-4 py-2.5 text-[13.5px] leading-relaxed whitespace-pre-wrap break-words"
        style={{
          background: 'var(--nf-user-bubble)',
          color: 'var(--nf-ink)',
        }}
      >
        <div>{previewText}</div>
        {isLong && (
          <button
            onClick={() => setExpanded((e) => !e)}
            className="mt-1.5 inline-flex items-center gap-1 text-[11.5px] font-medium nf-transition"
            style={{ color: 'var(--nf-accent)' }}
          >
            {expanded ? (
              <>
                <ChevronUp className="w-3.5 h-3.5" /> Show less
              </>
            ) : (
              <>
                <ChevronDown className="w-3.5 h-3.5" /> Show more
              </>
            )}
          </button>
        )}
      </div>
    </div>
  )
}

function isLegacyDocumentMessage(m: ChatMessage): boolean {
  const stats = (m.stats_json ?? {}) as Record<string, unknown>
  if (stats.is_document === true) return true
  if (m.role !== 'assistant') return false
  // Legacy M1-M6 safeguard: never dump full Markdown documents into chat bubbles
  return m.content.trimStart().startsWith('# ') && m.content.length > 400
}

function extractH1Title(md: string, fallback: string): string {
  const m = md.match(/^#\s+(.+)$/m)
  return m ? m[1].trim().slice(0, 120) : fallback
}

import { type AuthUser, navigate } from './utils/authClient'

export default function App({
  authUser,
  onLogout,
  onOpenOnboarding,
}: {
  authUser?: AuthUser | null
  onLogout?: () => void
  onOpenOnboarding?: () => void
} = {}) {
  const [status, setStatus] = useState<SystemStatus | null>(null)
  const [projects, setProjects] = useState<Project[]>([])
  const [activeProject, setActiveProject] = useState<Project | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sources, setSources] = useState<SourceItem[]>([])
  const [markdown, setMarkdown] = useState('')
  const [pageCount, setPageCount] = useState<number | null>(null)

  // Undo / Redo stack
  const [undoStack, setUndoStack] = useState<string[]>([])
  const [redoStack, setRedoStack] = useState<string[]>([])

  // UI chrome state
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [docPanelOpen, setDocPanelOpen] = useState(false)
  const [docPanelWidthPct, setDocPanelWidthPct] = useState(58)
  const [statusOpen, setStatusOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [libraryOpen, setLibraryOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [versionsOpen, setVersionsOpen] = useState(false)
  const [versions, setVersions] = useState<VersionItem[]>([])
  const [diffText, setDiffText] = useState('')
  const [draggingFiles, setDraggingFiles] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  // Composer controls
  const [input, setInput] = useState('')
  const [selectedMode, setSelectedMode] = useState('auto')
  const [lengthPref, setLengthPref] = useState<'auto' | 'cheat_sheet' | 'standard' | 'deep_dive'>('auto')
  const [qaMode, setQaMode] = useState(false)
  const [skipAiFormat, setSkipAiFormat] = useState(false)

  // Document design controls
  const [selectedTheme, setSelectedTheme] = useState('auto')
  const [layout, setLayout] = useState<PdfLayout>('flowing')
  const [codeTheme, setCodeTheme] = useState<'dark' | 'light'>('dark')
  const [designDecision, setDesignDecision] = useState<DesignDecision | null>(null)
  const [lintResult, setLintResult] = useState<LintResult | null>(null)
  const [exporting, setExporting] = useState(false)

  // Active generation / pipeline state
  const [generating, setGenerating] = useState(false)
  const [starting, setStarting] = useState(false)
  const [stagedSourceIds, setStagedSourceIds] = useState<string[]>([])
  const [stages, setStages] = useState<StageState[]>([])
  const [advisorData, setAdvisorData] = useState<AdvisorData | null>(null)
  const [clarifyDonePrompt, setClarifyDonePrompt] = useState<string>('')
  const [clarifyChoiceLabel, setClarifyChoiceLabel] = useState<string>('')
  const [pendingPrompt, setPendingPrompt] = useState('')
  const [selectedElementMd, setSelectedElementMd] = useState<string | null>(null)
  const [editBusy, setEditBusy] = useState(false)
  const [editAction, setEditAction] = useState<string>('')
  const [editError, setEditError] = useState<string | null>(null)
  const [activeCardMsgId, setActiveCardMsgId] = useState<string | null>(null)
  const [loadingCardMsgId, setLoadingCardMsgId] = useState<string | null>(null)
  const [titleDraft, setTitleDraft] = useState('')
  const [showImgOffer, setShowImgOffer] = useState(false)
  const [offerCount, setOfferCount] = useState<'auto' | number>('auto')
  const [illustrating, setIllustrating] = useState(false)

  const abortRef = useRef<AbortController | null>(null)
  const reqIdRef = useRef<string | null>(null)
  const sendLockRef = useRef(false)
  const chatEndRef = useRef<HTMLDivElement | null>(null)

  const settings: AppSettings | null = status?.settings ?? null

  const showToast = useCallback((msg: string) => {
    setToast(msg)
    window.setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 2800)
  }, [])

  // Apply UI theme (Light warm paper / Dark warm charcoal / System) & custom accent instantly
  useEffect(() => {
    const apply = () => {
      const pref = settings?.ui_theme ?? 'light'
      const resolved =
        pref === 'system'
          ? window.matchMedia('(prefers-color-scheme: dark)').matches
            ? 'dark'
            : 'light'
          : pref === 'dark'
            ? 'dark'
            : 'light'
      document.documentElement.setAttribute('data-ui-theme', resolved)
      const rootStyle = document.documentElement.style
      const hex = (settings?.ui_accent || '').trim()
      const m3 = hex.match(/^#([0-9a-fA-F]{3})$/)
      const m6 = hex.match(/^#([0-9a-fA-F]{6})$/)
      const fullHex = m6
        ? m6[1]
        : m3
          ? m3[1]
              .split('')
              .map((c) => c + c)
              .join('')
          : ''
      if (fullHex) {
        const r = parseInt(fullHex.slice(0, 2), 16)
        const g = parseInt(fullHex.slice(2, 4), 16)
        const b = parseInt(fullHex.slice(4, 6), 16)
        const softAlpha = resolved === 'dark' ? 0.16 : 0.11
        // Relative luminance for automatic crisp button/badge text contrast
        const lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
        rootStyle.setProperty('--nf-accent', `#${fullHex}`)
        rootStyle.setProperty('--nf-accent-soft', `rgba(${r}, ${g}, ${b}, ${softAlpha})`)
        rootStyle.setProperty('--nf-accent-ink', lum > 0.6 ? '#1C1B19' : '#FFFFFF')
      } else {
        rootStyle.removeProperty('--nf-accent')
        rootStyle.removeProperty('--nf-accent-soft')
        rootStyle.removeProperty('--nf-accent-ink')
      }
    }
    apply()
    if (settings?.ui_theme === 'system') {
      const mq = window.matchMedia('(prefers-color-scheme: dark)')
      mq.addEventListener('change', apply)
      return () => mq.removeEventListener('change', apply)
    }
  }, [settings?.ui_theme, settings?.ui_accent])

  const loadProject = useCallback(async (projectId: string) => {
    const bundle = await fetchProjectBundle(projectId)
    setActiveProject(bundle.project)
    setTitleDraft(bundle.project.title)
    setMessages(bundle.messages)
    setSources(bundle.sources)
    setStagedSourceIds([])
    setActiveCardMsgId(null)
    const md = bundle.document?.markdown ?? ''
    setMarkdown(md)
    setPageCount(bundle.document?.page_count ?? null)
    setUndoStack([])
    setRedoStack([])
    setAdvisorData(null)
    setStages([])
    setLintResult(null)
    setShowImgOffer(false)
    if (bundle.project.theme && bundle.project.theme !== 'auto') {
      setSelectedTheme(bundle.project.theme)
    } else {
      setSelectedTheme('parchment')
    }
    // Check last assistant message for saved Design Director metadata
    const lastDocMsg = [...bundle.messages].reverse().find((m) => (m.stats_json as Record<string, unknown>)?.design)
    if (lastDocMsg) {
      const st = lastDocMsg.stats_json as Record<string, unknown>
      setDesignDecision(st.design as DesignDecision)
      if (st.lint) setLintResult(st.lint as LintResult)
    } else {
      setDesignDecision(null)
    }
    setDocPanelOpen(Boolean(md.trim()))
  }, [])

  const refreshStatus = useCallback(async () => {
    try {
      const s = await fetchSystemStatus()
      setStatus(s)
    } catch {
      // Backend temporarily offline
    }
  }, [])

  const refreshProjects = useCallback(async (q?: string) => {
    const url = q ? `/api/projects?q=${encodeURIComponent(q)}` : '/api/projects'
    const res = await fetch(url)
    if (res.ok) setProjects(await res.json())
  }, [])

  // Initial load
  useEffect(() => {
    ;(async () => {
      try {
        const [st, projs] = await Promise.all([fetchSystemStatus(), listProjects()])
        setStatus(st)
        setProjects(projs)
        setCodeTheme(st.settings.code_theme ?? 'dark')
        if (projs.length > 0) {
          await loadProject(projs[0].id)
        } else {
          const created = await createProject('Untitled Notes')
          setProjects([created])
          await loadProject(created.id)
        }
      } catch {
        showToast('Could not connect to NoteForge backend on port 8000.')
      }
    })()
  }, [loadProject, showToast])

  // Gentle telemetry polling
  useEffect(() => {
    const id = window.setInterval(async () => {
      try {
        const snap = await fetchTelemetry()
        setStatus((prev) => (prev ? { ...prev, telemetry: snap } : prev))
      } catch {
        // ignore poll error
      }
    }, 5000)
    return () => window.clearInterval(id)
  }, [])

  // Global keyboard shortcuts (Ctrl+K, Ctrl+V screenshot paste)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((p) => !p)
      }
    }
    const onPaste = async (e: ClipboardEvent) => {
      if (!activeProject) return
      const items = e.clipboardData?.items
      if (!items) return
      for (const item of Array.from(items)) {
        if (item.type.startsWith('image/')) {
          const f = item.getAsFile()
          if (f) {
            e.preventDefault()
            try {
              const res = await uploadSourceFile(activeProject.id, f, false)
              setSources((s) => [...s, res.source, ...(res.children ?? [])])
              setStagedSourceIds((prev) => (prev.includes(res.source.id) ? prev : [...prev, res.source.id]))
              showToast(`Pasted image: ${res.source.filename}`)
            } catch (err) {
              showToast(`Image paste failed: ${(err as Error).message}`)
            }
          }
        }
      }
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('paste', onPaste)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('paste', onPaste)
    }
  }, [activeProject, showToast])

  // Scroll chat to bottom on new message
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, advisorData, stages.length])

  const handlePatchSettings = useCallback(
    async (patch: Partial<AppSettings>) => {
      try {
        const updated = await patchSettings(patch)
        setStatus((prev) => (prev ? { ...prev, settings: updated } : prev))
        if (patch.code_theme) setCodeTheme(patch.code_theme)
        if (patch.default_layout) setLayout(patch.default_layout)
      } catch (err) {
        showToast(`Setting save failed: ${(err as Error).message}`)
      }
    },
    [showToast],
  )

  const handleChangeMarkdown = useCallback(
    (next: string) => {
      setUndoStack((u) => [...u.slice(-29), markdown])
      setRedoStack([])
      setMarkdown(next)
      if (activeProject) {
        saveDocument(activeProject.id, next, 'Manual edit').catch(() => {})
      }
    },
    [markdown, activeProject],
  )

  const handleUndo = () => {
    if (undoStack.length === 0) return
    const prev = undoStack[undoStack.length - 1]
    setUndoStack((u) => u.slice(0, -1))
    setRedoStack((r) => [...r, markdown])
    setMarkdown(prev)
    if (activeProject) saveDocument(activeProject.id, prev, 'Undo').catch(() => {})
  }

  const handleRedo = () => {
    if (redoStack.length === 0) return
    const next = redoStack[redoStack.length - 1]
    setRedoStack((r) => r.slice(0, -1))
    setUndoStack((u) => [...u, markdown])
    setMarkdown(next)
    if (activeProject) saveDocument(activeProject.id, next, 'Redo').catch(() => {})
  }

  // Item 8: Auto-delete empty projects when navigating away (only if >1 project exists)
  const cleanupEmptyProjectIfLeaving = useCallback(
    async (leavingId?: string | null) => {
      if (!leavingId || !activeProject || leavingId === activeProject.id) return
      const isEmpty =
        messages.length === 0 &&
        !markdown.trim() &&
        sources.length === 0 &&
        projects.length > 1
      if (!isEmpty) return
      const delId = activeProject.id
      setProjects((prev) => prev.filter((p) => p.id !== delId))
      await deleteProject(delId).catch(() => {})
    },
    [activeProject, messages.length, markdown, sources.length, projects.length],
  )

  const handleSelectProject = useCallback(
    async (projectId: string) => {
      await cleanupEmptyProjectIfLeaving(projectId)
      await loadProject(projectId)
    },
    [cleanupEmptyProjectIfLeaving, loadProject],
  )

  const handleNewProject = async () => {
    const prevEmptyId =
      activeProject && messages.length === 0 && !markdown.trim() && sources.length === 0
        ? activeProject.id
        : null
    if (prevEmptyId && projects.length >= 1) {
      // Reuse current empty project instead of creating clutter!
      setDocPanelOpen(false)
      setInput('')
      setAdvisorData(null)
      return
    }
    const p = await createProject('Untitled Notes')
    setProjects((prev) => [p, ...prev])
    await loadProject(p.id)
    setDocPanelOpen(false)
    setInput('')
  }

  const handleRenameProject = async (id: string, newTitle: string) => {
    const updated = await updateProject(id, { title: newTitle })
    setProjects((prev) => prev.map((p) => (p.id === id ? updated : p)))
    if (activeProject?.id === id) {
      setActiveProject(updated)
      setTitleDraft(updated.title)
    }
  }

  const handleDuplicateProject = async (id: string) => {
    const copy = await duplicateProject(id)
    setProjects((prev) => [copy, ...prev])
    await loadProject(copy.id)
    showToast(`Duplicated "${copy.title}"`)
  }

  const handleDeleteProject = async (id: string) => {
    await deleteProject(id)
    const remaining = projects.filter((p) => p.id !== id)
    setProjects(remaining)
    if (activeProject?.id === id) {
      if (remaining.length > 0) await loadProject(remaining[0].id)
      else await handleNewProject()
    }
  }

  const handleAttachFiles = async (files: FileList) => {
    if (!activeProject) return
    for (const file of Array.from(files)) {
      try {
        const res = await uploadSourceFile(activeProject.id, file, false)
        const added = [res.source, ...(res.children ?? [])]
        setSources((prev) => [...prev, ...added])
        // Item 5: stage newly attached files in composer chips above text box until sent
        setStagedSourceIds((prev) => [...prev, res.source.id])
        showToast(`Attached ${res.source.filename}`)
      } catch (err) {
        showToast(`Upload failed: ${(err as Error).message}`)
      }
    }
  }

  const handleUpdateSource = async (id: string, patch: { caption?: string; include_mode?: IncludeMode }) => {
    const updated = await updateSource(id, patch)
    setSources((prev) => prev.map((s) => (s.id === id ? updated : s)))
  }

  const handleDeleteSource = async (id: string) => {
    await deleteSource(id)
    setSources((prev) => prev.filter((s) => s.id !== id))
    setStagedSourceIds((prev) => prev.filter((x) => x !== id))
  }

  const handleRunVision = async (id: string) => {
    showToast('Running Vision OCR…')
    try {
      const res = await runSourceVision(id)
      setSources((prev) => prev.map((s) => (s.id === id ? res.source : s)))
      showToast('Vision OCR complete (GPU offloaded)')
      refreshStatus()
    } catch (err) {
      showToast(`Vision OCR failed: ${(err as Error).message}`)
    }
  }

  const handleOpenChatCard = async (m: ChatMessage) => {
    if (!activeProject) return
    // Optimistic pre-reload fallback: never send a non-DB temporary ID to the backend (avoids 404 Message not found)
    if (!m.id.startsWith('msg_')) {
      setDocPanelOpen(true)
      setActiveCardMsgId(m.id)
      return
    }
    setLoadingCardMsgId(m.id)
    try {
      const r = await fetch(`/api/projects/${activeProject.id}/messages/${m.id}/document`)
      if (!r.ok) {
        const err = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }))
        showToast(String(err.detail || 'Could not load that chat document.'))
        return
      }
      const snap = await r.json()
      setMarkdown(snap.markdown || '')
      setPageCount(snap.page_count ?? null)
      setActiveCardMsgId(m.id)
      if (snap.theme && snap.theme !== 'auto') {
        setSelectedTheme(snap.theme)
      }
      if (snap.layout) setLayout(snap.layout as PdfLayout)
      if (snap.code_theme === 'light' || snap.code_theme === 'dark') setCodeTheme(snap.code_theme)
      setDocPanelOpen(true)
      showToast(
        snap.is_latest
          ? `Opened "${snap.doc_title}"`
          : `Viewing earlier note: "${snap.doc_title}"`,
      )
    } catch (e) {
      showToast(`Failed to open card: ${(e as Error).message}`)
    } finally {
      setLoadingCardMsgId(null)
    }
  }

  const handleExportChatCard = async (m: ChatMessage) => {
    if (!activeProject) return
    if (!m.id.startsWith('msg_')) {
      await handleExportPdf()
      return
    }
    setLoadingCardMsgId(m.id)
    try {
      const r = await fetch(`/api/projects/${activeProject.id}/messages/${m.id}/document`)
      if (!r.ok) {
        const err = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }))
        showToast(String(err.detail || 'Could not load that chat PDF.'))
        return
      }
      const snap = await r.json()
      const res = await exportPdf({
        project_id: activeProject.id,
        markdown: snap.markdown,
        persist: Boolean(snap.is_latest),
        title: snap.doc_title,
        theme: snap.theme && snap.theme !== 'auto' ? snap.theme : (selectedTheme === 'auto' ? 'parchment' : selectedTheme),
        layout: (snap.layout as PdfLayout) || layout,
        code_theme: snap.code_theme === 'light' || snap.code_theme === 'dark' ? snap.code_theme : codeTheme,
        page_size: 'A4',
        quality: (settings?.pdf_quality as 'screen' | 'print' | 'small') ?? 'print',
        include_cover: settings?.pdf_include_cover ?? true,
        include_toc: settings?.pdf_include_toc ?? true,
        include_glossary: false,
        include_formula_sheet: false,
        include_top_ten: false,
        include_key_dates: false,
        include_selftest: false,
        include_srs: false,
        include_qr: false,
        colorblind_safe: false,
        pdfa_best_effort: false,
      })
      const a = document.createElement('a')
      a.href = res.download_url
      a.download = res.filename
      a.rel = 'noopener'
      document.body.appendChild(a)
      a.click()
      a.remove()
      showToast(`Exported "${res.filename}" (${res.page_count}p)`)
    } catch (e) {
      showToast(`Export failed: ${(e as Error).message}`)
    } finally {
      setLoadingCardMsgId(null)
    }
  }

  const handleExportPdf = async (overrideTheme?: string, overrideLayout?: PdfLayout, overrideCode?: 'dark' | 'light') => {
    if (!activeProject || !markdown.trim()) return
    setExporting(true)
    try {
      const themeToUse = overrideTheme ?? (selectedTheme === 'auto' ? 'parchment' : selectedTheme)
      const res = await exportPdf({
        project_id: activeProject.id,
        markdown,
        title: activeProject.title,
        theme: themeToUse,
        layout: overrideLayout ?? layout,
        code_theme: overrideCode ?? codeTheme,
        page_size: 'A4',
        quality: settings?.pdf_quality ?? 'print',
        include_cover: settings?.pdf_include_cover ?? true,
        include_toc: settings?.pdf_include_toc ?? true,
        include_glossary: false,
        include_formula_sheet: false,
        include_top_ten: false,
        include_key_dates: false,
        include_selftest: false,
        include_srs: false,
        include_qr: false,
        colorblind_safe: false,
        author: settings?.pdf_author || undefined,
        pdfa_best_effort: false,
      })
      setPageCount(res.page_count)
      if (res.lint) setLintResult(res.lint)
      showToast(`Exported ${res.filename} (${res.page_count}p · ${res.size_kb} KB)`)
      // Use an anchor download click instead of async window.open() so popup blockers never block the PDF!
      const a = document.createElement('a')
      a.href = res.download_url
      a.download = res.filename
      a.rel = 'noopener'
      document.body.appendChild(a)
      a.click()
      a.remove()
    } catch (err) {
      showToast(`Export failed: ${(err as Error).message}`)
    } finally {
      setExporting(false)
    }
  }

  const handleExportFormat = (fmt: 'md' | 'html' | 'docx' | 'pptx' | 'png' | 'anki' | 'json' | 'zip') => {
    if (!activeProject) return
    window.open(`/api/projects/${activeProject.id}/export/${fmt}`, '_blank')
  }

  const handleRunLint = async () => {
    if (!activeProject || !markdown.trim()) return
    showToast('Running PDF Lint…')
    try {
      const res = await lintPdfDocument({
        project_id: activeProject.id,
        markdown,
        title: activeProject.title,
        theme: selectedTheme === 'auto' ? 'parchment' : selectedTheme,
        layout,
        include_cover: settings?.pdf_include_cover ?? true,
        include_toc: settings?.pdf_include_toc ?? true,
      })
      setLintResult(res)
      showToast(res.passed ? `PDF Lint PASSED (${res.page_count}p)` : `PDF Lint found ${res.warnings.length} warning(s)`)
    } catch (err) {
      showToast(`Lint failed: ${(err as Error).message}`)
    }
  }

  const handleStop = async () => {
    abortRef.current?.abort()
    if (reqIdRef.current) {
      await cancelStream(reqIdRef.current).catch(() => {})
    }
    setGenerating(false)
  }

  const runPipeline = async (promptText: string, decision: AdvisorDecision) => {
    if (!activeProject || !settings) return
    if (sendLockRef.current || generating) return
    sendLockRef.current = true
    setStarting(true)
    setAdvisorData(null)
    setShowImgOffer(false)
    setActiveCardMsgId(null)
    setGenerating(true)
    setDocPanelOpen(true)
    setStages([])
    setMarkdown('')
    setLintResult(null)
    const reqId =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? `pipe_${crypto.randomUUID()}`
        : `pipe_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    reqIdRef.current = reqId
    const ctrl = new AbortController()
    abortRef.current = ctrl

    // Show user bubble immediately (never contains hidden predefined prompt!)
    setMessages((prev) => [
      ...prev,
      {
        id: `u_${Date.now()}`,
        project_id: activeProject.id,
        role: 'user',
        content: promptText || 'Generate study notes from attached sources',
        created_at: new Date().toISOString(),
      },
    ])

    try {
      const res = await fetch('/api/pipeline/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: ctrl.signal,
        body: JSON.stringify({
          project_id: activeProject.id,
          prompt: promptText,
          prompt_id: selectedMode,
          length_choice: decision.choice,
          target_min: decision.target_min,
          target_max: decision.target_max,
          expand_general_knowledge: decision.expand_general_knowledge,
          remember_default: decision.remember_default,
          image_mode: decision.image_mode || settings.default_image_mode || 'balanced',
          clarify_choice: clarifyChoiceLabel || undefined,
          generate_images: Boolean(decision.toggles.ai_images),
          ai_image_count: decision.ai_image_count ?? 0,
          toggles: decision.toggles,
          theme: settings.auto_design_director ? 'auto' : settings.default_theme,
          layout: decision.choice === 'cheat_sheet' ? undefined : (settings.default_layout || 'flowing'),
          speed_preset: settings.speed_preset,
          model: settings.default_model,
          request_id: reqId,
        }),
      })
      if (res.status === 409) {
        // Item 3: duplicate request ignored safely server-side
        showToast('Duplicate request ignored')
        setGenerating(false)
        setStarting(false)
        sendLockRef.current = false
        return
      }
      if (!res.ok || !res.body) {
        showToast(`Pipeline error: HTTP ${res.status}`)
        setGenerating(false)
        setStarting(false)
        sendLockRef.current = false
        return
      }
      // Item 5: clear staged attachment chips from composer once send succeeded!
      setStagedSourceIds([])
      setStarting(false)
      const reader = res.body.getReader()
      const dec = new TextDecoder()
      let buf = ''
      let acc = ''
      let streamStages: StageState[] = []

      const dispatch = (raw: string) => {
        let evName = 'message'
        const lines: string[] = []
        for (const l of raw.split('\n')) {
          if (l.startsWith('event:')) evName = l.slice(6).trim()
          else if (l.startsWith('data:')) lines.push(l.slice(5).trim())
        }
        if (lines.length === 0) return
        let payload: Record<string, unknown>
        try {
          payload = JSON.parse(lines.join('\n'))
        } catch {
          return
        }
        if (evName === 'stage') {
          const st = payload as unknown as StageState
          const idx = streamStages.findIndex((p) => p.stage === st.stage)
          if (idx >= 0) {
            streamStages = [...streamStages]
            streamStages[idx] = st
          } else {
            streamStages = [...streamStages, st]
          }
          setStages(streamStages)
        } else if (evName === 'token') {
          acc += String(payload.delta ?? '')
          setMarkdown(acc)
        } else if (evName === 'source_added') {
          const added = payload as unknown as SourceItem
          setSources((prev) => (prev.some((s) => s.id === added.id) ? prev : [...prev, added]))
        } else if (evName === 'markdown_replace') {
          acc = String(payload.markdown ?? acc)
          setMarkdown(acc)
        } else if (evName === 'design') {
          const d = payload as unknown as DesignDecision
          setDesignDecision(d)
          setSelectedTheme(d.theme)
          setLayout(d.layout)
          setCodeTheme(d.code_theme)
        } else if (evName === 'done') {
          const finalText = String(payload.text ?? acc)
          setMarkdown(finalText)
          setPageCount((payload.page_count as number) ?? null)
          if (payload.design) setDesignDecision(payload.design as DesignDecision)
          if (payload.lint) setLintResult(payload.lint as LintResult)
          // Ask only ONCE at the start in LengthAdvisorCard — never pop up a duplicate post-generation card!
          setShowImgOffer(false)
          const docTitle = String(payload.doc_title ?? extractH1Title(finalText, activeProject.title))
          const rawStages = Array.isArray(payload.stages)
            ? (payload.stages as StageState[])
            : streamStages
          const completedStages = rawStages.map((s) =>
            s.status === 'running'
              ? { ...s, status: 'done' as const, ended_at: s.ended_at ?? new Date().toISOString() }
              : s,
          )
          setStages([])
          const realMsgId = String(payload.message_id || `a_${Date.now()}`)
          setActiveCardMsgId(realMsgId)
          setMessages((prev) => [
            ...prev,
            {
              id: realMsgId,
              project_id: activeProject.id,
              role: 'assistant',
              content: `Prepared **${docTitle}**`,
              stats_json: {
                is_document: true,
                version_id: payload.version_id,
                doc_title: docTitle,
                filename: payload.filename,
                download_url: payload.download_url,
                inline_url: payload.inline_url,
                mode_label: payload.mode_label,
                word_count: payload.word_count,
                page_count: payload.page_count,
                design: payload.design,
                lint: payload.lint,
                stages: completedStages,
              },
              created_at: new Date().toISOString(),
            },
          ])
          if (activeProject.title === 'Untitled Notes' && docTitle !== 'Untitled Notes') {
            handleRenameProject(activeProject.id, docTitle.slice(0, 60))
          }
          refreshProjects()
          refreshStatus()
        } else if (evName === 'error') {
          showToast(String(payload.message ?? 'Pipeline failed'))
        }
      }

      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        const parts = buf.split('\n\n')
        buf = parts.pop() ?? ''
        for (const p of parts) if (p.trim()) dispatch(p)
      }
      if (buf.trim()) dispatch(buf)
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        showToast(`Stream failed: ${(err as Error).message}`)
      }
    } finally {
      setGenerating(false)
      setStarting(false)
      sendLockRef.current = false
    }
  }

  const handleSubmit = async () => {
    const text = input.trim()
    if (!activeProject || sendLockRef.current || starting || generating || (!text && sources.length === 0)) return
    setStarting(true)
    sendLockRef.current = true

    // Handle quick slash commands
    if (text.startsWith('/theme ')) {
      const tid = text.slice(7).trim()
      setSelectedTheme(tid)
      setInput('')
      showToast(`Switched theme to ${tid}`)
      setStarting(false)
      sendLockRef.current = false
      return
    }
    if (text === '/cheatsheet') {
      setSelectedMode('one_page_cheatsheet')
      setLengthPref('cheat_sheet')
      setInput('')
      showToast('Mode set to One-Page Cheat Sheet')
      setStarting(false)
      sendLockRef.current = false
      return
    }
    if (text === '/flashcards') {
      setSelectedMode('flashcards')
      setInput('')
      showToast('Mode set to Flashcards')
      setStarting(false)
      sendLockRef.current = false
      return
    }

    // "Skip AI: format as-is" — bypasses Ollama completely, formats notes, AND persists both turns in SQLite sequence!
    if (skipAiFormat) {
      setInput('')
      setMarkdown(text)
      setDocPanelOpen(true)
      await saveDocument(activeProject.id, text, 'Direct format (AI skipped)')
      const d = await directDesign({ project_id: activeProject.id, text, medium: settings?.design_medium ?? 'auto' })
      setDesignDecision(d)
      setSelectedTheme(d.theme)
      setLayout(d.layout)
      setCodeTheme(d.code_theme)
      const docTitleNow = extractH1Title(text, activeProject.title)
      const uSaved = await appendProjectMessage(activeProject.id, {
        role: 'user',
        content: text,
      }).catch(() => ({
        id: `u_${Date.now()}`,
        project_id: activeProject.id,
        role: 'user' as const,
        content: text,
        created_at: new Date().toISOString(),
      }))
      const aSaved = await appendProjectMessage(activeProject.id, {
        role: 'assistant',
        content: `Formatted **${docTitleNow}** as-is in **${d.theme_name}**.`,
        stats_json: {
          is_document: true,
          doc_title: docTitleNow,
          mode_label: 'Direct Format',
          word_count: text.split(/\s+/).filter(Boolean).length,
          design: d,
        },
      }).catch(() => ({
        id: `a_${Date.now() + 1}`,
        project_id: activeProject.id,
        role: 'assistant' as const,
        content: 'Formatted as-is',
        stats_json: { is_document: true, doc_title: docTitleNow, design: d },
        created_at: new Date().toISOString(),
      }))
      setMessages((prev) => [...prev, uSaved, aSaved])
      setStagedSourceIds([])
      setStarting(false)
      sendLockRef.current = false
      showToast('Formatted directly without AI (saved)')
      return
    }

    // Grounded Q&A mode (answers directly in chat without overwriting the document)
    if (qaMode && settings) {
      setInput('')
      setGenerating(true)
      const reqId = `qa_${Date.now()}`
      reqIdRef.current = reqId
      const ctrl = new AbortController()
      abortRef.current = ctrl
      const assistantMsgId = `qa_a_${Date.now()}`
      setMessages((prev) => [
        ...prev,
        { id: `qa_u_${Date.now()}`, project_id: activeProject.id, role: 'user', content: text, created_at: new Date().toISOString() },
        { id: assistantMsgId, project_id: activeProject.id, role: 'assistant', content: '', created_at: new Date().toISOString() },
      ])
      let acc = ''
      await streamChat(
        {
          project_id: activeProject.id,
          content: text,
          model: settings.default_model,
          num_ctx: settings.num_ctx,
          speed_preset: settings.speed_preset,
          deep_think: settings.deep_think,
          temperature: settings.temperature,
          top_p: settings.top_p,
          top_k: settings.top_k,
          presence_penalty: settings.presence_penalty,
          purpose: 'chat',
          document_mode: false,
          request_id: reqId,
        },
        {
          onToken: (delta) => {
            acc += delta
            setMessages((prev) => prev.map((m) => (m.id === assistantMsgId ? { ...m, content: acc } : m)))
          },
          onDone: () => {
            setGenerating(false)
            setStarting(false)
            sendLockRef.current = false
            setStagedSourceIds([])
            refreshStatus()
          },
          onError: (err) => {
            setGenerating(false)
            setStarting(false)
            sendLockRef.current = false
            showToast(err.message)
          },
        },
        ctrl.signal,
      )
      return
    }

    // Length Advisor mode ('auto') — runs deterministic analysis first and shows inline LengthAdvisorCard!
    setInput('')
    setPendingPrompt(text)
    if (lengthPref === 'auto') {
      try {
        const res = await fetch('/api/advisor/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ project_id: activeProject.id, text }),
        })
        if (res.ok) {
          const data: AdvisorData = await res.json()
          setAdvisorData(data)
          setStagedSourceIds([])
          setStarting(false)
          sendLockRef.current = false
          return
        }
      } catch {
        // Fallback smoothly to standard pipeline
      }
    }
    // Release lock right before invoking runPipeline which acquires its own idempotent guard
    sendLockRef.current = false
    setStarting(false)
    const fallbackRange =
      lengthPref === 'cheat_sheet' ? [1, 2] : lengthPref === 'deep_dive' ? [6, 9] : [3, 5]
    await runPipeline(text, {
      choice: lengthPref === 'auto' ? 'standard' : lengthPref,
      target_min: fallbackRange[0],
      target_max: fallbackRange[1],
      expand_general_knowledge: Boolean(settings?.expand_gk_default),
      remember_default: false,
      toggles: {
        code: true,
        diagrams: true,
        interview_questions: lengthPref !== 'cheat_sheet',
        practice_problems: lengthPref === 'deep_dive',
        glossary: lengthPref !== 'cheat_sheet',
        cover_page: lengthPref !== 'cheat_sheet',
        ai_images: settings?.speed_preset === 'illustrated',
      },
      ai_image_count: settings?.speed_preset === 'illustrated' ? (settings?.comfyui_max_images ?? 2) : 0,
    })
  }

  const handleDesignCardSelect = async (themeId: string, rememberOverride: boolean) => {
    const tMeta = status?.themes.find((t) => t.id === themeId)
    setSelectedTheme(themeId)
    if (tMeta?.default_code_theme) {
      setCodeTheme(tMeta.default_code_theme)
    }
    if (activeProject) {
      setActiveProject({ ...activeProject, theme: themeId })
      await updateProject(activeProject.id, { theme: themeId }).catch(() => {})
    }
    if (rememberOverride) {
      const dom = String(designDecision?.inputs_summary?.domain ?? activeProject?.cs_domain ?? 'general')
      await saveDesignOverride(dom, themeId).catch(() => {})
      refreshStatus()
      showToast(`Switched to ${tMeta?.name ?? themeId} & remembered for ${dom.toUpperCase()}`)
    } else {
      showToast(`Switched preview to ${tMeta?.name ?? themeId} (no regeneration needed)`)
    }
  }

  const handleEditElement = async (action: string, customInstr?: string) => {
    if (!selectedElementMd || !activeProject) return
    setEditBusy(true)
    setEditAction(action)
    setEditError(null)
    try {
      const res = await fetch('/api/edit/element', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action,
          element_markdown: selectedElementMd,
          instruction: customInstr,
          model: settings?.default_model,
        }),
      })
      if (!res.ok || !res.body) {
        const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }))
        const msg = String(err.detail || 'Could not edit block.')
        setEditError(msg)
        showToast(`Edit failed: ${msg}`)
        return
      }
      const reader = res.body.getReader()
      const dec = new TextDecoder()
      let buf = ''
      let updated = ''
      let streamErr = ''
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        const parts = buf.split('\n\n')
        buf = parts.pop() ?? ''
        for (const p of parts) {
          const dataLine = p.split('\n').find((l) => l.startsWith('data:'))
          if (!dataLine) continue
          const payload = JSON.parse(dataLine.slice(5).trim())
          if (p.includes('event: error')) {
            streamErr = String(payload.message || payload.detail || 'Model error while editing block.')
          } else if (p.includes('event: done')) {
            updated = String(payload.text ?? '')
          }
        }
      }
      if (streamErr) {
        setEditError(streamErr)
        showToast(`Edit failed: ${streamErr}`)
        return
      }
      if (!updated.trim()) {
        setEditError('Model returned an empty edit. Try again or pick another action.')
        return
      }
      // Replace reliably even if CRLF or trailing whitespace shifted
      let nextMd: string | null = null
      if (markdown.includes(selectedElementMd)) {
        nextMd = markdown.replace(selectedElementMd, updated)
      } else {
        const normDoc = markdown.replace(/\r\n/g, '\n')
        const normTarget = selectedElementMd.replace(/\r\n/g, '\n').trim()
        if (normTarget && normDoc.includes(normTarget)) {
          nextMd = normDoc.replace(normTarget, updated)
        } else {
          // Match first meaningful snippet line fallback (e.g. normalized TL;DR blockquote)
          const firstLine = normTarget.split('\n').find((l) => l.trim().length > 12)?.trim()
          if (firstLine) {
            const blocks = normDoc.split(/\n{2,}/)
            const idx = blocks.findIndex((b) => b.includes(firstLine))
            if (idx !== -1) {
              blocks[idx] = updated
              nextMd = blocks.join('\n\n')
            }
          }
        }
      }
      if (nextMd !== null) {
        handleChangeMarkdown(nextMd)
        setSelectedElementMd(null)
        setEditError(null)
        showToast('Block updated in place')
      } else {
        setEditError('Could not locate that exact block in Markdown (it may have been edited). Switch to the Markdown tab to paste or re-select it.')
      }
    } catch (e) {
      const msg = (e as Error).message || 'Network error'
      setEditError(msg)
      showToast(`Edit failed: ${msg}`)
    } finally {
      setEditBusy(false)
      setEditAction('')
    }
  }

  const handleOpenVersions = async () => {
    if (!activeProject) return
    const res = await fetch(`/api/projects/${activeProject.id}/versions`)
    if (res.ok) setVersions(await res.json())
    setDiffText('')
    setVersionsOpen(true)
  }

  const paletteActions: PaletteAction[] = useMemo(
    () => [
      { id: 'new', label: 'New notes', group: 'Workspace', run: handleNewProject },
      { id: 'settings', label: 'Open Settings', group: 'Workspace', run: () => setSettingsOpen(true) },
      { id: 'library', label: 'Open Library & Master Book', group: 'Workspace', run: () => setLibraryOpen(true) },
      { id: 'export_pdf', label: 'Export PDF', group: 'Export', run: () => handleExportPdf() },
      { id: 'toggle_doc', label: 'Toggle Document Panel', group: 'View', run: () => setDocPanelOpen((o) => !o) },
      { id: 'offload', label: 'Offload GPU (clear VRAM)', group: 'System', run: () => unloadGpuModels().then(() => { refreshStatus(); showToast('VRAM cleared') }) },
      { id: 'theme_light', label: 'Switch UI to Light (warm paper)', group: 'Appearance', run: () => handlePatchSettings({ ui_theme: 'light' }) },
      { id: 'theme_dark', label: 'Switch UI to Dark (warm charcoal)', group: 'Appearance', run: () => handlePatchSettings({ ui_theme: 'dark' }) },
    ],
    [handlePatchSettings, refreshStatus, showToast],
  )

  const isEmptyState = messages.length === 0 && !markdown.trim() && !advisorData && !generating
  const online = Boolean(status?.ollama?.online)
  const docTitle = extractH1Title(markdown, activeProject?.title ?? 'Study Notes')
  const currentThemeMeta = status?.themes.find((t) => t.id === selectedTheme)

  return (
    <div
      className="h-screen w-screen flex overflow-hidden relative"
      style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}
      onDragOver={(e) => {
        e.preventDefault()
        setDraggingFiles(true)
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDraggingFiles(false)
      }}
      onDrop={(e) => {
        e.preventDefault()
        setDraggingFiles(false)
        if (e.dataTransfer.files?.length) handleAttachFiles(e.dataTransfer.files)
      }}
    >
      {/* Full-window Drop Overlay */}
      {draggingFiles && (
        <div
          className="fixed inset-0 z-50 backdrop-blur-sm flex items-center justify-center p-8 pointer-events-none"
          style={{ background: 'rgba(250, 249, 245, 0.85)' }}
        >
          <div
            className="rounded-3xl border-2 border-dashed px-14 py-12 text-center space-y-2"
            style={{ borderColor: 'var(--nf-accent)', background: 'var(--nf-surface)' }}
          >
            <Upload className="w-8 h-8 mx-auto" style={{ color: 'var(--nf-accent)' }} />
            <div className="nf-serif text-2xl font-semibold">Drop files to add</div>
            <p className="text-[13px]" style={{ color: 'var(--nf-muted)' }}>
              PDF, PPTX, DOCX, CSV, Markdown, code, or images
            </p>
          </div>
        </div>
      )}

      {/* Collapsible Left Sidebar */}
      <Sidebar
        open={sidebarOpen}
        projects={projects}
        activeProjectId={activeProject?.id ?? ''}
        user={authUser}
        onToggle={() => setSidebarOpen(false)}
        onNewProject={handleNewProject}
        onSelectProject={handleSelectProject}
        onRenameProject={handleRenameProject}
        onDuplicateProject={handleDuplicateProject}
        onDeleteProject={handleDeleteProject}
        onOpenLibrary={() => setLibraryOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenAccount={() => navigate('/app/account')}
        onOpenAdmin={() => navigate('/admin')}
        onLogout={onLogout}
      />

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Minimal Top Bar — ONLY sidebar toggle, editable title, status dot popover, Settings gear */}
        <header
          className="h-12 shrink-0 px-3.5 flex items-center justify-between gap-3 border-b"
          style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
        >
          <div className="flex items-center gap-2 min-w-0">
            {!sidebarOpen && (
              <button
                aria-label="Open sidebar"
                onClick={() => setSidebarOpen(true)}
                className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
                style={{ color: 'var(--nf-muted)' }}
              >
                <PanelLeft className="w-4 h-4" />
              </button>
            )}
            <input
              aria-label="Project title"
              value={titleDraft}
              onChange={(e) => setTitleDraft(e.target.value)}
              onBlur={() => {
                if (activeProject && titleDraft.trim() && titleDraft.trim() !== activeProject.title) {
                  handleRenameProject(activeProject.id, titleDraft.trim())
                }
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
              }}
              className="bg-transparent text-[13.5px] font-medium truncate max-w-[260px] sm:max-w-[360px] px-1.5 py-0.5 rounded-md focus:outline-none focus:bg-black/5"
              style={{ color: 'var(--nf-ink)' }}
            />
          </div>

          <div className="flex items-center gap-1.5 relative shrink-0">
            {markdown.trim() && !docPanelOpen && (
              <button
                onClick={() => setDocPanelOpen(true)}
                title="Open document panel"
                className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
                style={{ color: 'var(--nf-muted)' }}
              >
                <PanelRightOpen className="w-4 h-4" />
              </button>
            )}

            <button
              aria-label="System status"
              title={online ? 'Ollama online — click for status' : 'Ollama offline — click for status'}
              onClick={() => setStatusOpen((s) => !s)}
              className="p-2 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition flex items-center justify-center"
            >
              <span
                className="w-2.5 h-2.5 rounded-full"
                style={{
                  background: online ? '#16A34A' : '#DC2626',
                  boxShadow: online ? '0 0 0 3px rgba(22,163,74,0.18)' : '0 0 0 3px rgba(220,38,38,0.18)',
                }}
              />
            </button>
            <StatusPopover
              open={statusOpen}
              status={status}
              model={settings?.default_model ?? 'qwen3.5:9b'}
              loadedCount={status?.loaded_models?.length ?? 0}
              onOffloadGpu={async () => {
                await unloadGpuModels()
                await refreshStatus()
                showToast('GPU model offloaded')
              }}
              onClose={() => setStatusOpen(false)}
            />

            <button
              aria-label="Settings"
              onClick={() => setSettingsOpen(true)}
              className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
              style={{ color: 'var(--nf-muted)' }}
            >
              <Settings className="w-4 h-4" />
            </button>
          </div>
        </header>

        {/* Body: Empty State OR Chat Column + Sliding Document Panel */}
        {isEmptyState ? (
          <main className="flex-1 overflow-y-auto flex items-center justify-center px-5 py-10">
            <div className="w-full max-w-[680px] space-y-6">
              <div className="text-center space-y-2">
                <h1 className="nf-serif text-[34px] sm:text-[42px] font-normal tracking-tight leading-tight">
                  What are we studying today?
                </h1>
                <p className="text-[14px]" style={{ color: 'var(--nf-muted)' }}>
                  Paste notes, upload a PDF or image, and turn it into publication-grade study guides — 100% locally.
                </p>
              </div>

              <Composer
                large
                value={input}
                onChange={setInput}
                onSubmit={handleSubmit}
                onStop={handleStop}
                generating={generating}
                starting={starting}
                sources={sources.filter((s) => stagedSourceIds.includes(s.id))}
                onAttachFiles={handleAttachFiles}
                onPasteScreenshotHint={() => showToast('Press Ctrl+V anytime to paste a screenshot')}
                onUpdateSource={handleUpdateSource}
                onDeleteSource={handleDeleteSource}
                onRunVision={handleRunVision}
                qaMode={qaMode}
                onToggleQaMode={() => setQaMode((q) => !q)}
                skipAiFormat={skipAiFormat}
                onToggleSkipAi={() => setSkipAiFormat((s) => !s)}
                selectedMode={selectedMode}
                onSelectMode={setSelectedMode}
                prompts={status?.prompts ?? []}
                lengthPref={lengthPref}
                onSelectLength={setLengthPref}
                speedPreset={settings?.speed_preset ?? 'balanced'}
                speedPresets={status?.speed_presets ?? ({} as SystemStatus['speed_presets'])}
                onSelectSpeed={(p: SpeedPreset) => handlePatchSettings({ speed_preset: p })}
              />

              {/* 3 calm example chips */}
              <div className="flex flex-wrap justify-center gap-2">
                {EXAMPLE_CHIPS.map((c) => (
                  <button
                    key={c.label}
                    onClick={() => setInput(c.text)}
                    className="px-3.5 py-1.5 rounded-full text-[12px] nf-transition hover:opacity-90"
                    style={{
                      background: 'var(--nf-surface)',
                      border: '1px solid var(--nf-line)',
                      color: 'var(--nf-muted)',
                    }}
                  >
                    {c.label}
                  </button>
                ))}
              </div>
            </div>
          </main>
        ) : (
          <div className="flex-1 flex min-h-0 overflow-hidden">
            {/* Chat Column (~420px when Document panel is open) */}
            <div
              className="flex flex-col min-h-0 nf-transition"
              style={{
                width: docPanelOpen ? '420px' : '100%',
                maxWidth: docPanelOpen ? '460px' : '100%',
                minWidth: docPanelOpen ? '320px' : undefined,
                flexShrink: docPanelOpen ? 0 : 1,
                flexGrow: docPanelOpen ? 0 : 1,
              }}
            >
              <div className="flex-1 overflow-y-auto px-4 py-5">
                <div className={`space-y-4 ${docPanelOpen ? '' : 'max-w-[680px] mx-auto'}`}>
                  {(() => {
                    // Item 2: ONE Design Director card per document version (latest supersedes earlier duplicates for the same version/title)
                    const latestDesignMsgForKey = new Map<string, string>()
                    for (const msg of messages) {
                      const mst = (msg.stats_json ?? {}) as Record<string, unknown>
                      if (mst.design) {
                        const key = String(mst.doc_title || mst.version_id || msg.id).trim().toLowerCase()
                        latestDesignMsgForKey.set(key, msg.id)
                      }
                    }
                    const docContentHash = `${markdown.length}_${markdown.slice(0, 24).replace(/\s+/g, '')}`
                    return messages.map((m) => {
                    const deleteMsg = async () => {
                      setMessages((prev) => prev.filter((x) => x.id !== m.id))
                      if (m.id.startsWith('msg_')) {
                        await fetch(`/api/messages/${m.id}`, { method: 'DELETE' }).catch(() => {})
                      }
                      showToast('Message deleted from database')
                    }
                    if (m.role === 'user') {
                      return <UserBubble key={m.id} content={m.content} onDelete={deleteMsg} />
                    }
                    const st = (m.stats_json ?? {}) as Record<string, unknown>
                    if (isLegacyDocumentMessage(m)) {
                      const d = st.design as DesignDecision | undefined
                      const savedStages = Array.isArray(st.stages) ? (st.stages as StageState[]) : []
                      const dKey = String(st.doc_title || st.version_id || m.id).trim().toLowerCase()
                      const showDesignCard = Boolean(d && latestDesignMsgForKey.get(dKey) === m.id)
                      return (
                        <div key={m.id} className="space-y-2.5 group relative">
                          {savedStages.length > 0 && (
                            <ProgressCard stages={savedStages} running={false} defaultOpen={false} />
                          )}
                          <DocumentChipCard
                            title={String(st.doc_title ?? docTitle)}
                            modeLabel={st.mode_label ? String(st.mode_label) : undefined}
                            pages={(st.page_count as number) ?? pageCount}
                            wordCount={st.word_count as number | undefined}
                            themeName={d?.theme_name ?? currentThemeMeta?.name}
                            swatch={d?.chosen_meta?.swatch ?? currentThemeMeta?.swatch}
                            active={activeCardMsgId === m.id}
                            loading={loadingCardMsgId === m.id}
                            onOpen={() => void handleOpenChatCard(m)}
                            onExportPdf={() => void handleExportChatCard(m)}
                          />
                          {showDesignCard && d && (
                            <DesignCard
                              decision={d}
                              activeTheme={selectedTheme}
                              domain={String(d.inputs_summary?.domain ?? activeProject?.cs_domain ?? 'general')}
                              projectId={activeProject?.id}
                              contentHash={docContentHash}
                              onSelectTheme={handleDesignCardSelect}
                            />
                          )}
                        </div>
                      )
                    }
                    // Plain-text AI message without heavy bubble (+ hover delete!)
                    return (
                      <div
                        key={m.id}
                        className="group flex items-start justify-between gap-2 text-[13.5px] leading-relaxed whitespace-pre-wrap"
                        style={{ color: 'var(--nf-ink)' }}
                      >
                        <div className="min-w-0 flex-1">
                          {m.content.split(/(\*\*[^*]+\*\*)/g).map((seg, i) =>
                            seg.startsWith('**') && seg.endsWith('**') ? (
                              <strong key={i} className="font-semibold">
                                {seg.slice(2, -2)}
                              </strong>
                            ) : (
                              <span key={i}>{seg}</span>
                            ),
                          )}
                        </div>
                        <button
                          onClick={deleteMsg}
                          title="Delete message from database"
                          aria-label="Delete message"
                          className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1 rounded-md hover:bg-rose-500/10 text-rose-600 nf-transition shrink-0"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )
                  })
                  })()}

                  {/* Tiny-input 1-question Clarify Card (<15 words, no files attached) */}
                  {advisorData && advisorData.clarify_required && advisorData.clarify && clarifyDonePrompt !== pendingPrompt && (
                    <ClarifyCard
                      clarify={advisorData.clarify}
                      promptText={pendingPrompt}
                      onCancel={() => setAdvisorData(null)}
                      onPick={(opt: ClarifyOption) => {
                        setSelectedMode(opt.mode)
                        setClarifyChoiceLabel(opt.label)
                        setClarifyDonePrompt(pendingPrompt)
                      }}
                    />
                  )}

                  {/* Active Length Advisor Card */}
                  {advisorData && (!advisorData.clarify_required || !advisorData.clarify || clarifyDonePrompt === pendingPrompt) && (
                    <LengthAdvisorCard
                      data={advisorData}
                      defaultAiImages={settings?.speed_preset === 'illustrated'}
                      onCancel={() => setAdvisorData(null)}
                      onRecheckTarget={async (reqPages) => {
                        if (!activeProject) return
                        const res = await fetch('/api/advisor/analyze', {
                          method: 'POST',
                          headers: { 'Content-Type': 'application/json' },
                          body: JSON.stringify({
                            project_id: activeProject.id,
                            text: pendingPrompt,
                            requested_pages: reqPages,
                          }),
                        })
                        if (res.ok) setAdvisorData(await res.json())
                      }}
                      onApprove={(decision) => runPipeline(pendingPrompt, decision)}
                    />
                  )}

                  {/* Post-generation AI Ask Card: Offer optional ComfyUI illustrations AFTER any mode! */}
                  {showImgOffer && !generating && markdown.trim() && (
                    <div
                      className="rounded-2xl p-3 space-y-2 text-[12px]"
                      style={{
                        background: 'var(--nf-surface)',
                        border: '1px solid var(--nf-line)',
                        boxShadow: 'var(--nf-shadow-sm)',
                      }}
                    >
                      <div className="font-medium leading-snug">
                        Want AI-generated illustrations added to this note?{' '}
                        <span style={{ color: 'var(--nf-muted)' }}>
                          (Optional · local ComfyUI, ~10–25s)
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <div
                          className="inline-flex rounded-lg overflow-hidden border"
                          style={{ borderColor: 'var(--nf-line)' }}
                        >
                          {(['auto', 1, 2, 3, 5] as const).map((n) => (
                            <button
                              key={String(n)}
                              onClick={() => setOfferCount(n)}
                              className="px-2.5 py-1 text-[11px] font-mono font-semibold"
                              style={{
                                background: offerCount === n ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                                color: offerCount === n ? 'var(--nf-accent)' : 'var(--nf-muted)',
                              }}
                            >
                              {n === 'auto' ? 'Auto' : `${n} vis`}
                            </button>
                          ))}
                        </div>
                        <button
                          disabled={illustrating}
                          onClick={async () => {
                            if (!activeProject) return
                            setIllustrating(true)
                            showToast(
                              offerCount === 'auto'
                                ? 'Scaling visuals to PDF length (labeled SVG diagrams + analogies)…'
                                : `Adding ${offerCount} explanatory visual(s)…`,
                            )
                            try {
                              const r = await fetch('/api/pipeline/illustrate', {
                                method: 'POST',
                                headers: { 'Content-Type': 'application/json' },
                                body: JSON.stringify({
                                  project_id: activeProject.id,
                                  markdown,
                                  count: offerCount,
                                }),
                              })
                              if (!r.ok) {
                                const err = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }))
                                showToast(err.detail || 'Visual generation failed')
                              } else {
                                const data = await r.json()
                                const imgAdded = (data.sources_added ?? []).length
                                const diagAdded = Number(data.diagrams_added ?? 0)
                                const totalAdded = imgAdded + diagAdded
                                setMarkdown(data.markdown)
                                if (totalAdded > 0) {
                                  if (imgAdded > 0) setSources((prev) => [...prev, ...(data.sources_added ?? [])])
                                  const parts = [
                                    diagAdded > 0 ? `${diagAdded} labeled SVG diagram(s)` : '',
                                    imgAdded > 0 ? `${imgAdded} ComfyUI illustration(s)` : '',
                                  ].filter(Boolean).join(' + ')
                                  setMessages((prev) => [
                                    ...prev,
                                    {
                                      id: `img_${Date.now()}`,
                                      project_id: activeProject.id,
                                      role: 'assistant',
                                      content: `Added **${parts}** (${data.mode === 'auto' ? 'auto-scaled to PDF & placed inline' : 'requested'}).`,
                                      created_at: new Date().toISOString(),
                                    },
                                  ])
                                  showToast(`Added ${parts}!`)
                                } else {
                                  showToast(data.note || 'LLM kept text/diagrams only (0 visuals needed).')
                                }
                                setShowImgOffer(false)
                              }
                            } finally {
                              setIllustrating(false)
                            }
                          }}
                          className="px-3 py-1.5 rounded-lg text-[11.5px] font-medium disabled:opacity-50"
                          style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}
                        >
                          {illustrating ? 'Generating…' : 'Generate images'}
                        </button>
                        <button
                          disabled={illustrating}
                          onClick={() => setShowImgOffer(false)}
                          className="px-2.5 py-1.5 rounded-lg text-[11.5px]"
                          style={{ background: 'var(--nf-surface-2)', color: 'var(--nf-muted)' }}
                        >
                          No thanks
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Compact live pipeline progress card (only while actively running!) */}
                  {generating && stages.length > 0 && (
                    <ProgressCard stages={stages} running defaultOpen />
                  )}

                  {/* Fallback Design Director card only if no message already carries one */}
                  {designDecision && !messages.some((m) => Boolean((m.stats_json as Record<string, unknown>)?.design)) && (
                    <DesignCard
                      decision={designDecision}
                      activeTheme={selectedTheme}
                      domain={String(designDecision.inputs_summary?.domain ?? activeProject?.cs_domain ?? 'general')}
                      projectId={activeProject?.id}
                      contentHash={`${markdown.length}_${markdown.slice(0, 24).replace(/\s+/g, '')}`}
                      onSelectTheme={handleDesignCardSelect}
                    />
                  )}
                  <div ref={chatEndRef} />
                </div>
              </div>

              {/* Bottom Composer */}
              <div className={`px-3.5 pb-3.5 pt-2 shrink-0 ${docPanelOpen ? '' : 'max-w-[700px] w-full mx-auto'}`}>
                <Composer
                  value={input}
                  onChange={setInput}
                  onSubmit={handleSubmit}
                  onStop={handleStop}
                  generating={generating}
                  starting={starting}
                  sources={sources.filter((s) => stagedSourceIds.includes(s.id))}
                  onAttachFiles={handleAttachFiles}
                  onPasteScreenshotHint={() => showToast('Press Ctrl+V to paste a screenshot')}
                  onUpdateSource={handleUpdateSource}
                  onDeleteSource={handleDeleteSource}
                  onRunVision={handleRunVision}
                  qaMode={qaMode}
                  onToggleQaMode={() => setQaMode((q) => !q)}
                  skipAiFormat={skipAiFormat}
                  onToggleSkipAi={() => setSkipAiFormat((s) => !s)}
                  selectedMode={selectedMode}
                  onSelectMode={setSelectedMode}
                  prompts={status?.prompts ?? []}
                  lengthPref={lengthPref}
                  onSelectLength={setLengthPref}
                  speedPreset={settings?.speed_preset ?? 'balanced'}
                  speedPresets={status?.speed_presets ?? ({} as SystemStatus['speed_presets'])}
                  onSelectSpeed={(p: SpeedPreset) => handlePatchSettings({ speed_preset: p })}
                />
              </div>
            </div>

            {/* Resizable Right Document Panel */}
            <DocumentPanel
              open={docPanelOpen}
              projectId={activeProject?.id ?? ''}
              title={docTitle}
              markdown={markdown}
              onChangeMarkdown={handleChangeMarkdown}
              streaming={generating}
              sources={sources}
              themes={status?.themes ?? []}
              selectedTheme={selectedTheme}
              onSelectTheme={(tid) => handleDesignCardSelect(tid, false)}
              layout={layout}
              onSelectLayout={setLayout}
              codeTheme={codeTheme}
              onSelectCodeTheme={setCodeTheme}
              includeCover={settings?.pdf_include_cover ?? true}
              includeToc={settings?.pdf_include_toc ?? true}
              onExportPdf={() => handleExportPdf()}
              onExportFormat={handleExportFormat}
              onRunLint={handleRunLint}
              exporting={exporting}
              lintResult={lintResult}
              canUndo={undoStack.length > 0}
              canRedo={redoStack.length > 0}
              onUndo={handleUndo}
              onRedo={handleRedo}
              onOpenVersions={handleOpenVersions}
              onClose={() => setDocPanelOpen(false)}
              onEditElement={handleEditElement}
              selectedElementMd={selectedElementMd}
              onSelectElementMd={(md) => {
                setSelectedElementMd(md)
                setEditError(null)
              }}
              editBusy={editBusy}
              editAction={editAction}
              editError={editError}
              onRemoveAiAdded={(rawBlock) => {
                handleChangeMarkdown(markdown.replace(rawBlock, '').replace(/\n{3,}/g, '\n\n'))
                showToast('Removed AI-added block')
              }}
              onMermaidFixed={(oldCode, replacement, isFallback) => {
                const target = '```mermaid\n' + oldCode + '\n```'
                const next = isFallback ? replacement : '```mermaid\n' + replacement + '\n```'
                if (markdown.includes(target)) handleChangeMarkdown(markdown.replace(target, next))
              }}
              widthPct={docPanelWidthPct}
              onResizePct={setDocPanelWidthPct}
              pageCount={pageCount}
            />
          </div>
        )}
      </div>

      {/* Modals & Palette */}
      {settings && (
        <SettingsModal
          open={settingsOpen}
          status={status}
          settings={settings}
          themes={status?.themes ?? []}
          onPatchSettings={handlePatchSettings}
          onApplyThemeNow={(tid) => handleDesignCardSelect(tid, false)}
          onRefreshStatus={refreshStatus}
          onOpenOnboarding={onOpenOnboarding}
          isAdmin={authUser?.role === 'admin'}
          onClose={() => setSettingsOpen(false)}
        />
      )}

      <LibraryModal
        open={libraryOpen}
        projects={projects}
        activeProjectId={activeProject?.id ?? null}
        onSelectProject={async (p) => {
          await handleSelectProject(p.id)
          setLibraryOpen(false)
        }}
        onRefreshProjects={refreshProjects}
        onClose={() => setLibraryOpen(false)}
      />

      <VersionHistoryModal
        open={versionsOpen}
        versions={versions}
        diffText={diffText}
        onSelectDiff={async (vid) => {
          const res = await fetch(`/api/versions/${vid}/diff`)
          if (res.ok) {
            const data = await res.json()
            setDiffText(data.diff ?? '')
          }
        }}
        onRestore={async (vid) => {
          if (!activeProject) return
          const res = await fetch(`/api/projects/${activeProject.id}/versions/${vid}/restore`, { method: 'POST' })
          if (res.ok) {
            const doc = await res.json()
            setMarkdown(doc.markdown)
            setVersionsOpen(false)
            showToast('Restored selected version')
          }
        }}
        onClose={() => setVersionsOpen(false)}
      />

      <CommandPalette open={paletteOpen} actions={paletteActions} onClose={() => setPaletteOpen(false)} />

      {/* Subtle Toast */}
      {toast && (
        <div
          role="status"
          className="fixed bottom-5 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-full text-[12.5px] font-medium"
          style={{
            background: 'var(--nf-ink)',
            color: 'var(--nf-bg)',
            boxShadow: 'var(--nf-shadow-md)',
          }}
        >
          {toast}
        </div>
      )}
    </div>
  )
}
