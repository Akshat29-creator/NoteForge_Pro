import React from 'react'
import { Download, ExternalLink, Eye, FileDown, Loader2, Palette } from 'lucide-react'
import type { PdfExportResult, PdfLayout, ThemeMeta } from '../types'

interface PdfDesignPanelProps {
  themes: ThemeMeta[]
  selectedTheme: string
  layout: PdfLayout
  codeTheme: 'dark' | 'light'
  pageSize: 'A4' | 'Letter'
  quality: 'screen' | 'print' | 'small'
  includeCover: boolean
  includeToc: boolean
  includeGlossary: boolean
  includeFormulaSheet: boolean
  includeTopTen: boolean
  includeKeyDates: boolean
  includeSelftest: boolean
  includeSrs: boolean
  includeQr: boolean
  colorblindSafe: boolean
  accentOverride: string
  logoDataUri: string
  headerText: string
  subtitle: string
  author: string
  watermark: string
  pdfa: boolean
  exporting: boolean
  lastExport: PdfExportResult | null
  onChange: (patch: Record<string, unknown>) => void
  onPreviewHtml: () => void
  onExportPdf: () => void
}

const LAYOUT_OPTIONS: Array<{ id: PdfLayout; label: string }> = [
  { id: 'flowing', label: 'Flowing' },
  { id: 'cheatsheet_2col', label: '2-Col Sheet' },
  { id: 'cheatsheet_3col', label: '3-Col Sheet' },
  { id: 'cornell', label: 'Cornell' },
  { id: 'interview_card', label: 'Interview Card' },
]

export const PdfDesignPanel: React.FC<PdfDesignPanelProps> = ({
  themes,
  selectedTheme,
  layout,
  codeTheme,
  pageSize,
  quality,
  includeCover,
  includeToc,
  includeGlossary,
  includeFormulaSheet,
  includeTopTen,
  includeKeyDates,
  includeSelftest,
  includeSrs,
  includeQr,
  colorblindSafe,
  accentOverride,
  logoDataUri,
  headerText,
  subtitle,
  author,
  watermark,
  pdfa,
  exporting,
  lastExport,
  onChange,
  onPreviewHtml,
  onExportPdf,
}) => {
  return (
    <div className="space-y-3.5 text-xs">
      {/* Theme Swatch Picker */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-slate-200 flex items-center gap-1.5">
            <Palette className="w-3.5 h-3.5 text-pink-400" />
            Colorful PDF Templates
          </span>
          <button
            onClick={() => onChange({ theme: 'auto' })}
            className={`text-[10px] px-1.5 py-0.5 rounded border ${
              selectedTheme === 'auto'
                ? 'border-indigo-500 bg-indigo-500/20 text-indigo-300'
                : 'border-ink-700 text-slate-400 hover:text-slate-200'
            }`}
          >
            Auto
          </button>
        </div>

        <div className="grid grid-cols-1 gap-1.5">
          {themes.map((t) => {
            const active = selectedTheme === t.id
            return (
              <button
                key={t.id}
                onClick={() => onChange({ theme: t.id })}
                className={`text-left rounded-lg p-2 border transition flex items-center gap-2.5 ${
                  active
                    ? 'border-indigo-400 bg-indigo-500/15 shadow-sm'
                    : 'border-ink-700 bg-ink-850 hover:border-ink-600'
                }`}
              >
                <div className="flex -space-x-1 shrink-0">
                  {t.swatch.map((col, idx) => (
                    <span
                      key={idx}
                      className="w-4 h-4 rounded-full border border-white/40 shadow-sm"
                      style={{ backgroundColor: col }}
                    />
                  ))}
                </div>
                <div className="min-w-0">
                  <div className="text-[11px] font-semibold text-slate-100 truncate">
                    {t.name}
                  </div>
                  <div className="text-[9.5px] text-slate-400 truncate">{t.tagline}</div>
                </div>
              </button>
            )
          })}
        </div>
      </div>

      {/* Layout */}
      <div className="space-y-1.5 pt-2 border-t border-ink-700/60">
        <div className="text-[11px] font-semibold text-slate-300">Page Layout</div>
        <div className="grid grid-cols-2 gap-1">
          {LAYOUT_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              onClick={() => onChange({ layout: opt.id })}
              className={`py-1 px-2 rounded-md border text-[10.5px] font-medium transition ${
                layout === opt.id
                  ? 'border-indigo-500 bg-indigo-600 text-white'
                  : 'border-ink-700 bg-ink-850 text-slate-300 hover:bg-ink-800'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* Metadata & Custom Brand fields */}
      <div className="space-y-2 pt-2 border-t border-ink-700/60">
        <div className="text-[11px] font-semibold text-slate-300">Brand &amp; Accessibility</div>
        <input
          type="text"
          value={subtitle}
          onChange={(e) => onChange({ subtitle: e.target.value })}
          placeholder="Cover subtitle (optional)"
          className="w-full rounded bg-ink-950 border border-ink-700 px-2 py-1 text-[11px] text-slate-200"
        />
        <div className="grid grid-cols-2 gap-1.5">
          <input
            type="text"
            value={author}
            onChange={(e) => onChange({ author: e.target.value })}
            placeholder="Author"
            className="w-full rounded bg-ink-950 border border-ink-700 px-2 py-1 text-[11px] text-slate-200"
          />
          <input
            type="text"
            value={watermark}
            onChange={(e) => onChange({ watermark: e.target.value })}
            placeholder="Watermark"
            className="w-full rounded bg-ink-950 border border-ink-700 px-2 py-1 text-[11px] text-slate-200"
          />
        </div>
        <input
          type="text"
          value={headerText}
          onChange={(e) => onChange({ headerText: e.target.value })}
          placeholder="Custom running header text (optional)"
          className="w-full rounded bg-ink-950 border border-ink-700 px-2 py-1 text-[11px] text-slate-200"
        />
        <div className="flex items-center justify-between gap-2 text-[10.5px]">
          <label className="flex items-center gap-1.5 text-slate-300">
            <input
              type="color"
              value={accentOverride || '#4f46e5'}
              onChange={(e) => onChange({ accentOverride: e.target.value })}
              className="w-6 h-5 rounded border border-ink-600 bg-transparent cursor-pointer"
            />
            <span>Accent (WCAG auto-fix)</span>
          </label>
          {accentOverride && (
            <button
              onClick={() => onChange({ accentOverride: '' })}
              className="text-[10px] text-slate-400 hover:text-slate-200"
            >
              Reset
            </button>
          )}
        </div>
        <div className="flex items-center justify-between gap-2 text-[10.5px]">
          <label className="px-2 py-1 rounded bg-ink-850 border border-ink-700 hover:border-indigo-500 text-slate-300 cursor-pointer">
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (!file) return
                const reader = new FileReader()
                reader.onload = () => onChange({ logoDataUri: String(reader.result || '') })
                reader.readAsDataURL(file)
              }}
            />
            {logoDataUri ? 'Change Brand Logo' : 'Upload Brand Logo'}
          </label>
          {logoDataUri && (
            <button
              onClick={() => onChange({ logoDataUri: '' })}
              className="text-[10px] text-rose-300 hover:text-rose-200"
            >
              Clear logo
            </button>
          )}
        </div>
      </div>

      {/* Extra Generated Sections */}
      <div className="space-y-1.5 pt-2 border-t border-ink-700/60">
        <div className="text-[11px] font-semibold text-slate-300">Extra Generated Sections</div>
        <div className="grid grid-cols-2 gap-1.5 text-[10.5px] text-slate-300">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeCover} onChange={(e) => onChange({ includeCover: e.target.checked })} className="accent-indigo-500" />
            Cover Page
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeToc} onChange={(e) => onChange({ includeToc: e.target.checked })} className="accent-indigo-500" />
            Contents (TOC)
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeGlossary} onChange={(e) => onChange({ includeGlossary: e.target.checked })} className="accent-indigo-500" />
            Glossary
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeFormulaSheet} onChange={(e) => onChange({ includeFormulaSheet: e.target.checked })} className="accent-indigo-500" />
            Formula Sheet
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeTopTen} onChange={(e) => onChange({ includeTopTen: e.target.checked })} className="accent-indigo-500" />
            Top 10 Summary
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeKeyDates} onChange={(e) => onChange({ includeKeyDates: e.target.checked })} className="accent-indigo-500" />
            Key Dates
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeSelftest} onChange={(e) => onChange({ includeSelftest: e.target.checked })} className="accent-indigo-500" />
            Self-Test + Key
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeSrs} onChange={(e) => onChange({ includeSrs: e.target.checked })} className="accent-indigo-500" />
            SRS Schedule
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={includeQr} onChange={(e) => onChange({ includeQr: e.target.checked })} className="accent-indigo-500" />
            Flashcard QR
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={colorblindSafe} onChange={(e) => onChange({ colorblindSafe: e.target.checked })} className="accent-emerald-500" />
            Colorblind-Safe
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer col-span-2">
            <input type="checkbox" checked={pdfa} onChange={(e) => onChange({ pdfa: e.target.checked })} className="accent-indigo-500" />
            PDF/A (best-effort; Ghostscript if installed)
          </label>
        </div>
      </div>

      {/* Page Size, Code Theme, Quality */}
      <div className="grid grid-cols-3 gap-1.5 text-[10px]">
        <select
          value={pageSize}
          onChange={(e) => onChange({ pageSize: e.target.value })}
          className="rounded bg-ink-950 border border-ink-700 px-1.5 py-1 text-slate-200"
        >
          <option value="A4">A4</option>
          <option value="Letter">Letter</option>
        </select>
        <select
          value={codeTheme}
          onChange={(e) => onChange({ codeTheme: e.target.value })}
          className="rounded bg-ink-950 border border-ink-700 px-1.5 py-1 text-slate-200"
        >
          <option value="dark">Code: Dark</option>
          <option value="light">Code: Light</option>
        </select>
        <select
          value={quality}
          onChange={(e) => onChange({ quality: e.target.value })}
          className="rounded bg-ink-950 border border-ink-700 px-1.5 py-1 text-slate-200"
        >
          <option value="print">Print</option>
          <option value="screen">Screen</option>
          <option value="small">Small</option>
        </select>
      </div>

      {/* Action Buttons */}
      <div className="space-y-1.5 pt-1">
        <button
          onClick={onPreviewHtml}
          className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg bg-ink-800 hover:bg-ink-700 border border-ink-600 text-slate-200 font-medium transition"
        >
          <Eye className="w-3.5 h-3.5 text-sky-400" />
          Preview Themed Magazine Layout
        </button>
        <button
          disabled={exporting}
          onClick={onExportPdf}
          className="w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 disabled:opacity-50 text-white font-semibold shadow-lg shadow-indigo-500/20 transition"
        >
          {exporting ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              Rendering PDF (0 MB VRAM)…
            </>
          ) : (
            <>
              <FileDown className="w-4 h-4" />
              Export Colorful PDF
            </>
          )}
        </button>
      </div>

      {/* Last export summary */}
      {lastExport && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 p-2.5 space-y-1.5 text-[11px]">
          <div className="font-semibold text-emerald-300">
            PDF Ready · {lastExport.page_count} {lastExport.page_count === 1 ? 'page' : 'pages'} (pypdf exact)
          </div>
          <div className="text-[10px] text-slate-300 font-mono truncate">
            {lastExport.filename} ({lastExport.size_kb} KB)
          </div>
          {lastExport.warnings.length > 0 && (
            <div className="text-[10px] text-amber-300">
              {lastExport.warnings.join(' · ')}
            </div>
          )}
          <div className="flex items-center gap-2 pt-0.5">
            <a
              href={lastExport.download_url}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-[10px] font-medium"
            >
              <Download className="w-3 h-3" />
              Download
            </a>
            <a
              href={lastExport.inline_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-ink-800 hover:bg-ink-700 border border-ink-600 text-slate-200 text-[10px]"
            >
              <ExternalLink className="w-3 h-3" />
              Open
            </a>
          </div>
        </div>
      )}
    </div>
  )
}
