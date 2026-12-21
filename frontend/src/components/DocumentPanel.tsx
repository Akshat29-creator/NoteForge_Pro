import React, { useEffect, useRef, useState } from 'react'
import { FiguresPanel } from './FiguresPanel'
import { QualityReportPanel } from './QualityReportPanel'
import { StudyPanel } from './StudyPanel'
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Download,
  History,
  Loader2,
  Palette,
  Redo2,
  ShieldCheck,
  Undo2,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import type { LintResult, PdfLayout, SourceItem, ThemeMeta } from '../types'
import { previewPdfHtml } from '../api'
import { CodeMirrorEditor } from './CodeMirrorEditor'
import { MiniThemeThumb } from './DesignCard'
import { ElementToolbar } from './ElementToolbar'
import { ContinuousMarkdownPreview } from './MarkdownPreview'

interface DocumentPanelProps {
  open: boolean
  projectId: string
  title: string
  markdown: string
  onChangeMarkdown: (val: string) => void
  streaming: boolean
  sources: SourceItem[]
  themes: ThemeMeta[]
  selectedTheme: string
  onSelectTheme: (themeId: string) => void
  layout: PdfLayout
  onSelectLayout: (layout: PdfLayout) => void
  codeTheme: 'dark' | 'light'
  onSelectCodeTheme: (ct: 'dark' | 'light') => void
  includeCover?: boolean
  includeToc?: boolean
  onExportPdf: () => void
  onExportFormat: (fmt: 'md' | 'html' | 'docx' | 'pptx' | 'png' | 'anki' | 'json' | 'zip') => void
  onRunLint: () => void
  exporting: boolean
  lintResult: LintResult | null
  canUndo: boolean
  canRedo: boolean
  onUndo: () => void
  onRedo: () => void
  onOpenVersions: () => void
  onClose: () => void
  onEditElement: (action: string, customInstr?: string) => void
  selectedElementMd: string | null
  onSelectElementMd: (md: string | null) => void
  editBusy: boolean
  editAction?: string
  editError?: string | null
  onRemoveAiAdded: (rawBlock: string) => void
  onMermaidFixed: (oldCode: string, replacement: string, isFallback: boolean) => void
  widthPct: number
  onResizePct: (pct: number) => void
  pageCount: number | null
}

export const DocumentPanel: React.FC<DocumentPanelProps> = ({
  open,
  projectId,
  title,
  markdown,
  onChangeMarkdown,
  streaming,
  sources,
  themes,
  selectedTheme,
  onSelectTheme,
  layout,
  onSelectLayout,
  codeTheme,
  onSelectCodeTheme,
  includeCover = true,
  includeToc = true,
  onExportPdf,
  onExportFormat,
  onRunLint,
  exporting,
  lintResult,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  onOpenVersions,
  onClose,
  onEditElement,
  selectedElementMd,
  onSelectElementMd,
  editBusy,
  editAction,
  editError,
  onRemoveAiAdded,
  onMermaidFixed,
  widthPct,
  onResizePct,
  pageCount,
}) => {
  const [tab, setTab] = useState<'live' | 'pages' | 'markdown' | 'figures' | 'quality' | 'study'>('live')
  const [zoom, setZoom] = useState(100)
  const [designOpen, setDesignOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const [pdfPreviewHtml, setPdfPreviewHtml] = useState('')
  const [previewLoading, setPreviewLoading] = useState(false)
  const popRef = useRef<HTMLDivElement | null>(null)
  const dragActive = useRef(false)

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (popRef.current && !popRef.current.contains(e.target as Node)) {
        setDesignOpen(false)
        setExportOpen(false)
      }
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [])

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!dragActive.current) return
      const pct = Math.max(36, Math.min(72, ((window.innerWidth - e.clientX) / window.innerWidth) * 100))
      onResizePct(pct)
    }
    const onUp = () => {
      dragActive.current = false
    }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
  }, [onResizePct])

  // Fetch exact backend-rendered themed HTML whenever Pages tab is open and theme/layout/code/markdown changes
  useEffect(() => {
    if (!open || tab !== 'pages' || !projectId || !markdown.trim() || streaming) return
    let cancelled = false
    setPreviewLoading(true)
    const timer = window.setTimeout(() => {
      previewPdfHtml({
        project_id: projectId,
        markdown,
        title,
        theme: selectedTheme === 'auto' ? 'parchment' : selectedTheme,
        layout,
        code_theme: codeTheme,
        page_size: 'A4',
        quality: 'print',
        include_cover: includeCover,
        include_toc: includeToc,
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
        .then((html) => {
          if (!cancelled) setPdfPreviewHtml(html)
        })
        .catch(() => {})
        .finally(() => {
          if (!cancelled) setPreviewLoading(false)
        })
    }, 150)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [open, tab, projectId, markdown, title, selectedTheme, layout, codeTheme, includeCover, includeToc, streaming])

  if (!open) return null

  const currentTheme = themes.find((t) => t.id === selectedTheme) ?? themes[0]
  const wordCount = markdown.trim() ? markdown.trim().split(/\s+/).length : 0
  const liveThemeVars: React.CSSProperties = currentTheme
    ? ({
        background: currentTheme.bg ?? '#FFFFFF',
        color: currentTheme.ink ?? '#1F1E1D',
        border: `1px solid ${currentTheme.border ?? 'var(--nf-line)'}`,
        borderRadius:
          currentTheme.id === 'bold_magazine' || currentTheme.id === 'mono_press'
            ? '4px'
            : currentTheme.id === 'pastel_notebook'
              ? '22px'
              : '16px',
        backgroundImage:
          currentTheme.id === 'pastel_notebook'
            ? 'radial-gradient(rgba(147,197,253,0.45) 1.2px, transparent 1.2px)'
            : currentTheme.id === 'blueprint'
              ? 'linear-gradient(rgba(21,101,192,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(21,101,192,0.06) 1px, transparent 1px)'
              : undefined,
        backgroundSize:
          currentTheme.id === 'pastel_notebook'
            ? '18px 18px'
            : currentTheme.id === 'blueprint'
              ? '24px 24px'
              : undefined,
        '--doc-bg': currentTheme.bg ?? '#FFFFFF',
        '--doc-surface': currentTheme.surface ?? '#F6F2E9',
        '--doc-ink': currentTheme.ink ?? '#262320',
        '--doc-muted': currentTheme.muted ?? '#6B675F',
        '--doc-accent': currentTheme.accent ?? '#C2532D',
        '--doc-accent2': currentTheme.accent2 ?? '#3E6B5A',
        '--doc-border': currentTheme.border ?? '#E8E4DA',
        '--doc-heading-font': currentTheme.heading_font ?? 'var(--nf-font-serif)',
        '--doc-body-font': currentTheme.body_font ?? 'var(--nf-font-body-serif)',
        '--doc-mono-font': currentTheme.mono_font ?? 'var(--nf-font-mono)',
        '--doc-table-head': currentTheme.table_head_bg ?? '#2B2622',
        '--doc-table-head-ink': currentTheme.table_head_ink ?? '#FAF9F5',
        '--doc-zebra': currentTheme.zebra_bg ?? '#F8F5EE',
        '--doc-chip-bg': currentTheme.is_dark_page
          ? 'rgba(122, 162, 255, 0.20)'
          : currentTheme.surface ?? 'rgba(194, 83, 45, 0.12)',
        '--doc-chip-ink': currentTheme.is_dark_page
          ? currentTheme.accent2 ?? '#5EEAD4'
          : currentTheme.accent ?? '#7C2D12',
      } as React.CSSProperties)
    : {}

  return (
    <section
      aria-label="Document preview panel"
      className="relative h-full flex flex-col border-l min-w-[340px] nf-transition"
      style={{
        width: `${widthPct}%`,
        background: 'var(--nf-surface-2)',
        borderColor: 'var(--nf-line)',
      }}
    >
      {/* Resize handle */}
      <div
        role="separator"
        aria-orientation="vertical"
        title="Drag to resize document panel"
        onMouseDown={() => {
          dragActive.current = true
        }}
        className="absolute left-0 top-0 bottom-0 w-1.5 -ml-0.5 cursor-col-resize hover:bg-[var(--nf-accent)]/40 z-20"
      />

      {/* Single clean Document Toolbar (ONLY place for document controls) */}
      <header
        ref={popRef}
        className="px-3 py-2 flex items-center justify-between gap-2 border-b shrink-0 relative z-30"
        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
      >
        {/* Left: Live | Pages | Markdown */}
        <div className="flex items-center gap-2 shrink-0">
          <div
            className="inline-flex p-0.5 rounded-lg text-[11.5px] shrink-0"
            style={{ background: 'var(--nf-surface-2)', border: '1px solid var(--nf-line)' }}
          >
            {([
              ['live', 'Live'],
              ['pages', 'Pages'],
              ['markdown', 'Markdown'],
              ['figures', 'Figures'],
              ['quality', 'Quality'],
              ['study', 'Study'],
            ] as const).map(([id, lbl]) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className="px-2 sm:px-2.5 py-1 rounded-md font-medium whitespace-nowrap nf-transition"
                style={{
                  background: tab === id ? 'var(--nf-surface)' : 'transparent',
                  color: tab === id ? 'var(--nf-ink)' : 'var(--nf-muted)',
                  boxShadow: tab === id ? 'var(--nf-shadow-sm)' : 'none',
                }}
              >
                {lbl}
              </button>
            ))}
          </div>

          <span className="hidden 2xl:inline text-[11px] font-mono truncate" style={{ color: 'var(--nf-muted)' }}>
            {wordCount.toLocaleString()}w{pageCount ? ` · ${pageCount}p` : ''}
          </span>
          {lintResult?.warnings?.find((w) => w.code === 'page_target_miss') ? (
            <span
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10.5px] font-semibold bg-amber-500/15 text-amber-600 border border-amber-500/30 shrink-0"
              title="Page count missed target by more than 15% after auto-adjust loop"
            >
              <AlertTriangle className="w-3 h-3" />
              {lintResult.warnings.find((w) => w.code === 'page_target_miss')?.message}
            </span>
          ) : lintResult && typeof lintResult.target_min === 'number' && typeof lintResult.target_max === 'number' ? (
            <span
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10.5px] font-semibold bg-emerald-500/15 text-emerald-700 border border-emerald-500/30 shrink-0"
              title="Authoritative rendered PDF page count is within target range"
            >
              <CheckCircle2 className="w-3 h-3" />
              Target {lintResult.target_min === lintResult.target_max ? lintResult.target_min : `${lintResult.target_min}-${lintResult.target_max}`}, actual {lintResult.page_count}
            </span>
          ) : null}
        </div>

        {/* Right: Zoom, Undo/Redo, Versions, Design chip, Export split button, Close */}
        <div className="flex items-center gap-1 shrink-0">
          <div className="hidden xl:flex items-center gap-0.5 mr-1">
            <button
              aria-label="Zoom out"
              onClick={() => setZoom((z) => Math.max(70, z - 10))}
              className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5"
              style={{ color: 'var(--nf-muted)' }}
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="text-[10.5px] font-mono w-9 text-center" style={{ color: 'var(--nf-muted)' }}>
              {zoom}%
            </span>
            <button
              aria-label="Zoom in"
              onClick={() => setZoom((z) => Math.min(140, z + 10))}
              className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5"
              style={{ color: 'var(--nf-muted)' }}
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
          </div>

          <button
            aria-label="Undo"
            disabled={!canUndo}
            onClick={onUndo}
            className="hidden lg:inline-flex p-1.5 rounded-lg hover:bg-black/5 disabled:opacity-30"
            style={{ color: 'var(--nf-muted)' }}
          >
            <Undo2 className="w-3.5 h-3.5" />
          </button>
          <button
            aria-label="Redo"
            disabled={!canRedo}
            onClick={onRedo}
            className="hidden lg:inline-flex p-1.5 rounded-lg hover:bg-black/5 disabled:opacity-30"
            style={{ color: 'var(--nf-muted)' }}
          >
            <Redo2 className="w-3.5 h-3.5" />
          </button>
          <button
            aria-label="Version history"
            title="Version history & diff"
            onClick={onOpenVersions}
            className="p-1.5 rounded-lg hover:bg-black/5"
            style={{ color: 'var(--nf-muted)' }}
          >
            <History className="w-3.5 h-3.5" />
          </button>

          {/* Design quick-swap chip */}
          <div className="relative">
            <button
              onClick={() => {
                setDesignOpen((d) => !d)
                setExportOpen(false)
              }}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11.5px] font-medium nf-transition hover:opacity-90"
              style={{
                background: 'var(--nf-surface-2)',
                border: '1px solid var(--nf-line)',
                color: 'var(--nf-ink)',
              }}
            >
              {currentTheme?.swatch && (
                <span className="inline-flex -space-x-0.5">
                  {currentTheme.swatch.slice(0, 2).map((c, idx) => (
                    <span key={idx} className="w-2.5 h-2.5 rounded-full border border-white/60" style={{ background: c }} />
                  ))}
                </span>
              )}
              <span className="hidden sm:inline max-w-[82px] truncate">{currentTheme?.name ?? 'Design'}</span>
              <Palette className="w-3 h-3 sm:hidden" />
            </button>

            {designOpen && (
              <div
                className="absolute right-0 top-full mt-2 z-50 w-80 rounded-2xl p-3 space-y-3 text-[12px]"
                style={{
                  background: 'var(--nf-surface)',
                  border: '1px solid var(--nf-line)',
                  boxShadow: 'var(--nf-shadow-md)',
                }}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">PDF Theme &amp; Layout</span>
                  <span className="text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>Instant swap</span>
                </div>
                <div className="grid grid-cols-2 gap-1.5 max-h-60 overflow-y-auto pr-1">
                  {themes.map((t) => {
                    const active = selectedTheme === t.id
                    return (
                      <button
                        key={t.id}
                        onClick={() => {
                          onSelectTheme(t.id)
                          setDesignOpen(false)
                        }}
                        className="rounded-xl p-1.5 text-left nf-transition"
                        style={{
                          background: active ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                          border: active ? '1.5px solid var(--nf-accent)' : '1px solid var(--nf-line)',
                        }}
                      >
                        <MiniThemeThumb swatch={t.swatch} isDark={t.is_dark_page} />
                        <div className="mt-1 flex items-center justify-between gap-1 text-[10.5px] font-medium">
                          <span className="truncate">{t.name}</span>
                          {t.print_warning && (
                            <span title="Uses heavy ink if printed">
                              <AlertTriangle className="w-3 h-3 text-amber-500 shrink-0" />
                            </span>
                          )}
                        </div>
                      </button>
                    )
                  })}
                </div>
                <div className="grid grid-cols-2 gap-2 pt-1 border-t" style={{ borderColor: 'var(--nf-line)' }}>
                  <label className="space-y-1">
                    <span className="text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>Layout</span>
                    <select
                      value={layout}
                      onChange={(e) => onSelectLayout(e.target.value as PdfLayout)}
                      className="w-full rounded-lg px-2 py-1 text-[11px] bg-transparent"
                      style={{ border: '1px solid var(--nf-line)', background: 'var(--nf-bg)' }}
                    >
                      <option value="flowing">Flowing</option>
                      <option value="cheatsheet_2col">2-Col Cheat Sheet</option>
                      <option value="cheatsheet_3col">3-Col Cheat Sheet</option>
                      <option value="cornell">Cornell Notes</option>
                      <option value="interview_card">Interview Card</option>
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="text-[10.5px]" style={{ color: 'var(--nf-muted)' }}>Code blocks</span>
                    <select
                      value={codeTheme}
                      onChange={(e) => onSelectCodeTheme(e.target.value as 'dark' | 'light')}
                      className="w-full rounded-lg px-2 py-1 text-[11px] bg-transparent"
                      style={{ border: '1px solid var(--nf-line)', background: 'var(--nf-bg)' }}
                    >
                      <option value="dark">Dark card</option>
                      <option value="light">Print light</option>
                    </select>
                  </label>
                </div>
              </div>
            )}
          </div>

          {/* Export PDF split button */}
          <div className="relative inline-flex">
            <button
              disabled={exporting || !markdown.trim()}
              onClick={onExportPdf}
              className="inline-flex items-center gap-1.5 pl-2.5 pr-2 py-1.5 rounded-l-lg text-[11.5px] font-medium nf-transition disabled:opacity-45"
              style={{
                background: 'var(--nf-accent)',
                color: 'var(--nf-accent-ink)',
              }}
            >
              {exporting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
              <span>Export PDF</span>
            </button>
            <button
              aria-label="More export formats and lint warnings"
              onClick={() => {
                setExportOpen((o) => !o)
                setDesignOpen(false)
              }}
              className="px-1.5 py-1.5 rounded-r-lg border-l border-white/25 nf-transition"
              style={{
                background: 'var(--nf-accent)',
                color: 'var(--nf-accent-ink)',
              }}
            >
              <ChevronDown className="w-3.5 h-3.5" />
            </button>

            {exportOpen && (
              <div
                className="absolute right-0 top-full mt-2 z-50 w-64 rounded-2xl p-2 space-y-1 text-[12px]"
                style={{
                  background: 'var(--nf-surface)',
                  border: '1px solid var(--nf-line)',
                  boxShadow: 'var(--nf-shadow-md)',
                }}
              >
                {/* PDF Lint Summary inside Export popover */}
                <div
                  className="rounded-xl p-2 space-y-1 text-[11px]"
                  style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
                >
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1 font-semibold">
                      {lintResult ? (
                        lintResult.passed ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                        )
                      ) : (
                        <ShieldCheck className="w-3.5 h-3.5" style={{ color: 'var(--nf-muted)' }} />
                      )}
                      PDF Lint
                    </span>
                    <button
                      onClick={onRunLint}
                      className="text-[10.5px] font-medium underline"
                      style={{ color: 'var(--nf-accent)' }}
                    >
                      Run
                    </button>
                  </div>
                  {lintResult ? (
                    lintResult.warnings.length === 0 ? (
                      <div className="text-emerald-700">All checks passed ({lintResult.page_count}p).</div>
                    ) : (
                      <ul className="space-y-0.5 text-amber-700 list-disc pl-4">
                        {lintResult.warnings.slice(0, 4).map((w, i) => (
                          <li key={i}>{w.message}</li>
                        ))}
                      </ul>
                    )
                  ) : (
                    <div style={{ color: 'var(--nf-muted)' }}>Checks orphans, overflow, blank pages, fonts &amp; bookmarks.</div>
                  )}
                </div>

                <div className="my-1 border-t" style={{ borderColor: 'var(--nf-line)' }} />
                {([
                  ['md', 'Markdown (.md)'],
                  ['html', 'Self-contained HTML (.html)'],
                  ['docx', 'Word Document (.docx)'],
                  ['pptx', 'Slides (.pptx)'],
                  ['png', 'Page Images (PNG ZIP)'],
                  ['anki', 'Flashcards (Anki CSV)'],
                  ['json', 'Document JSON'],
                  ['zip', 'Full Project Archive (.zip)'],
                ] as const).map(([fmt, lbl]) => (
                  <button
                    key={fmt}
                    disabled={!markdown.trim()}
                    onClick={() => {
                      onExportFormat(fmt)
                      setExportOpen(false)
                    }}
                    className="w-full text-left px-3 py-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 disabled:opacity-40"
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            )}
          </div>

          <button
            aria-label="Close document panel"
            onClick={onClose}
            className="p-1.5 ml-0.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5"
            style={{ color: 'var(--nf-muted)' }}
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Body area */}
      <div className="flex-1 overflow-y-auto p-5">
        {selectedElementMd && tab === 'live' && (
          <ElementToolbar
            selectedMd={selectedElementMd}
            busy={editBusy}
            activeAction={editAction}
            errorMsg={editError}
            onAction={onEditElement}
            onClose={() => onSelectElementMd(null)}
          />
        )}

        {tab === 'markdown' ? (
          <div className="h-full min-h-[500px] rounded-2xl overflow-hidden border" style={{ borderColor: 'var(--nf-line)' }}>
            <CodeMirrorEditor value={markdown} onChange={onChangeMarkdown} />
          </div>
        ) : tab === 'figures' ? (
          <FiguresPanel
            projectId={projectId}
            sectionTitles={Array.from(markdown.matchAll(/^##\s+(.+)$/gm)).map((m) => m[1].trim())}
            onMarkdownChange={(md) => onChangeMarkdown(md)}
          />
        ) : tab === 'quality' ? (
          <QualityReportPanel markdown={markdown} onApplyFixes={(fixed) => onChangeMarkdown(fixed)} />
        ) : tab === 'study' ? (
          <StudyPanel projectId={projectId} onMarkdownChange={(md) => onChangeMarkdown(md)} />
        ) : tab === 'pages' ? (
          <div className="h-full min-h-[75vh] flex flex-col gap-2">
            <div className="flex items-center justify-between text-[11px] px-1" style={{ color: 'var(--nf-muted)' }}>
              <span>
                {previewLoading
                  ? 'Rendering exact PDF design preview…'
                  : `Exact PDF Preview · ${currentTheme?.name ?? selectedTheme} (${layout}, ${codeTheme} code)`}
              </span>
              {previewLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" style={{ color: 'var(--nf-accent)' }} />}
            </div>
            <div
              className="flex-1 rounded-2xl overflow-hidden border"
              style={{ borderColor: 'var(--nf-line)', background: currentTheme?.bg ?? '#FFFFFF', boxShadow: 'var(--nf-shadow-sm)' }}
            >
              <iframe
                key={`${selectedTheme}-${layout}-${codeTheme}`}
                title="Exact themed PDF preview"
                srcDoc={pdfPreviewHtml}
                className="w-full h-full min-h-[72vh] border-0"
                style={{ transform: zoom !== 100 ? `scale(${zoom / 100})` : undefined, transformOrigin: 'top center' }}
                sandbox="allow-scripts allow-same-origin"
              />
            </div>
          </div>
        ) : (
          <div
            data-doc-dark={currentTheme?.is_dark_page ? 'true' : undefined}
            data-doc-layout={layout}
            className={`mx-auto p-8 md:p-11 min-h-[75vh] nf-transition ${
              layout === 'cheatsheet_2col'
                ? 'nf-live-col2'
                : layout === 'cheatsheet_3col'
                  ? 'nf-live-col3'
                  : ''
            }`}
            style={{
              maxWidth: layout === 'cheatsheet_2col' || layout === 'cheatsheet_3col' ? '960px' : '820px',
              boxShadow: 'var(--nf-shadow-sm)',
              zoom: zoom / 100,
              ...liveThemeVars,
            }}
            onClick={(e) => {
              const target = e.target as HTMLElement
              const blockEl = target.closest('p, h2, h3, blockquote, li')
              if (blockEl && blockEl.textContent && !streaming) {
                const txt = blockEl.textContent.trim()
                if (txt.length >= 12) onSelectElementMd(txt)
              }
            }}
            title={streaming ? undefined : 'Click a paragraph or heading to edit it with AI'}
          >
            {markdown.trim() ? (
              <ContinuousMarkdownPreview
                markdown={markdown}
                streaming={streaming}
                codeTheme={codeTheme}
                sources={sources}
                onRemoveAiAdded={onRemoveAiAdded}
                onMermaidFixed={onMermaidFixed}
              />
            ) : (
              <div className="py-24 text-center space-y-2" style={{ color: '#6B675F' }}>
                <div className="nf-serif text-xl" style={{ color: '#1F1E1D' }}>
                  {title || 'Untitled notes'}
                </div>
                <p className="text-[13px]">Your generated notes will stream live right here.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
