import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  Check,
  Download,
  HardDrive,
  KeyRound,
  LogOut,
  Monitor,
  Shield,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { BrandMark } from '../components/BrandMark'
import { type AuthUser, formatBytes, navigate } from '../utils/authClient'

interface SessionRow {
  id: string
  user_agent: string
  ip_addr: string
  remember_me: boolean
  created_at: string
  last_seen_at: string
  is_current: boolean
}

const AVATAR_COLORS = ['#C2532D', '#1565C0', '#16A34A', '#6D28D9', '#0D9488', '#D97706']

export function AccountPage({
  user,
  onUserUpdated,
  onLoggedOut,
  onOpenOnboarding,
}: {
  user: AuthUser
  onUserUpdated: (u: AuthUser) => void
  onLoggedOut: () => void
  onOpenOnboarding: (codes?: string[]) => void
}) {
  const [displayName, setDisplayName] = useState(user.display_name)
  const [avatar, setAvatar] = useState(user.avatar || '#C2532D')
  const [defaultModel, setDefaultModel] = useState(user.default_model || 'qwen3.5:9b')
  const [defaultTheme, setDefaultTheme] = useState(user.default_theme || 'auto')
  const [sessions, setSessions] = useState<SessionRow[]>([])
  const [remainingCodes, setRemainingCodes] = useState<number>(0)
  const [projectCount, setProjectCount] = useState<number>(0)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  const [curPw, setCurPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [regenPw, setRegenPw] = useState('')
  const [freshCodes, setFreshCodes] = useState<string[] | null>(null)

  const [delConfirm, setDelConfirm] = useState('')
  const [delPw, setDelPw] = useState('')

  const loadMeta = async () => {
    const [meRes, sesRes] = await Promise.all([fetch('/api/auth/me'), fetch('/api/auth/sessions')])
    if (meRes.ok) {
      const me = await meRes.json()
      onUserUpdated(me.user)
      setRemainingCodes(me.remaining_recovery_codes ?? 0)
      setProjectCount(me.project_count ?? 0)
    }
    if (sesRes.ok) setSessions(await sesRes.json())
  }

  useEffect(() => {
    void loadMeta()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const flash = (m: string) => {
    setErr('')
    setMsg(m)
    window.setTimeout(() => setMsg(''), 2500)
  }

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    const res = await fetch('/api/auth/me', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ display_name: displayName, avatar, default_model: defaultModel, default_theme: defaultTheme }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Could not update profile.')
    onUserUpdated(data.user)
    flash('Profile updated')
  }

  const onAvatarFile = (file: File | undefined) => {
    if (!file || file.size > 90_000) {
      setErr('Choose a PNG, JPEG, or WebP image under 90 KB.')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') setAvatar(reader.result)
    }
    reader.readAsDataURL(file)
  }

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault()
    const res = await fetch('/api/auth/change-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: curPw, new_password: newPw }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Could not change password.')
    setCurPw('')
    setNewPw('')
    flash('Password updated & other sessions revoked')
    void loadMeta()
  }

  const regenerateCodes = async (e: React.FormEvent) => {
    e.preventDefault()
    const res = await fetch('/api/auth/regenerate-recovery-codes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: regenPw }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Could not regenerate codes.')
    setRegenPw('')
    setFreshCodes(data.recovery_codes)
    setRemainingCodes(10)
    flash('Generated 10 new recovery codes')
  }

  const revokeSession = async (id: string) => {
    const res = await fetch(`/api/auth/sessions/${id}`, { method: 'DELETE' })
    if (res.ok) {
      setSessions((s) => s.filter((x) => x.id !== id))
      flash('Session revoked')
    }
  }

  const signOutAll = async () => {
    await fetch('/api/auth/logout-all', { method: 'POST' })
    onLoggedOut()
  }

  const deleteAccount = async (e: React.FormEvent) => {
    e.preventDefault()
    const res = await fetch('/api/auth/delete-account', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm_username: delConfirm, password: delPw }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Could not delete account.')
    onLoggedOut()
  }

  const quotaPct = Math.min(100, Math.round(((user.disk_bytes_used || 0) / Math.max(1, user.storage_quota_bytes)) * 100))

  return (
    <div className="min-h-screen" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
      <header className="px-6 py-4 flex items-center justify-between border-b" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
        <div className="flex items-center gap-4">
          <button onClick={() => navigate('/app')} className="inline-flex items-center gap-1.5 text-[13px] font-medium hover:opacity-80" style={{ color: 'var(--nf-muted)' }}>
            <ArrowLeft className="w-4 h-4" /> Studio
          </button>
          <BrandMark size={24} />
        </div>
        <div className="flex items-center gap-2" />
      </header>

      <main className="max-w-4xl mx-auto p-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-3xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>Account &amp; Privacy</h1>
            <p className="text-[13px]" style={{ color: 'var(--nf-muted)' }}>@{user.username} · {user.role.toUpperCase()} · {projectCount} project(s)</p>
          </div>
          <button onClick={() => onOpenOnboarding()} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border text-[12.5px] font-medium" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <Sparkles className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} /> Re-open onboarding tour
          </button>
        </div>

        {msg && <div className="px-4 py-2.5 rounded-xl text-[13px] font-medium flex items-center gap-2" style={{ background: '#DCFCE7', color: '#166534' }}><Check className="w-4 h-4" /> {msg}</div>}
        {err && <div className="px-4 py-2.5 rounded-xl text-[13px] font-medium" style={{ background: '#FEE2E2', color: '#991B1B' }}>{err}</div>}

        {/* Usage & Quota */}
        <section className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-[15px] inline-flex items-center gap-2"><HardDrive className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> Workspace Usage</h2>
            <span className="text-[12.5px]" style={{ color: 'var(--nf-muted)' }}>{formatBytes(user.disk_bytes_used)} / {formatBytes(user.storage_quota_bytes)} ({quotaPct}%)</span>
          </div>
          <div className="h-2 rounded-full overflow-hidden" style={{ background: 'var(--nf-line)' }}>
            <div className="h-full rounded-full" style={{ width: `${Math.max(2, quotaPct)}%`, background: 'var(--nf-accent)' }} />
          </div>
          <div className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>
            GPU inference used: <strong style={{ color: 'var(--nf-ink)' }}>{user.gpu_seconds.toFixed(1)} s</strong> · Unused recovery codes: <strong style={{ color: 'var(--nf-ink)' }}>{remainingCodes}</strong>
          </div>
        </section>

        {/* Profile */}
        <form onSubmit={saveProfile} className="p-5 rounded-2xl border space-y-4" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <h2 className="font-semibold text-[15px]">Profile &amp; Defaults</h2>
          <div className="flex flex-wrap items-center gap-4">
            {avatar.startsWith('data:image/') ? (
              <img src={avatar} alt="Avatar" className="w-12 h-12 rounded-full object-cover border" style={{ borderColor: 'var(--nf-line)' }} />
            ) : (
              <div className="w-12 h-12 rounded-full flex items-center justify-center text-white font-semibold text-lg" style={{ background: avatar || '#C2532D' }}>
                {(displayName || user.username).slice(0, 1).toUpperCase()}
              </div>
            )}
            <div className="flex items-center gap-1.5">
              {AVATAR_COLORS.map((c) => (
                <button key={c} type="button" onClick={() => setAvatar(c)} className="w-6 h-6 rounded-full border-2" style={{ background: c, borderColor: avatar === c ? 'var(--nf-ink)' : 'transparent' }} aria-label={`Avatar color ${c}`} />
              ))}
              <label className="ml-2 px-2.5 py-1 rounded-lg border text-[11.5px] cursor-pointer" style={{ borderColor: 'var(--nf-line)' }}>
                Upload PNG
                <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={(e) => onAvatarFile(e.target.files?.[0])} />
              </label>
            </div>
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            <label className="space-y-1">
              <span className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>Display name</span>
              <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} className="nf-input" />
            </label>
            <label className="space-y-1">
              <span className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>Default model</span>
              <input value={defaultModel} onChange={(e) => setDefaultModel(e.target.value)} className="nf-input font-mono text-[12.5px]" />
            </label>
            <label className="space-y-1">
              <span className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>Default PDF theme</span>
              <select value={defaultTheme} onChange={(e) => setDefaultTheme(e.target.value)} className="nf-input">
                <option value="auto">Auto (Design Director)</option>
                <option value="parchment">Parchment</option>
                <option value="blueprint">Blueprint</option>
                <option value="neural">Neural</option>
                <option value="terminal">Terminal</option>
                <option value="academic_ink">Academic Ink</option>
                <option value="minimal_notion">Minimal Notion</option>
                <option value="pastel_notebook">Pastel Notebook</option>
                <option value="bold_magazine">Bold Magazine</option>
                <option value="mono_press">Mono Press</option>
                <option value="midnight">Midnight</option>
              </select>
            </label>
          </div>
          <button type="submit" className="px-4 py-2 rounded-xl text-[13px] font-semibold" style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}>
            Save profile
          </button>
        </form>

        {/* Active sessions */}
        <section className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-[15px] inline-flex items-center gap-2"><Monitor className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> Active Sessions ({sessions.length})</h2>
            <button onClick={signOutAll} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-[12px] font-medium" style={{ borderColor: 'var(--nf-line)' }}>
              <LogOut className="w-3.5 h-3.5" /> Sign out everywhere
            </button>
          </div>
          <div className="space-y-2">
            {sessions.map((s) => (
              <div key={s.id} className="flex items-center justify-between px-3.5 py-2.5 rounded-xl border text-[12.5px]" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                <div className="min-w-0">
                  <div className="font-medium truncate">
                    {s.user_agent} {s.is_current && <span className="ml-1.5 px-2 py-0.5 rounded-full text-[10.5px] font-semibold" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>Current</span>}
                  </div>
                  <div className="text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>
                    {s.ip_addr} · Last seen {new Date(s.last_seen_at).toLocaleString()} {s.remember_me ? '· Remembered' : ''}
                  </div>
                </div>
                {!s.is_current && (
                  <button onClick={() => revokeSession(s.id)} className="px-2.5 py-1 rounded-lg border text-[11.5px] hover:opacity-80" style={{ borderColor: 'var(--nf-line)' }}>Revoke</button>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* Security: password & recovery codes */}
        {!user.is_guest && (
          <section className="grid sm:grid-cols-2 gap-4">
            <form onSubmit={changePassword} className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <h2 className="font-semibold text-[15px] inline-flex items-center gap-2"><KeyRound className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> Change Password</h2>
              <input type="password" required value={curPw} onChange={(e) => setCurPw(e.target.value)} placeholder="Current password" className="nf-input" />
              <input type="password" required value={newPw} onChange={(e) => setNewPw(e.target.value)} placeholder="New password (min 10 chars)" className="nf-input" />
              <button type="submit" className="px-4 py-2 rounded-xl text-[12.5px] font-semibold border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>Update password</button>
            </form>

            <form onSubmit={regenerateCodes} className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <h2 className="font-semibold text-[15px]">Recovery Codes ({remainingCodes} left)</h2>
              <input type="password" required value={regenPw} onChange={(e) => setRegenPw(e.target.value)} placeholder="Confirm password to regenerate" className="nf-input" />
              <button type="submit" className="px-4 py-2 rounded-xl text-[12.5px] font-semibold border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>Generate 10 new codes</button>
              {freshCodes && (
                <div className="p-3 rounded-xl border font-mono text-[11.5px] grid grid-cols-2 gap-1" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                  {freshCodes.map((c) => <span key={c}>{c}</span>)}
                </div>
              )}
            </form>
          </section>
        )}

        {/* Data Export */}
        <section className="p-5 rounded-2xl border flex flex-wrap items-center justify-between gap-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <div>
            <h2 className="font-semibold text-[15px]">Export all my data</h2>
            <p className="text-[12.5px]" style={{ color: 'var(--nf-muted)' }}>Downloads a ZIP of all your projects, notes, chat history, preferences, and uploaded files.</p>
          </div>
          <a
            href="/api/auth/export-all"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13px] font-semibold"
            style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
          >
            <Download className="w-4 h-4" /> Export ZIP
          </a>
        </section>

        {/* Danger Zone */}
        <form onSubmit={deleteAccount} className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: '#FCA5A5' }}>
          <h2 className="font-semibold text-[15px] inline-flex items-center gap-2" style={{ color: '#B91C1C' }}>
            <Trash2 className="w-4 h-4" /> Delete my account and all data
          </h2>
          <p className="text-[12.5px]" style={{ color: 'var(--nf-muted)' }}>
            Permanently wipes all your projects, PDFs, uploads, caches, FTS indexes, and sessions from disk. Type <strong>{user.username}</strong> to confirm.
          </p>
          <div className="grid sm:grid-cols-2 gap-3">
            <input required value={delConfirm} onChange={(e) => setDelConfirm(e.target.value)} placeholder={`Type ${user.username}`} className="nf-input" />
            {!user.is_guest && (
              <input type="password" required value={delPw} onChange={(e) => setDelPw(e.target.value)} placeholder="Confirm password" className="nf-input" />
            )}
          </div>
          <button
            type="submit"
            disabled={delConfirm.trim().toLowerCase() !== user.username.toLowerCase()}
            className="px-4 py-2 rounded-xl text-[13px] font-semibold text-white disabled:opacity-40"
            style={{ background: '#DC2626' }}
          >
            Permanently delete account
          </button>
        </form>
      </main>
    </div>
  )
}
