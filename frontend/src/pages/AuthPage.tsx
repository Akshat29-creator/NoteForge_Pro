import { useEffect, useState } from 'react'
import { AlertCircle, ArrowLeft, Eye, EyeOff, KeyRound, Loader2, Shield, Sparkles } from 'lucide-react'
import { BrandMark } from '../components/BrandMark'
import { type AuthStatus, type AuthUser, navigate, setCsrfToken } from '../utils/authClient'

interface StrengthInfo {
  ok: boolean
  score: number
  label: string
  errors: string[]
  suggestions: string[]
}

const DEMO_LINES = [
  '# Binary Search — Intuition',
  '> TL;DR: Halve the sorted search space in O(log n).',
  '## Pattern Recognition',
  '• Monotonic predicate on range [lo, hi]',
  '• Avoid overflow: mid = lo + (hi - lo) // 2',
  '| Best | Average | Worst | Space |',
  '| O(1) | O(log n) | O(log n) | O(1) |',
]

export function AuthPage({
  mode,
  status,
  onAuthSuccess,
}: {
  mode: 'login' | 'signup'
  status: AuthStatus | null
  onAuthSuccess: (payload: { user: AuthUser; recoveryCodes?: string[]; isFirstAdmin?: boolean }) => void
}) {
  const isSignup = mode === 'signup'
  const regMode = (status as any)?.registration_mode || 'open'
  const maintMode = Boolean((status as any)?.maintenance_mode)

  const [identifier, setIdentifier] = useState('')
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [password, setPassword] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [rememberMe, setRememberMe] = useState(true)
  const [recoverOpen, setRecoverOpen] = useState(false)
  const [recoveryCode, setRecoveryCode] = useState('')
  const [newPassword, setNewPassword] = useState('')

  const [strength, setStrength] = useState<StrengthInfo | null>(null)
  const [error, setError] = useState('')
  const [shakeKey, setShakeKey] = useState(0)
  const [loading, setLoading] = useState(false)
  const [demoLineIdx, setDemoLineIdx] = useState(2)

  // Looping mini note-writing demo on left panel (respects prefers-reduced-motion)
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setDemoLineIdx(DEMO_LINES.length)
      return
    }
    const id = window.setInterval(() => {
      setDemoLineIdx((i) => (i >= DEMO_LINES.length ? 1 : i + 1))
    }, 1150)
    return () => window.clearInterval(id)
  }, [])

  // Live password strength check on signup / recover
  useEffect(() => {
    const pw = recoverOpen ? newPassword : password
    if (!isSignup && !recoverOpen) return
    if (!pw) {
      setStrength(null)
      return
    }
    const t = window.setTimeout(() => {
      fetch('/api/auth/password-strength', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password: pw, username: isSignup ? username : identifier, email: isSignup ? email : null }),
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => setStrength(d))
        .catch(() => {})
    }, 120)
    return () => window.clearTimeout(t)
  }, [password, newPassword, username, email, identifier, isSignup, recoverOpen])

  const triggerError = (msg: string) => {
    setError(msg)
    setShakeKey((k) => k + 1)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      if (recoverOpen) {
        const res = await fetch('/api/auth/recover', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ identifier: identifier.trim(), recovery_code: recoveryCode.trim(), new_password: newPassword }),
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) return triggerError(data.detail || 'Could not reset password.')
        setCsrfToken(data.csrf_token)
        onAuthSuccess({ user: data.user })
        return
      }
      if (isSignup) {
        const res = await fetch('/api/auth/signup', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            username: username.trim(),
            email: email.trim() || null,
            display_name: displayName.trim() || null,
            invite_code: inviteCode.trim() || null,
            password,
            remember_me: rememberMe,
          }),
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) return triggerError(data.detail || 'Could not create account.')
        setCsrfToken(data.csrf_token)
        onAuthSuccess({
          user: data.user,
          recoveryCodes: data.recovery_codes,
          isFirstAdmin: data.is_first_admin,
        })
        return
      }
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          identifier: identifier.trim(),
          password,
          remember_me: rememberMe,
        }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) return triggerError(data.detail || 'Invalid username or password.')
      setCsrfToken(data.csrf_token)
      onAuthSuccess({ user: data.user })
    } catch {
      triggerError('Cannot reach the local server. Make sure NoteForge Pro is running.')
    } finally {
      setLoading(false)
    }
  }

  const handleGuest = async () => {
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/api/auth/guest', { method: 'POST' })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) return triggerError(data.detail || 'Guest mode is unavailable.')
      setCsrfToken(data.csrf_token)
      onAuthSuccess({ user: data.user })
    } finally {
      setLoading(false)
    }
  }

  const meterColors = ['#DC2626', '#EA580C', '#D97706', '#16A34A', '#15803D']

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.08fr_1fr]" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
      {/* Left animated brand panel */}
      <div className="hidden lg:flex relative flex-col justify-between p-10 overflow-hidden nf-auth-mesh">
        <div className="relative z-10 flex items-center justify-between">
          <button onClick={() => navigate('/')} className="hover:opacity-85 nf-transition">
            <BrandMark size={30} />
          </button>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11.5px] font-medium border" style={{ background: 'rgba(255,255,255,0.55)', borderColor: 'rgba(0,0,0,0.08)', color: '#1F1E1D', backdropFilter: 'blur(8px)' }}>
            <Shield className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} /> 100% Local &amp; Offline
          </span>
        </div>

        {/* Looping mini note-writing demo */}
        <div className="relative z-10 max-w-md space-y-5">
          <h2 className="text-3xl font-semibold leading-tight" style={{ fontFamily: "'Fraunces', Georgia, serif", color: '#1F1E1D' }}>
            Magazine-quality study PDFs, private to your account.
          </h2>
          <div
            className="rounded-2xl p-5 border space-y-2 shadow-xl"
            style={{ background: 'rgba(255,255,255,0.88)', borderColor: 'rgba(31,30,29,0.09)', backdropFilter: 'blur(12px)', color: '#1F1E1D' }}
          >
            <div className="flex items-center justify-between text-[11px] pb-2 border-b" style={{ borderColor: 'rgba(31,30,29,0.08)', color: '#6B675F' }}>
              <span className="inline-flex items-center gap-1 font-medium"><Sparkles className="w-3 h-3" style={{ color: 'var(--nf-accent)' }} /> Live Studio Preview</span>
              <span className="font-mono">qwen3.5:9b · local</span>
            </div>
            <div className="space-y-1.5 min-h-[156px] font-mono text-[12px]">
              {DEMO_LINES.slice(0, demoLineIdx).map((ln, idx) => (
                <div
                  key={ln}
                  className={idx === 0 ? 'font-semibold text-[13.5px] font-sans' : idx === 1 ? 'italic px-2.5 py-1 rounded-md border-l-2' : ''}
                  style={idx === 1 ? { borderColor: 'var(--nf-accent)', background: 'rgba(194,83,45,0.08)' } : undefined}
                >
                  {ln}
                </div>
              ))}
              <span className="inline-block w-2 h-3.5 align-middle nf-blink" style={{ background: 'var(--nf-accent)' }} />
            </div>
          </div>
        </div>

        <div className="relative z-10 text-[12px]" style={{ color: '#4A463F' }}>
          Built by <strong>Akshat Awasthi</strong> · Zero cloud APIs · Per-user isolated workspaces
        </div>
      </div>

      {/* Right form panel */}
      <div className="flex flex-col justify-between p-6 sm:p-10">
        <div className="flex items-center justify-between">
          <button
            onClick={() => navigate('/')}
            className="inline-flex items-center gap-1.5 text-[12.5px] font-medium hover:opacity-80"
            style={{ color: 'var(--nf-muted)' }}
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back
          </button>
          <div className="lg:hidden"><BrandMark size={24} /></div>
        </div>

        <div className="w-full max-w-[400px] mx-auto my-auto py-8">
          <h1 className="text-[28px] font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {recoverOpen
              ? 'Reset with recovery code'
              : isSignup
              ? 'Create your account'
              : 'Welcome back'}
          </h1>
          <p className="text-[13.5px] mt-1.5 mb-6" style={{ color: 'var(--nf-muted)' }}>
            {recoverOpen
              ? 'Consume one of your 10 one-time recovery codes to set a new password.'
              : isSignup
              ? regMode === 'closed'
                ? 'Public sign-up is currently closed.'
                : regMode === 'invite_only'
                ? 'Enter your invite code to create an isolated workspace.'
                : 'Every account gets its own isolated workspace, settings, and storage.'
              : 'Sign in to access your private NoteForge Pro studio.'}
          </p>

          {maintMode && (
            <div className="mb-4 px-3.5 py-2.5 rounded-xl border text-[12.5px]" style={{ background: '#FFFBEB', borderColor: '#FCD34D', color: '#92400E' }}>
              Maintenance mode is active — new AI jobs are temporarily paused while running jobs finish.
            </div>
          )}

          {error && (
            <div
              key={shakeKey}
              role="alert"
              className="mb-4 px-3.5 py-2.5 rounded-xl border text-[12.5px] flex items-start gap-2 nf-shake"
              style={{ background: '#FEF2F2', borderColor: '#FECACA', color: '#991B1B' }}
            >
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {recoverOpen ? (
              <>
                <Field label="Username or email">
                  <input required value={identifier} onChange={(e) => setIdentifier(e.target.value)} autoComplete="username" className="nf-input" placeholder="you or you@local" />
                </Field>
                <Field label="One-time recovery code">
                  <input required value={recoveryCode} onChange={(e) => setRecoveryCode(e.target.value)} className="nf-input font-mono uppercase tracking-wider" placeholder="ABCD-EFGH" />
                </Field>
                <PasswordField label="New password (min 10 chars)" value={newPassword} onChange={setNewPassword} show={showPw} onToggle={() => setShowPw((s) => !s)} />
              </>
            ) : isSignup ? (
              <>
                <Field label="Username">
                  <input required value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" className="nf-input" placeholder="akshat_dev" />
                </Field>
                <Field label="Email identifier (optional · never sent anywhere)">
                  <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" className="nf-input" placeholder="optional@local" />
                </Field>
                <Field label="Display name (optional)">
                  <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} autoComplete="name" className="nf-input" placeholder="Your name for PDFs" />
                </Field>
                {regMode === 'invite_only' && (
                  <Field label="Invitation code (required)">
                    <input required value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} className="nf-input font-mono uppercase" placeholder="USR-XXXX-XXXX-XXXX" />
                  </Field>
                )}
                <PasswordField label="Password (min 10 characters)" value={password} onChange={setPassword} show={showPw} onToggle={() => setShowPw((s) => !s)} />
              </>
            ) : (
              <>
                <Field label="Username or email">
                  <input required value={identifier} onChange={(e) => setIdentifier(e.target.value)} autoComplete="username" className="nf-input" placeholder="Enter username or email" />
                </Field>
                <PasswordField label="Password" value={password} onChange={setPassword} show={showPw} onToggle={() => setShowPw((s) => !s)} />
              </>
            )}

            {/* Live strength meter on signup / recovery */}
            {(isSignup || recoverOpen) && strength && (
              <div className="space-y-1.5" aria-live="polite">
                <div className="flex gap-1 h-1.5">
                  {[0, 1, 2, 3].map((idx) => (
                    <div
                      key={idx}
                      className="flex-1 rounded-full nf-transition"
                      style={{ background: idx < Math.max(1, strength.score) ? meterColors[strength.score] : 'var(--nf-line)' }}
                    />
                  ))}
                </div>
                <div className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: meterColors[strength.score], fontWeight: 600 }}>{strength.label}</span>
                  {strength.suggestions[0] && <span style={{ color: 'var(--nf-muted)' }}>{strength.suggestions[0]}</span>}
                </div>
                {strength.errors.length > 0 && (
                  <p className="text-[11.5px]" style={{ color: '#DC2626' }}>{strength.errors[0]}</p>
                )}
              </div>
            )}

            {!recoverOpen && (
              <div className="flex items-center justify-between text-[12.5px]">
                <label className="inline-flex items-center gap-2 cursor-pointer" style={{ color: 'var(--nf-ink)' }}>
                  <input type="checkbox" checked={rememberMe} onChange={(e) => setRememberMe(e.target.checked)} style={{ accentColor: 'var(--nf-accent)' }} />
                  Remember me (30 days)
                </label>
                {!isSignup && (
                  <button type="button" onClick={() => { setRecoverOpen(true); setError('') }} className="inline-flex items-center gap-1 hover:underline" style={{ color: 'var(--nf-accent)' }}>
                    <KeyRound className="w-3 h-3" /> Recovery code
                  </button>
                )}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 px-4 rounded-xl text-[13.5px] font-semibold inline-flex items-center justify-center gap-2 nf-transition disabled:opacity-50"
              style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              {recoverOpen
                ? 'Reset password'
                : isSignup
                ? 'Create account'
                : 'Sign in'}
            </button>

            {recoverOpen && (
              <button type="button" onClick={() => { setRecoverOpen(false); setError('') }} className="w-full py-2 text-[12.5px] hover:underline" style={{ color: 'var(--nf-muted)' }}>
                Back to sign in
              </button>
            )}
          </form>

          {!isSignup && !recoverOpen && status?.guest_mode_enabled && (
            <button
              type="button"
              onClick={handleGuest}
              disabled={loading}
              className="mt-3 w-full py-2.5 px-4 rounded-xl text-[13px] font-medium border nf-transition hover:opacity-85"
              style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
            >
              Try temporary Guest Workspace (auto-wipes on sign out)
            </button>
          )}

          <div className="mt-6 text-center text-[13px]" style={{ color: 'var(--nf-muted)' }}>
            {isSignup ? (
              <>Already have an account? <button onClick={() => navigate('/login')} className="font-semibold hover:underline" style={{ color: 'var(--nf-accent)' }}>Sign in</button></>
            ) : (
              <>New here? <button onClick={() => navigate('/signup')} className="font-semibold hover:underline" style={{ color: 'var(--nf-accent)' }}>Create account</button></>
            )}
          </div>
        </div>

        <div className="text-center text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>
          Passphrases hashed with Argon2id · HttpOnly SameSite cookies · CSRF protected
        </div>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[12px] font-medium" style={{ color: 'var(--nf-ink)' }}>{label}</span>
      {children}
    </label>
  )
}

function PasswordField({
  label,
  value,
  onChange,
  show,
  onToggle,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  show: boolean
  onToggle: () => void
}) {
  return (
    <Field label={label}>
      <div className="relative">
        <input
          required
          type={show ? 'text' : 'password'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="nf-input pr-10"
          autoComplete="current-password"
          placeholder="••••••••••"
        />
        <button
          type="button"
          onClick={onToggle}
          aria-label={show ? 'Hide password' : 'Show password'}
          className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded"
          style={{ color: 'var(--nf-muted)' }}
        >
          {show ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>
    </Field>
  )
}
