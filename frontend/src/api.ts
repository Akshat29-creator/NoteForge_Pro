import type {
  ApiErrorPayload,
  AppSettings,
  ChatMessage,
  DesignDecision,
  DocumentState,
  IncludeMode,
  LintResult,
  PdfExportResult,
  PdfLayout,
  Project,
  SourceItem,
  SpeedPreset,
  SystemStatus,
  TelemetrySnapshot,
} from './types'

export async function fetchSystemStatus(): Promise<SystemStatus> {
  const res = await fetch('/api/system/status')
  if (!res.ok) throw new Error(`Status error: ${res.status}`)
  return res.json()
}

export async function fetchTelemetry(): Promise<TelemetrySnapshot> {
  const res = await fetch('/api/system/telemetry')
  if (!res.ok) throw new Error(`Telemetry error: ${res.status}`)
  return res.json()
}

export async function unloadGpuModels(): Promise<{ unloaded: string[]; telemetry: TelemetrySnapshot }> {
  const res = await fetch('/api/system/unload', { method: 'POST' })
  if (!res.ok) throw new Error(`Unload failed: ${res.status}`)
  return res.json()
}

export async function patchSettings(patch: Partial<AppSettings>): Promise<AppSettings> {
  const res = await fetch('/api/settings', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error(`Settings update failed: ${res.status}`)
  return res.json()
}

export async function listProjects(): Promise<Project[]> {
  const res = await fetch('/api/projects')
  if (!res.ok) throw new Error(`Failed to load projects: ${res.status}`)
  return res.json()
}

export async function createProject(title: string, cs_domain?: string): Promise<Project> {
  const res = await fetch('/api/projects', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, cs_domain: cs_domain ?? null, note_mode: 'auto', theme: 'auto' }),
  })
  if (!res.ok) throw new Error(`Failed to create project: ${res.status}`)
  return res.json()
}

export async function updateProject(
  projectId: string,
  patch: Partial<Pick<Project, 'title' | 'folder' | 'tags' | 'note_mode' | 'cs_domain' | 'theme' | 'language'>>,
): Promise<Project> {
  const res = await fetch(`/api/projects/${projectId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error(`Failed to update project: ${res.status}`)
  return res.json()
}

export async function deleteProject(projectId: string): Promise<void> {
  const res = await fetch(`/api/projects/${projectId}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(`Failed to delete project: ${res.status}`)
}

export async function duplicateProject(projectId: string): Promise<Project> {
  const bundle = await fetchProjectBundle(projectId)
  const copy = await createProject(`${bundle.project.title} (Copy)`, bundle.project.cs_domain ?? undefined)
  if (bundle.document?.markdown) {
    await saveDocument(copy.id, bundle.document.markdown, 'Duplicated from project')
  }
  await updateProject(copy.id, { theme: bundle.project.theme, note_mode: bundle.project.note_mode })
  return copy
}

export async function directDesign(payload: {
  project_id?: string
  text?: string
  domain?: string
  note_mode?: string
  length_choice?: string
  target_pages?: number
  purpose?: string
  medium?: string
  accent_override?: string
}): Promise<DesignDecision> {
  const res = await fetch('/api/design/direct', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Design Director error: ${res.status}`)
  return res.json()
}

export async function saveDesignOverride(domain: string, theme: string): Promise<{ overrides: Record<string, string> }> {
  const res = await fetch('/api/preferences/design', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ domain, theme }),
  })
  if (!res.ok) throw new Error(`Save design override failed: ${res.status}`)
  return res.json()
}

export async function deleteDesignOverride(domain: string): Promise<{ overrides: Record<string, string> }> {
  const res = await fetch(`/api/preferences/design/${encodeURIComponent(domain)}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(`Delete design override failed: ${res.status}`)
  return res.json()
}

export async function lintPdfDocument(payload: {
  project_id: string
  markdown?: string
  persist?: boolean
  title?: string
  theme?: string
  layout?: string
  include_cover?: boolean
  include_toc?: boolean
  target_min?: number
  target_max?: number
}): Promise<LintResult> {
  const res = await fetch('/api/pdf/lint', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`PDF Lint error: ${res.status}`)
  return res.json()
}

export async function fetchDiagnostics(): Promise<Record<string, unknown>> {
  const res = await fetch('/api/system/diagnostics')
  if (!res.ok) throw new Error(`Diagnostics error: ${res.status}`)
  return res.json()
}

export async function clearExportCache(): Promise<{ cleared_files: number }> {
  const res = await fetch('/api/system/clear-cache', { method: 'POST' })
  if (!res.ok) throw new Error(`Clear cache error: ${res.status}`)
  return res.json()
}

export async function fetchProjectBundle(projectId: string): Promise<{
  project: Project
  document: DocumentState
  messages: ChatMessage[]
  sources: SourceItem[]
}> {
  const res = await fetch(`/api/projects/${projectId}`)
  if (!res.ok) throw new Error(`Failed to load project: ${res.status}`)
  return res.json()
}

export async function appendProjectMessage(
  projectId: string,
  payload: {
    role: 'user' | 'assistant' | 'system'
    content: string
    model?: string
    stats_json?: Record<string, unknown>
  },
): Promise<ChatMessage> {
  const res = await fetch(`/api/projects/${projectId}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Failed to save message: ${res.status}`)
  return res.json()
}

export async function saveDocument(
  projectId: string,
  markdown: string,
  summary = 'Manual edit',
): Promise<DocumentState> {
  const res = await fetch(`/api/projects/${projectId}/document`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ markdown, summary }),
  })
  if (!res.ok) throw new Error(`Failed to save document: ${res.status}`)
  return res.json()
}

export async function uploadSourceFile(
  projectId: string,
  file: File,
  runVision = false,
): Promise<{ source: SourceItem; children: SourceItem[] }> {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('run_vision', runVision ? 'true' : 'false')
  const res = await fetch(`/api/projects/${projectId}/upload`, {
    method: 'POST',
    body: fd,
  })
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`)
  return res.json()
}

export async function runSourceVision(
  sourceId: string,
): Promise<{ source: SourceItem; warnings: string[]; gpu_offloaded: boolean }> {
  const res = await fetch(`/api/sources/${sourceId}/vision`, { method: 'POST' })
  if (!res.ok) throw new Error(`Vision OCR failed: ${res.status}`)
  return res.json()
}

export async function transformSourceImage(
  sourceId: string,
  rotateDeg: number,
  enhance: boolean,
): Promise<{ source: SourceItem; warnings: string[] }> {
  const res = await fetch(
    `/api/sources/${sourceId}/transform?rotate_deg=${rotateDeg}&enhance=${enhance}`,
    { method: 'POST' },
  )
  if (!res.ok) throw new Error(`Image transform failed: ${res.status}`)
  return res.json()
}

export async function updateSource(
  sourceId: string,
  patch: { caption?: string; include_mode?: IncludeMode },
): Promise<SourceItem> {
  const res = await fetch(`/api/sources/${sourceId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error(`Source update failed: ${res.status}`)
  return res.json()
}

export async function deleteSource(sourceId: string): Promise<void> {
  const res = await fetch(`/api/sources/${sourceId}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(`Source delete failed: ${res.status}`)
}

export interface PdfOptions {
  project_id: string
  markdown?: string
  persist?: boolean
  title?: string
  subtitle?: string
  author?: string
  subject_badge?: string
  theme: string
  layout: PdfLayout
  code_theme: 'dark' | 'light'
  page_size: 'A4' | 'Letter'
  quality: 'screen' | 'print' | 'small'
  include_cover: boolean
  include_toc: boolean
  include_glossary: boolean
  include_formula_sheet: boolean
  include_top_ten: boolean
  include_key_dates: boolean
  include_selftest: boolean
  include_srs: boolean
  include_qr: boolean
  colorblind_safe: boolean
  accent_override?: string
  logo_data_uri?: string
  header_text?: string
  watermark_text?: string
  pdfa_best_effort: boolean
  density_level?: number
  medium?: string
  target_min?: number
  target_max?: number
}

export async function previewPdfHtml(opts: PdfOptions): Promise<string> {
  const res = await fetch('/api/export/pdf/preview-html', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(opts),
  })
  if (!res.ok) throw new Error(`Preview failed: ${res.status}`)
  return res.text()
}

export async function exportPdf(opts: PdfOptions): Promise<PdfExportResult> {
  const res = await fetch('/api/export/pdf', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(opts),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }))
    throw new Error(err.detail || `PDF export failed: ${res.status}`)
  }
  return res.json()
}

export async function cancelStream(requestId: string): Promise<void> {
  await fetch(`/api/chat/cancel/${requestId}`, { method: 'POST' })
}

export interface StreamCallbacks {
  onStart?: (data: {
    request_id: string
    model: string
    options: Record<string, unknown>
    think: boolean
    warnings: string[]
    document_mode: boolean
    resumed: boolean
  }) => void
  onMeta?: (data: { model: string; num_ctx: number; think: boolean }) => void
  onNotice?: (data: { message: string; num_ctx?: number; reason?: string }) => void
  onThinking?: (delta: string) => void
  onToken?: (delta: string, tokensPerSec: number) => void
  onDone?: (data: {
    request_id: string
    text: string
    word_count: number
    cancelled?: boolean
    tokens_per_sec?: number
    eval_count?: number
    elapsed_s?: number
    num_ctx?: number
    offloaded_models?: string[]
  }) => void
  onError?: (err: ApiErrorPayload) => void
}

export async function streamChat(
  params: {
    project_id: string
    content: string
    model: string
    num_ctx: number
    speed_preset: SpeedPreset
    deep_think: boolean
    temperature: number
    top_p: number
    top_k: number
    presence_penalty: number
    purpose: 'chat' | 'write' | 'plan' | 'verify' | 'edit'
    prompt_id?: string
    document_mode: boolean
    resume_from_text?: string
    request_id: string
  },
  callbacks: StreamCallbacks,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
    signal,
  })

  if (!res.ok || !res.body) {
    callbacks.onError?.({
      code: 'http_error',
      message: `Backend returned HTTP ${res.status}.`,
      hint: 'Check that the NoteForge FastAPI server is running.',
    })
    return
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const dispatch = (rawEvent: string) => {
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of rawEvent.split('\n')) {
      if (line.startsWith('event:')) eventName = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    }
    if (dataLines.length === 0) return
    let parsed: Record<string, unknown>
    try {
      parsed = JSON.parse(dataLines.join('\n'))
    } catch {
      return
    }
    switch (eventName) {
      case 'start':
        callbacks.onStart?.(parsed as never)
        break
      case 'meta':
        callbacks.onMeta?.(parsed as never)
        break
      case 'notice':
        callbacks.onNotice?.(parsed as never)
        break
      case 'thinking':
        callbacks.onThinking?.(String(parsed.delta ?? ''))
        break
      case 'token':
        callbacks.onToken?.(String(parsed.delta ?? ''), Number(parsed.tokens_per_sec ?? 0))
        break
      case 'done':
        callbacks.onDone?.(parsed as never)
        break
      case 'error':
        callbacks.onError?.(parsed as unknown as ApiErrorPayload)
        break
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const chunks = buffer.split('\n\n')
      buffer = chunks.pop() ?? ''
      for (const chunk of chunks) {
        if (chunk.trim()) dispatch(chunk)
      }
    }
    if (buffer.trim()) dispatch(buffer)
  } catch (err) {
    if ((err as Error).name === 'AbortError') return
    callbacks.onError?.({
      code: 'stream_dropped',
      message: `Connection lost during streaming: ${(err as Error).message}`,
      hint: 'Click Resume to continue from the last received text.',
    })
  }
}
