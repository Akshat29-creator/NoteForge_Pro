import { useEffect, useState } from 'react'
import {
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Download,
  FileText,
  KeyRound,
  Layout,
  Palette,
  Printer,
  ShieldAlert,
  Sparkles,
  Terminal,
  X,
} from 'lucide-react'
import { BrandMark } from './BrandMark'
import type { AuthUser } from '../utils/authClient'

interface EnvCheck {
  ollama_running: boolean
  target_model: string
  model_present: boolean
  models_found: string[]
  gpu?: { name?: string; vram_used_mb?: number; vram_total_mb?: number } | null
  ram?: { used_gb?: number; total_gb?: number } | null
  fixes: string[]
}

const PDF_THEME_PREVIEWS = [
  { id: 'parchment', name: 'Parchment', bg: '#FBF8F1', accent: '#C2532D', ink: '#2B2622' },
  { id: 'blueprint', name: 'Blueprint', bg: '#F4F8FC', accent: '#1565C0', ink: '#0F2A43' },
  { id: 'neural', name: 'Neural', bg: '#FAF9FF', accent: '#6D28D9', ink: '#1E1B3A' },
  { id: 'terminal', name: 'Terminal', bg: '#FFFFFF', accent: '#16A34A', ink: '#111827' },
  { id: 'academic_ink', name: 'Academic Ink', bg: '#FFFFFF', accent: '#4F46E5', ink: '#14213D' },
  { id: 'minimal_notion', name: 'Minimal Notion', bg: '#FFFFFF', accent: '#2F80ED', ink: '#37352F' },
]

export function OnboardingWizard({
  user,
  recoveryCodes,
  onComplete,
  onClose,
}: {
  user: AuthUser
  recoveryCodes?: string[] | null
  onComplete: (prefs: { uiTheme: string; defaultTheme: string }) => void
  onClose: () => void
}) {
  const hasCodes = Boolean(recoveryCodes && recoveryCodes.length > 0)
  const [step, setStep] = useState(hasCodes ? 0 : 1)
  const [savedConfirmed, setSavedConfirmed] = useState(!hasCodes)
  const [copied, setCopied] = useState(false)
  const [env, setEnv] = useState<EnvCheck | null>(null)
  const [envLoading, setEnvLoading] = useState(false)
  const [uiTheme, setUiTheme] = useState(() => localStorage.getItem('nf_ui_theme') || 'light')
  const [defaultTheme, setDefaultTheme] = useState(user.default_theme || 'auto')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (step === 1 && !env) {
      setEnvLoading(true)
      fetch('/api/auth/env-check')
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => setEnv(d))
        .catch(() => setEnv(null))
        .finally(() => setEnvLoading(false))
    }
  }, [step, env])

  const copyCodes = () => {
    if (!recoveryCodes?.length) return
    navigator.clipboard?.writeText(recoveryCodes.join('\n'))
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1800)
  }

  const downloadCodes = () => {
    if (!recoveryCodes?.length) return
    const content = [
      'NoteForge Pro — One-Time Recovery Codes',
      `Account: ${user.username}`,
      `Created: ${new Date().toISOString()}`,
      '',
      'Store these offline in a safe place. Each code works ONCE.',
      '',
      ...recoveryCodes.map((c, i) => `${i + 1}. ${c}`),
    ].join('\n')
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `noteforge_recovery_codes_${user.username}.txt`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const printCodes = () => {
    if (!recoveryCodes?.length) return
    const w = window.open('', '_blank', 'width=560,height=640')
    if (!w) return
    const list = recoveryCodes.map((c, i) => `<li style="margin:6px 0;font-family:monospace;font-size:15px">${i + 1}. <b>${c}</b></li>`).join('')
    w.document.write(`<title>NoteForge Recovery Codes</title><body style="font-family:Georgia,serif;padding:32px"><h2>NoteForge Pro — Recovery Codes</h2><p>Account: <b>${user.username}</b></p><p style="color:#555">Each code can be used once to reset your password.</p><ul style="list-style:none;padding:0">${list}</ul></body>`)
    w.document.close()
    w.print()
  }

  const finish = async () => {
    setSaving(true)
    try {
      await fetch('/api/auth/me', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ onboarding_done: true, default_theme: defaultTheme }),
      })
      localStorage.setItem('nf_ui_theme', uiTheme)
      onComplete({ uiTheme, defaultTheme })
    } finally {
      setSaving(false)
    }
  }

  const steps = ['Recovery codes', 'Environment', 'Pick a look', 'Quick tour']

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(18, 17, 15, 0.58)', backdropFilter: 'blur(6px)' }}
      role="dialog"
      aria-modal="true"
      aria-label="NoteForge Pro Onboarding"
    >
      <div
        className="w-full max-w-[680px] rounded-2xl overflow-hidden flex flex-col max-h-[90vh]"
        style={{
          background: 'var(--nf-surface)',
          border: '1px solid var(--nf-line)',
          boxShadow: '0 24px 64px rgba(0,0,0,0.28)',
        }}
      >
        {/* Header */}
        <div className="px-6 py-4 flex items-center justify-between border-b" style={{ borderColor: 'var(--nf-line)' }}>
          <BrandMark size={24} />
          <div className="flex items-center gap-1.5">
            {steps.map((lbl, i) => (
              <button
                key={lbl}
                onClick={() => {
                  if (i === 0 && !hasCodes) return
                  setStep(i)
                }}
                className="px-2.5 py-1 rounded-full text-[11px] font-medium nf-transition"
                style={{
                  background: i === step ? 'var(--nf-accent-soft)' : 'transparent',
                  color: i === step ? 'var(--nf-accent)' : 'var(--nf-muted)',
                  opacity: i === 0 && !hasCodes ? 0.35 : 1,
                }}
              >
                {i + 1}. {lbl}
              </button>
            ))}
          </div>
          <button
            onClick={onClose}
            aria-label="Skip onboarding"
            className="p-1.5 rounded-lg hover:opacity-80"
            style={{ color: 'var(--nf-muted)' }}
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto flex-1 space-y-4">
          {step === 0 && (
            <div className="space-y-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold uppercase tracking-wide mb-1" style={{ color: 'var(--nf-accent)' }}>
                  <KeyRound className="w-3.5 h-3.5" /> Welcome, {user.display_name}
                </div>
                <h2 className="text-2xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif", color: 'var(--nf-ink)' }}>
                  Save your 10 one-time recovery codes
                </h2>
                <p className="text-[13px] mt-1" style={{ color: 'var(--nf-muted)' }}>
                  NoteForge Pro is 100% offline with no email server. These codes are shown <b>only once</b> — use any code to reset your password if you forget it.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2 p-4 rounded-xl border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                {(recoveryCodes ?? []).map((code, i) => (
                  <div
                    key={code}
                    className="flex items-center justify-between px-3 py-1.5 rounded-lg text-[13px] font-mono"
                    style={{ background: 'var(--nf-surface)', border: '1px solid var(--nf-line)', color: 'var(--nf-ink)' }}
                  >
                    <span className="text-[11px]" style={{ color: 'var(--nf-muted)' }}>{String(i + 1).padStart(2, '0')}</span>
                    <span className="font-semibold tracking-wider">{code}</span>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                <button onClick={copyCodes} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12.5px] font-medium border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}>
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied ? 'Copied' : 'Copy all'}
                </button>
                <button onClick={downloadCodes} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12.5px] font-medium border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}>
                  <Download className="w-3.5 h-3.5" /> Download .txt
                </button>
                <button onClick={printCodes} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12.5px] font-medium border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}>
                  <Printer className="w-3.5 h-3.5" /> Print
                </button>
              </div>
              <label className="flex items-center gap-2 text-[12.5px] cursor-pointer" style={{ color: 'var(--nf-ink)' }}>
                <input
                  type="checkbox"
                  checked={savedConfirmed}
                  onChange={(e) => setSavedConfirmed(e.target.checked)}
                  style={{ accentColor: 'var(--nf-accent)' }}
                />
                I have saved these recovery codes in a safe place.
              </label>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold uppercase tracking-wide mb-1" style={{ color: 'var(--nf-accent)' }}>
                  <Cpu className="w-3.5 h-3.5" /> Environment Check
                </div>
                <h2 className="text-2xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif", color: 'var(--nf-ink)' }}>
                  Local AI Runtime Status
                </h2>
                <p className="text-[13px] mt-1" style={{ color: 'var(--nf-muted)' }}>
                  Checks Ollama, your configured local model, and GPU/VRAM on this machine.
                </p>
              </div>
              {envLoading ? (
                <div className="p-6 text-center text-[13px]" style={{ color: 'var(--nf-muted)' }}>Checking local hardware &amp; Ollama...</div>
              ) : (
                <div className="space-y-2.5">
                  <StatusRow ok={Boolean(env?.ollama_running)} label="Ollama service" detail={env?.ollama_running ? 'Running at 127.0.0.1:11434' : 'Not reachable'} />
                  <StatusRow ok={Boolean(env?.model_present)} label={`Model (${env?.target_model || 'qwen3.5:9b'})`} detail={env?.model_present ? 'Installed locally' : 'Missing — run pull command below'} />
                  <StatusRow
                    ok={Boolean(env?.gpu?.vram_total_mb)}
                    label="GPU / VRAM"
                    detail={
                      env?.gpu?.vram_total_mb
                        ? `${env.gpu.name || 'GPU'} · ${Math.round((env.gpu.vram_used_mb || 0))} / ${Math.round(env.gpu.vram_total_mb)} MiB`
                        : 'No CUDA GPU reported (CPU fallback slower)'
                    }
                  />
                  {env?.ram?.total_gb ? (
                    <StatusRow ok label="System RAM" detail={`${env.ram.used_gb?.toFixed(1) ?? 0} / ${env.ram.total_gb.toFixed(1)} GB`} />
                  ) : null}
                  {env?.fixes && env.fixes.length > 0 && (
                    <div className="p-3.5 rounded-xl border space-y-1.5" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                      <div className="flex items-center gap-1.5 text-[12px] font-semibold" style={{ color: 'var(--nf-ink)' }}>
                        <ShieldAlert className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} /> Exact fix commands
                      </div>
                      {env.fixes.map((cmd) => (
                        <div key={cmd} className="flex items-center gap-2 font-mono text-[12px] px-2.5 py-1.5 rounded-lg" style={{ background: 'var(--nf-surface)', color: 'var(--nf-ink)' }}>
                          <Terminal className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--nf-muted)' }} />
                          <span>{cmd}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold uppercase tracking-wide mb-1" style={{ color: 'var(--nf-accent)' }}>
                  <Palette className="w-3.5 h-3.5" /> Pick a Look
                </div>
                <h2 className="text-2xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif", color: 'var(--nf-ink)' }}>
                  Choose your studio &amp; PDF style
                </h2>
              </div>
              <div className="space-y-2">
                <div className="text-[12px] font-medium" style={{ color: 'var(--nf-muted)' }}>App Appearance</div>
                <div className="grid grid-cols-3 gap-2">
                  {(['light', 'dark', 'system'] as const).map((t) => (
                    <button
                      key={t}
                      onClick={() => {
                        setUiTheme(t)
                        localStorage.setItem('nf_ui_theme', t)
                        document.documentElement.dataset.theme =
                          t === 'system'
                            ? window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
                            : t
                      }}
                      className="px-3 py-2.5 rounded-xl border text-[13px] font-medium capitalize nf-transition"
                      style={{
                        borderColor: uiTheme === t ? 'var(--nf-accent)' : 'var(--nf-line)',
                        background: uiTheme === t ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                        color: uiTheme === t ? 'var(--nf-accent)' : 'var(--nf-ink)',
                      }}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-2">
                <div className="text-[12px] font-medium" style={{ color: 'var(--nf-muted)' }}>Default PDF Theme</div>
                <div className="grid grid-cols-3 gap-2.5">
                  <button
                    onClick={() => setDefaultTheme('auto')}
                    className="p-2.5 rounded-xl border text-left nf-transition"
                    style={{
                      borderColor: defaultTheme === 'auto' ? 'var(--nf-accent)' : 'var(--nf-line)',
                      background: defaultTheme === 'auto' ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                    }}
                  >
                    <div className="h-12 rounded-lg mb-2 flex items-center justify-center text-[11px] font-semibold" style={{ background: 'linear-gradient(135deg, #C2532D22, #1565C022, #6D28D922)', color: 'var(--nf-ink)' }}>
                      <Sparkles className="w-4 h-4 mr-1" /> Auto
                    </div>
                    <div className="text-[12px] font-medium" style={{ color: 'var(--nf-ink)' }}>Design Director</div>
                  </button>
                  {PDF_THEME_PREVIEWS.map((th) => (
                    <button
                      key={th.id}
                      onClick={() => setDefaultTheme(th.id)}
                      className="p-2.5 rounded-xl border text-left nf-transition"
                      style={{
                        borderColor: defaultTheme === th.id ? 'var(--nf-accent)' : 'var(--nf-line)',
                        background: defaultTheme === th.id ? 'var(--nf-accent-soft)' : 'var(--nf-bg)',
                      }}
                    >
                      <div className="h-12 rounded-lg mb-2 p-2 flex flex-col justify-between border" style={{ background: th.bg, borderColor: 'rgba(0,0,0,0.08)' }}>
                        <div className="h-1.5 w-10 rounded-full" style={{ background: th.accent }} />
                        <div className="space-y-1">
                          <div className="h-1 w-full rounded-full opacity-25" style={{ background: th.ink }} />
                          <div className="h-1 w-4/5 rounded-full opacity-20" style={{ background: th.ink }} />
                        </div>
                      </div>
                      <div className="text-[12px] font-medium" style={{ color: 'var(--nf-ink)' }}>{th.name}</div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold uppercase tracking-wide mb-1" style={{ color: 'var(--nf-accent)' }}>
                  <Layout className="w-3.5 h-3.5" /> Quick Tour
                </div>
                <h2 className="text-2xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif", color: 'var(--nf-ink)' }}>
                  How NoteForge Pro works
                </h2>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {[
                  { icon: <FileText className="w-4 h-4" />, title: 'Universal Composer', desc: 'Paste notes, Ctrl+V screenshots, or drop PDFs, slides, XLSX, and code directly inside the composer.' },
                  { icon: <Sparkles className="w-4 h-4" />, title: 'Length Advisor', desc: 'Inspects your real content metrics and proposes Cheat Sheet, Standard, or Deep Dive with zero padding.' },
                  { icon: <Palette className="w-4 h-4" />, title: 'Design Director', desc: 'Picks the best of 10 handcrafted PDF themes with live downscaled renders of your actual document.' },
                  { icon: <Layout className="w-4 h-4" />, title: 'Document Panel', desc: 'Switch Live | Pages | Markdown, click any block to edit in place, and export print-ready PDFs or Anki CSV.' },
                ].map((card) => (
                  <div key={card.title} className="p-4 rounded-xl border space-y-1.5" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                    <div className="inline-flex items-center gap-1.5 font-semibold text-[13px]" style={{ color: 'var(--nf-ink)' }}>
                      <span style={{ color: 'var(--nf-accent)' }}>{card.icon}</span>
                      {card.title}
                    </div>
                    <p className="text-[12px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{card.desc}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 flex items-center justify-between border-t" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}>
          <button onClick={onClose} className="text-[12.5px] font-medium hover:underline" style={{ color: 'var(--nf-muted)' }}>
            Skip for now
          </button>
          <div className="flex items-center gap-2">
            {step > (hasCodes ? 0 : 1) && (
              <button
                onClick={() => setStep((s) => s - 1)}
                className="px-3.5 py-1.5 rounded-lg text-[12.5px] font-medium border"
                style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
              >
                Back
              </button>
            )}
            {step < 3 ? (
              <button
                onClick={() => setStep((s) => s + 1)}
                disabled={step === 0 && !savedConfirmed}
                className="px-4 py-1.5 rounded-lg text-[12.5px] font-semibold disabled:opacity-40"
                style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
              >
                Continue
              </button>
            ) : (
              <button
                onClick={finish}
                disabled={saving}
                className="px-4 py-1.5 rounded-lg text-[12.5px] font-semibold disabled:opacity-50"
                style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
              >
                {saving ? 'Opening studio...' : 'Open NoteForge Pro'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function StatusRow({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  return (
    <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
      <div className="flex items-center gap-2 text-[13px] font-medium" style={{ color: 'var(--nf-ink)' }}>
        <CheckCircle2 className="w-4 h-4 shrink-0" style={{ color: ok ? '#16A34A' : '#D97706' }} />
        <span>{label}</span>
      </div>
      <span className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>{detail}</span>
    </div>
  )
}
