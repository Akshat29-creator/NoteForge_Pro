import React, { useState } from 'react'
import {
  AlertTriangle,
  Eye,
  FileCode,
  FileImage,
  FileSpreadsheet,
  FileText,
  ImagePlus,
  Loader2,
  RotateCw,
  Sparkles,
  Trash2,
} from 'lucide-react'
import type { IncludeMode, SourceItem } from '../types'

interface SourcesInspectorProps {
  sources: SourceItem[]
  uploading: boolean
  onUploadFiles: (files: FileList | File[], runVision: boolean) => void
  onRunVision: (sourceId: string) => Promise<void>
  onTransform: (sourceId: string, rotateDeg: number, enhance: boolean) => Promise<void>
  onUpdate: (sourceId: string, patch: { caption?: string; include_mode?: IncludeMode }) => Promise<void>
  onDelete: (sourceId: string) => Promise<void>
  onInsertTag: (tag: string) => void
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function iconFor(type: string) {
  if (type === 'image') return <FileImage className="w-3.5 h-3.5 text-pink-400" />
  if (type === 'code' || type === 'json') return <FileCode className="w-3.5 h-3.5 text-emerald-400" />
  if (type === 'csv' || type === 'xlsx') return <FileSpreadsheet className="w-3.5 h-3.5 text-amber-400" />
  return <FileText className="w-3.5 h-3.5 text-sky-400" />
}

export const SourcesInspector: React.FC<SourcesInspectorProps> = ({
  sources,
  uploading,
  onUploadFiles,
  onRunVision,
  onTransform,
  onUpdate,
  onDelete,
  onInsertTag,
}) => {
  const [busyId, setBusyId] = useState<string | null>(null)
  const [dragActive, setDragActive] = useState(false)

  const totalTokens = sources
    .filter((s) => s.include_mode !== 'ignore')
    .reduce((acc, s) => acc + (s.est_tokens || 0), 0)

  const handleAction = async (id: string, fn: () => Promise<void>) => {
    setBusyId(id)
    try {
      await fn()
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="space-y-3 text-xs">
      {/* Dropzone */}
      <label
        onDragOver={(e) => {
          e.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragActive(false)
          if (e.dataTransfer.files.length) onUploadFiles(e.dataTransfer.files, false)
        }}
        className={`flex flex-col items-center justify-center p-3 rounded-xl border border-dashed cursor-pointer transition text-center ${
          dragActive
            ? 'border-indigo-400 bg-indigo-500/15'
            : 'border-ink-600 bg-ink-850/70 hover:border-indigo-500/60 hover:bg-ink-800'
        }`}
      >
        <input
          type="file"
          multiple
          className="hidden"
          onChange={(e) => {
            if (e.target.files?.length) {
              onUploadFiles(e.target.files, false)
              e.target.value = ''
            }
          }}
        />
        {uploading ? (
          <Loader2 className="w-5 h-5 text-indigo-400 animate-spin mb-1" />
        ) : (
          <ImagePlus className="w-5 h-5 text-indigo-400 mb-1" />
        )}
        <div className="font-semibold text-slate-200">
          {uploading ? 'Extracting…' : 'Drop files or click to add'}
        </div>
        <div className="text-[10px] text-slate-400 mt-0.5 leading-snug">
          PDF, DOCX, PPTX, XLSX, CSV, MD, code, HTML, EPUB, images — or press{' '}
          <kbd className="px-1 rounded bg-ink-950 border border-ink-600 text-[9px]">Ctrl+V</kbd>{' '}
          to paste a screenshot!
        </div>
      </label>

      {/* Summary bar */}
      <div className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-ink-950 border border-ink-700 text-[10px]">
        <span className="text-slate-400">
          <strong className="text-slate-200">{sources.length}</strong> source(s)
        </span>
        <span className="font-mono text-indigo-300">~{totalTokens.toLocaleString()} tok</span>
      </div>

      {/* Sources list */}
      {sources.length === 0 ? (
        <div className="text-[11px] text-slate-500 text-center py-6">
          No files or images attached yet.
        </div>
      ) : (
        <div className="space-y-2.5">
          {sources.map((s) => {
            const isBusy = busyId === s.id
            const isImg = s.source_type === 'image'
            return (
              <div
                key={s.id}
                className={`rounded-xl border p-2.5 space-y-2 transition ${
                  s.include_mode === 'ignore'
                    ? 'border-ink-700/50 bg-ink-900/40 opacity-55'
                    : 'border-ink-700 bg-ink-850'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2 min-w-0">
                    {iconFor(s.source_type)}
                    <div className="min-w-0">
                      <div className="font-medium text-slate-200 truncate" title={s.filename}>
                        {s.filename}
                      </div>
                      <div className="text-[10px] text-slate-500 flex flex-wrap gap-1.5 mt-0.5">
                        <span className="uppercase">{s.source_type}</span>
                        <span>· {formatBytes(s.size_bytes)}</span>
                        <span>· lang: {s.language}</span>
                        {s.est_tokens > 0 && <span>· ~{s.est_tokens} tok</span>}
                      </div>
                    </div>
                  </div>
                  <button
                    onClick={() => void handleAction(s.id, () => onDelete(s.id))}
                    className="text-slate-500 hover:text-rose-400 shrink-0"
                    title="Delete source"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>

                {/* Thumbnail + editable caption for images */}
                {isImg && (
                  <>
                    <div className="relative rounded-lg overflow-hidden border border-ink-700 bg-ink-950 max-h-28 flex items-center justify-center">
                      <img
                        src={`/api/sources/${s.id}/file?t=${encodeURIComponent(s.created_at)}`}
                        alt={s.caption || s.filename}
                        className="max-h-28 w-auto object-contain"
                      />
                    </div>
                    <input
                      type="text"
                      defaultValue={s.caption || ''}
                      onBlur={(e) => {
                        if (e.target.value !== (s.caption || '')) {
                          void onUpdate(s.id, { caption: e.target.value })
                        }
                      }}
                      placeholder="Image caption / alt text…"
                      className="w-full rounded bg-ink-950 border border-ink-700 px-2 py-1 text-[11px] text-slate-200 focus:outline-none focus:border-indigo-500"
                    />
                    <div className="flex flex-wrap gap-1">
                      <button
                        disabled={isBusy}
                        onClick={() => void handleAction(s.id, () => onRunVision(s.id))}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-indigo-600/80 hover:bg-indigo-600 text-white text-[10px] font-medium disabled:opacity-50"
                        title="Run vision model OCR + caption (auto-offloads GPU after)"
                      >
                        {isBusy ? (
                          <Loader2 className="w-3 h-3 animate-spin" />
                        ) : (
                          <Eye className="w-3 h-3" />
                        )}
                        OCR + Caption
                      </button>
                      <button
                        disabled={isBusy}
                        onClick={() => void handleAction(s.id, () => onTransform(s.id, 90, false))}
                        className="inline-flex items-center gap-1 px-1.5 py-1 rounded bg-ink-800 hover:bg-ink-700 border border-ink-700 text-slate-300 text-[10px]"
                        title="Rotate 90°"
                      >
                        <RotateCw className="w-3 h-3" />
                      </button>
                      <button
                        disabled={isBusy}
                        onClick={() => void handleAction(s.id, () => onTransform(s.id, 0, true))}
                        className="inline-flex items-center gap-1 px-1.5 py-1 rounded bg-ink-800 hover:bg-ink-700 border border-ink-700 text-emerald-300 text-[10px]"
                        title="Enhance contrast & sharpness for scan OCR"
                      >
                        <Sparkles className="w-3 h-3" />
                        Enhance
                      </button>
                      <button
                        onClick={() =>
                          onInsertTag(
                            `\n![[img:${s.filename}|${s.caption || s.filename}|size=half|align=center]]\n`,
                          )
                        }
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-ink-800 hover:bg-ink-700 border border-ink-700 text-sky-300 text-[10px]"
                        title="Insert image tag directly into Markdown notes"
                      >
                        + Insert
                      </button>
                    </div>
                  </>
                )}

                {/* Include mode selector */}
                <select
                  value={s.include_mode}
                  onChange={(e) =>
                    void onUpdate(s.id, { include_mode: e.target.value as IncludeMode })
                  }
                  className="w-full rounded bg-ink-950 border border-ink-700 px-2 py-1 text-[10px] text-slate-300"
                >
                  <option value="must_include">Must Include (in notes &amp; PDF)</option>
                  <option value="reference_only">Reference Only (context for AI)</option>
                  <option value="ignore">Ignore (skip completely)</option>
                </select>

                {/* Quality warnings */}
                {s.warnings.length > 0 && (
                  <div className="space-y-1">
                    {s.warnings.map((w, wi) => (
                      <div
                        key={wi}
                        className="flex items-start gap-1.5 text-[10px] text-amber-300 bg-amber-950/40 border border-amber-500/30 rounded px-2 py-1"
                      >
                        <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                )}

                {/* OCR text snippet preview */}
                {isImg && s.extracted_text && (
                  <details className="text-[10px] text-slate-400">
                    <summary className="cursor-pointer hover:text-slate-200">
                      Extracted OCR text ({s.extracted_text.length} chars)
                    </summary>
                    <pre className="mt-1 max-h-24 overflow-y-auto bg-ink-950 p-2 rounded border border-ink-700 whitespace-pre-wrap font-mono text-[9.5px] text-slate-300">
                      {s.extracted_text}
                    </pre>
                  </details>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
