import React, { useCallback, useEffect, useState } from 'react'
import {
  BookOpen,
  CheckCircle2,
  Download,
  GitMerge,
  Layers,
  Loader2,
  Palette,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react'

interface Flashcard {
  id: string
  card_type: string
  topic: string
  front: string
  back: string
  fact_id: string
  repetitions?: number
  interval_days?: number
  due_date?: string | null
}

interface QuizItem {
  id: string
  type: string
  topic: string
  prompt: string
  options?: string[]
  answer: string
  fact_id: string
}

interface StudyPack {
  exists?: boolean
  flashcards: Flashcard[]
  quiz: QuizItem[]
  interview_qa: Array<{ question: string; answer: string; fact_id: string }>
  cheat_sheet_md: string
}

interface ProjectOption {
  id: string
  title: string
}

interface StylePresetItem {
  id: string
  name: string
  config: { mode_id?: string; summary_mode?: string; theme_id?: string; print_profile?: string; tone?: string }
}

interface StudyPanelProps {
  projectId: string
  onMarkdownChange: (newMd: string) => void
}

type SubTab = 'pack' | 'practice' | 'review' | 'merge' | 'factcheck' | 'compare' | 'presets'

export const StudyPanel: React.FC<StudyPanelProps> = ({ projectId, onMarkdownChange }) => {
  const [sub, setSub] = useState<SubTab>('pack')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)

  const [pack, setPack] = useState<StudyPack | null>(null)
  const [quizAnswers, setQuizAnswers] = useState<Record<string, string>>({})
  const [quizResult, setQuizResult] = useState<{
    score: number
    total: number
    accuracy: number
    weak_topics: string[]
    revision_sheet_md: string
  } | null>(null)

  const [dueCards, setDueCards] = useState<Flashcard[]>([])
  const [revealed, setRevealed] = useState<Record<string, boolean>>({})

  const [mergeText, setMergeText] = useState('')
  const [lockedText, setLockedText] = useState('')
  const [mergeResult, setMergeResult] = useState<{
    added_count: number
    sections_changed: string[]
    diff: Record<string, string[]>
    markdown: string
    applied: boolean
  } | null>(null)

  const [fcOutline, setFcOutline] = useState('')
  const [fcPrereqs, setFcPrereqs] = useState('')
  const [fcResult, setFcResult] = useState<{
    summary: string
    rewritten: boolean
    kb_contradictions: Array<{ title: string; message: string }>
    missing_outline_sections: string[]
    missing_prerequisites: string[]
    rule_findings: Array<{ rule_id: string; severity: string; message: string }>
  } | null>(null)

  const [projects, setProjects] = useState<ProjectOption[]>([])
  const [compareB, setCompareB] = useState('')
  const [compareResult, setCompareResult] = useState<{
    shared: string[]
    only_a: string[]
    only_b: string[]
    comparison_table_md: string
  } | null>(null)
  const [batchResult, setBatchResult] = useState<{ mode: string; total_docs: number; total_est_pages?: number } | null>(null)

  const [presets, setPresets] = useState<StylePresetItem[]>([])
  const [presetName, setPresetName] = useState('')
  const [presetTheme, setPresetTheme] = useState('codex')
  const [presetMode, setPresetMode] = useState('standard')
  const [presetProfile, setPresetProfile] = useState('screen')

  const loadPack = useCallback(async () => {
    if (!projectId) return
    const r = await fetch(`/api/study/${projectId}/pack`, { credentials: 'same-origin' })
    if (r.ok) {
      const d = await r.json()
      setPack(d.exists ? d : null)
    }
  }, [projectId])

  const loadDue = useCallback(async () => {
    const r = await fetch(`/api/study/flashcards/due?project_id=${encodeURIComponent(projectId)}`, {
      credentials: 'same-origin',
    })
    if (r.ok) {
      const d = await r.json()
      setDueCards(d.due || [])
    }
  }, [projectId])

  const loadProjects = useCallback(async () => {
    const r = await fetch('/api/projects', { credentials: 'same-origin' })
    if (r.ok) {
      const d = await r.json()
      const list = Array.isArray(d) ? d : d.projects || []
      setProjects(list.map((p: { id: string; title: string }) => ({ id: p.id, title: p.title })))
    }
  }, [])

  const loadPresets = useCallback(async () => {
    const r = await fetch('/api/study/presets', { credentials: 'same-origin' })
    if (r.ok) setPresets(await r.json())
  }, [])

  useEffect(() => {
    setErr(null)
    setNote(null)
    void loadPack()
    void loadDue()
    void loadProjects()
    void loadPresets()
  }, [loadPack, loadDue, loadProjects, loadPresets])

  const generatePack = async () => {
    setBusy(true)
    setErr(null)
    try {
      const r = await fetch(`/api/study/${projectId}/pack`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ verify_code: true }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`)
      setPack(d)
      setNote(`Generated ${d.flashcards.length} flashcards, ${d.quiz.length} quiz items, ${d.interview_qa.length} interview Q&A.`)
      await loadDue()
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const submitQuiz = async () => {
    setBusy(true)
    setErr(null)
    try {
      const r = await fetch(`/api/study/${projectId}/quiz/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ answers: quizAnswers }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`)
      setQuizResult(d)
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const gradeCard = async (cardId: string, quality: number) => {
    setErr(null)
    const r = await fetch(`/api/study/flashcards/${cardId}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ quality }),
    })
    if (!r.ok) {
      setErr(`Review failed (HTTP ${r.status})`)
      return
    }
    const d = await r.json()
    setNote(`Scheduled in ${d.interval_days} day(s) (due ${d.due_date}).`)
    await loadDue()
  }

  const runMerge = async (apply: boolean) => {
    setBusy(true)
    setErr(null)
    try {
      const locked = lockedText.trim() ? [lockedText.trim()] : []
      const r = await fetch(`/api/study/${projectId}/merge`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ new_text: mergeText, locked_blocks: locked, apply }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`)
      setMergeResult(d)
      if (apply && d.applied) {
        onMarkdownChange(d.markdown)
        setNote(`Merged +${d.added_count} fact(s).`)
      }
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const runFactCheck = async () => {
    setBusy(true)
    setErr(null)
    try {
      const r = await fetch(`/api/study/${projectId}/fact-check`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          reference_outline: fcOutline.split(',').map((s) => s.trim()).filter(Boolean),
          prerequisites: fcPrereqs.split(',').map((s) => s.trim()).filter(Boolean),
        }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`)
      setFcResult(d)
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const runCompare = async () => {
    if (!compareB) return
    setBusy(true)
    setErr(null)
    try {
      const r = await fetch('/api/study/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ project_a_id: projectId, project_b_id: compareB }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`)
      setCompareResult(d)
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const runBatch = async (mergeMaster: boolean) => {
    setBusy(true)
    setErr(null)
    try {
      const ids = compareB ? [projectId, compareB] : [projectId]
      const r = await fetch('/api/study/batch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ project_ids: ids, merge_master: mergeMaster }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`)
      setBatchResult(d)
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const savePreset = async () => {
    if (!presetName.trim()) return
    setErr(null)
    const r = await fetch('/api/study/presets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({
        name: presetName.trim(),
        theme_id: presetTheme,
        summary_mode: presetMode,
        print_profile: presetProfile,
      }),
    })
    if (!r.ok) {
      setErr(`Failed to save preset (HTTP ${r.status})`)
      return
    }
    setPresetName('')
    await loadPresets()
  }

  const delPreset = async (id: string) => {
    const r = await fetch(`/api/study/presets/${id}`, { method: 'DELETE', credentials: 'same-origin' })
    if (r.ok) await loadPresets()
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-1.5 pb-2 border-b" style={{ borderColor: 'var(--nf-line)' }}>
        {([
          ['pack', 'Study Pack', Sparkles],
          ['practice', 'Practice', CheckCircle2],
          ['review', `SM-2 (${dueCards.length})`, BookOpen],
          ['merge', 'Merge', GitMerge],
          ['factcheck', 'Fact-Check', ShieldCheck],
          ['compare', 'Compare & Batch', Layers],
          ['presets', 'Presets', Palette],
        ] as const).map(([id, label, Icon]) => (
          <button
            key={id}
            onClick={() => setSub(id)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium nf-transition"
            style={{
              background: sub === id ? 'var(--nf-accent)' : 'var(--nf-surface)',
              color: sub === id ? '#FFFFFF' : 'var(--nf-ink)',
              border: `1px solid ${sub === id ? 'var(--nf-accent)' : 'var(--nf-line)'}`,
            }}
          >
            <Icon className="w-3.5 h-3.5" />
            {label}
          </button>
        ))}
      </div>

      {err && <div className="p-2.5 rounded-lg text-xs bg-red-500/10 text-red-700 border border-red-500/30">{err}</div>}
      {note && <div className="p-2.5 rounded-lg text-xs bg-emerald-500/10 text-emerald-700 border border-emerald-500/30">{note}</div>}

      {sub === 'pack' && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs" style={{ color: 'var(--nf-muted)' }}>
              Generates flashcards, fact-cited quiz items, a 1-page cheat sheet, and interview Q&amp;A strictly from this note.
            </p>
            <button
              onClick={() => void generatePack()}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium shrink-0"
              style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}
            >
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              {pack ? 'Regenerate Pack' : 'Generate Pack'}
            </button>
          </div>
          {pack && (
            <div className="grid gap-3 md:grid-cols-2">
              <div className="p-3 rounded-xl border text-xs space-y-1.5" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                <div className="font-semibold">Flashcards ({pack.flashcards.length})</div>
                {pack.flashcards.slice(0, 5).map((c) => (
                  <div key={c.id} className="p-2 rounded-lg" style={{ background: 'var(--nf-bg)' }}>
                    <span className="font-mono text-[10px] mr-1.5 opacity-70">[{c.card_type} · {c.fact_id}]</span>
                    {c.front}
                  </div>
                ))}
              </div>
              <div className="p-3 rounded-xl border text-xs space-y-1.5" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                <div className="font-semibold">Interview Q&amp;A ({pack.interview_qa.length})</div>
                {pack.interview_qa.slice(0, 4).map((qa, i) => (
                  <div key={i} className="p-2 rounded-lg" style={{ background: 'var(--nf-bg)' }}>
                    <div className="font-medium">{qa.question}</div>
                    <div style={{ color: 'var(--nf-muted)' }}>{qa.answer} [{qa.fact_id}]</div>
                  </div>
                ))}
              </div>
              <div className="md:col-span-2 p-3 rounded-xl border text-xs space-y-1.5" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                <div className="font-semibold">One-Page Cheat Sheet</div>
                <pre className="whitespace-pre-wrap font-mono text-[11px]">{pack.cheat_sheet_md}</pre>
              </div>
            </div>
          )}
        </div>
      )}

      {sub === 'practice' && (
        <div className="space-y-3 text-xs">
          {!pack?.quiz?.length ? (
            <p style={{ color: 'var(--nf-muted)' }}>Generate a Study Pack first to unlock practice quizzes.</p>
          ) : (
            <>
              {pack.quiz.map((q, idx) => (
                <div key={q.id} className="p-3 rounded-xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                  <div className="font-medium">
                    {idx + 1}. {q.prompt} <span className="font-mono text-[10px] opacity-60">[{q.type} · {q.fact_id}]</span>
                  </div>
                  {q.options?.length ? (
                    <div className="space-y-1">
                      {q.options.map((opt) => (
                        <label key={opt} className="flex items-start gap-2 cursor-pointer">
                          <input
                            type="radio"
                            name={q.id}
                            checked={quizAnswers[q.id] === opt}
                            onChange={() => setQuizAnswers((p) => ({ ...p, [q.id]: opt }))}
                          />
                          <span>{opt}</span>
                        </label>
                      ))}
                    </div>
                  ) : (
                    <input
                      type="text"
                      value={quizAnswers[q.id] || ''}
                      onChange={(e) => setQuizAnswers((p) => ({ ...p, [q.id]: e.target.value }))}
                      placeholder="Your answer..."
                      className="w-full px-2.5 py-1.5 rounded-lg border"
                      style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}
                    />
                  )}
                </div>
              ))}
              <button
                onClick={() => void submitQuiz()}
                disabled={busy}
                className="px-3 py-1.5 rounded-lg font-medium"
                style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}
              >
                Grade Quiz
              </button>
              {quizResult && (
                <div className="p-3 rounded-xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                  <div className="font-semibold">
                    Score: {quizResult.score}/{quizResult.total} ({Math.round(quizResult.accuracy * 100)}%)
                  </div>
                  {quizResult.weak_topics.length > 0 && (
                    <div style={{ color: 'var(--nf-muted)' }}>Weak topics (&lt; 70%): {quizResult.weak_topics.join(', ')}</div>
                  )}
                  <pre className="whitespace-pre-wrap font-mono text-[11px]">{quizResult.revision_sheet_md}</pre>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {sub === 'review' && (
        <div className="space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span>{dueCards.length} card(s) due today (SM-2 spaced repetition).</span>
            <a
              href={`/api/study/flashcards/export/anki.csv?project_id=${encodeURIComponent(projectId)}`}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border font-medium"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}
            >
              <Download className="w-3.5 h-3.5" />
              Export Anki CSV
            </a>
          </div>
          {dueCards.slice(0, 12).map((c) => (
            <div key={c.id} className="p-3 rounded-xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <div className="flex items-center justify-between">
                <span className="font-medium">{c.topic}</span>
                <span className="font-mono text-[10px]" style={{ color: 'var(--nf-muted)' }}>
                  {c.card_type} · {c.fact_id}
                </span>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs">{c.front}</pre>
              {revealed[c.id] ? (
                <div className="space-y-2 pt-2 border-t" style={{ borderColor: 'var(--nf-line)' }}>
                  <pre className="whitespace-pre-wrap font-mono text-[11px]">{c.back}</pre>
                  <div className="flex flex-wrap gap-1.5">
                    {([
                      [1, 'Again'],
                      [3, 'Hard'],
                      [4, 'Good'],
                      [5, 'Easy'],
                    ] as const).map(([q, lbl]) => (
                      <button
                        key={q}
                        onClick={() => void gradeCard(c.id, q)}
                        className="px-2.5 py-1 rounded-md border font-medium"
                        style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
                      >
                        {lbl} ({q})
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <button
                  onClick={() => setRevealed((p) => ({ ...p, [c.id]: true }))}
                  className="text-xs underline"
                  style={{ color: 'var(--nf-accent)' }}
                >
                  Show answer
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {sub === 'merge' && (
        <div className="space-y-3 text-xs">
          <textarea
            value={mergeText}
            onChange={(e) => setMergeText(e.target.value)}
            rows={5}
            placeholder="Paste new lecture notes or facts to merge into matching sections..."
            className="w-full p-2.5 rounded-lg border font-mono text-[11px]"
            style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
          />
          <input
            type="text"
            value={lockedText}
            onChange={(e) => setLockedText(e.target.value)}
            placeholder="Optional exact block text to lock verbatim"
            className="w-full px-2.5 py-1.5 rounded-lg border"
            style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
          />
          <div className="flex gap-2">
            <button onClick={() => void runMerge(false)} disabled={busy || !mergeText.trim()} className="px-3 py-1.5 rounded-lg border font-medium" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
              Preview Diff
            </button>
            <button onClick={() => void runMerge(true)} disabled={busy || !mergeText.trim()} className="px-3 py-1.5 rounded-lg font-medium" style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}>
              Merge &amp; Save
            </button>
          </div>
          {mergeResult && (
            <div className="p-3 rounded-xl border space-y-1.5" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <div className="font-semibold">+{mergeResult.added_count} fact(s) across {mergeResult.sections_changed.join(', ') || 'none'}</div>
              <pre className="whitespace-pre-wrap font-mono text-[11px]">{JSON.stringify(mergeResult.diff, null, 2)}</pre>
            </div>
          )}
        </div>
      )}

      {sub === 'factcheck' && (
        <div className="space-y-3 text-xs">
          <input
            type="text"
            value={fcOutline}
            onChange={(e) => setFcOutline(e.target.value)}
            placeholder="Expected outline headings (comma-separated, optional)"
            className="w-full px-2.5 py-1.5 rounded-lg border"
            style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
          />
          <input
            type="text"
            value={fcPrereqs}
            onChange={(e) => setFcPrereqs(e.target.value)}
            placeholder="Expected prerequisite terms (comma-separated, optional)"
            className="w-full px-2.5 py-1.5 rounded-lg border"
            style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
          />
          <button onClick={() => void runFactCheck()} disabled={busy} className="px-3 py-1.5 rounded-lg font-medium" style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}>
            Audit Notes (Read-Only)
          </button>
          {fcResult && (
            <div className="p-3 rounded-xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <div className="font-semibold">{fcResult.summary}</div>
              {fcResult.kb_contradictions.map((c, i) => (
                <div key={i} className="text-red-700">KB conflict ({c.title}): {c.message}</div>
              ))}
              {fcResult.missing_outline_sections.length > 0 && (
                <div>Missing sections: {fcResult.missing_outline_sections.join(', ')}</div>
              )}
              {fcResult.missing_prerequisites.length > 0 && (
                <div>Missing prerequisites: {fcResult.missing_prerequisites.join(', ')}</div>
              )}
            </div>
          )}
        </div>
      )}

      {sub === 'compare' && (
        <div className="space-y-3 text-xs">
          <div className="flex flex-wrap gap-2 items-center">
            <select
              value={compareB}
              onChange={(e) => setCompareB(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border"
              style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
            >
              <option value="">Select second project...</option>
              {projects.filter((p) => p.id !== projectId).map((p) => (
                <option key={p.id} value={p.id}>{p.title}</option>
              ))}
            </select>
            <button onClick={() => void runCompare()} disabled={busy || !compareB} className="px-3 py-1.5 rounded-lg font-medium" style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}>
              Compare
            </button>
            <button onClick={() => void runBatch(true)} disabled={busy} className="px-3 py-1.5 rounded-lg border font-medium" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
              Build Batch TOC
            </button>
          </div>
          {compareResult && (
            <div className="p-3 rounded-xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <pre className="whitespace-pre-wrap font-mono text-[11px]">{compareResult.comparison_table_md}</pre>
            </div>
          )}
          {batchResult && (
            <div className="p-3 rounded-xl border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              Batch mode: <b>{batchResult.mode}</b> · {batchResult.total_docs} doc(s)
              {batchResult.total_est_pages ? ` · ~${batchResult.total_est_pages} est. pages` : ''}
            </div>
          )}
        </div>
      )}

      {sub === 'presets' && (
        <div className="space-y-3 text-xs">
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={presetName}
              onChange={(e) => setPresetName(e.target.value)}
              placeholder="Preset name (e.g. Exam Crisp)"
              className="px-2.5 py-1.5 rounded-lg border"
              style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
            />
            <select value={presetTheme} onChange={(e) => setPresetTheme(e.target.value)} className="px-2 py-1.5 rounded-lg border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <option value="codex">codex</option>
              <option value="parchment">parchment</option>
              <option value="blueprint">blueprint</option>
              <option value="neural">neural</option>
              <option value="academic_ink">academic_ink</option>
            </select>
            <select value={presetMode} onChange={(e) => setPresetMode(e.target.value)} className="px-2 py-1.5 rounded-lg border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <option value="cheat_sheet">cheat_sheet</option>
              <option value="standard">standard</option>
              <option value="deep_dive">deep_dive</option>
            </select>
            <select value={presetProfile} onChange={(e) => setPresetProfile(e.target.value)} className="px-2 py-1.5 rounded-lg border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <option value="screen">screen</option>
              <option value="grayscale_safe">grayscale_safe</option>
              <option value="print_saver">print_saver</option>
            </select>
            <button onClick={() => void savePreset()} disabled={!presetName.trim()} className="px-3 py-1.5 rounded-lg font-medium" style={{ background: 'var(--nf-accent)', color: '#FFFFFF' }}>
              Save Preset
            </button>
          </div>
          <div className="space-y-1.5">
            {presets.map((p) => (
              <div key={p.id} className="flex items-center justify-between p-2.5 rounded-lg border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                <div>
                  <span className="font-semibold">{p.name}</span>
                  <span className="ml-2 font-mono text-[10px]" style={{ color: 'var(--nf-muted)' }}>
                    {p.config.theme_id} · {p.config.summary_mode} · {p.config.print_profile}
                  </span>
                </div>
                <button onClick={() => void delPreset(p.id)} aria-label={`Delete ${p.name}`} className="p-1 text-red-600">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
