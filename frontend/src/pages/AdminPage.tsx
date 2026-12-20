import { useEffect, useState } from 'react'
import { ArrowLeft, Check, KeyRound, Plus, Shield, Trash2, Users, Wifi } from 'lucide-react'
import { BrandMark } from '../components/BrandMark'
import { type AuthUser, formatBytes, navigate } from '../utils/authClient'

interface AdminUserRow {
  id: string
  username: string
  email: string | null
  display_name: string
  role: 'admin' | 'user'
  is_guest: boolean
  disabled: boolean
  storage_quota_bytes: number
  disk_bytes_used: number
  gpu_seconds: number
  project_count: number
  job_count: number
  created_at: string
  last_login_at: string | null
}

interface AdminOverview {
  total_users: number
  guest_users: number
  disabled_users: number
  total_disk_bytes: number
  total_jobs: number
  total_gpu_seconds: number
  gpu_queue: { busy: boolean; queue_depth: number }
  allow_lan: boolean
  lan_urls: string[]
  guest_mode_enabled: boolean
  registration_enabled: boolean
}

export function AdminPage({ user }: { user: AuthUser }) {
  const [overview, setOverview] = useState<AdminOverview | null>(null)
  const [users, setUsers] = useState<AdminUserRow[]>([])
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  const [newUser, setNewUser] = useState({ username: '', password: '', email: '', role: 'user', storage_quota_mb: 2048 })
  const [createdCodes, setCreatedCodes] = useState<string[] | null>(null)

  const load = async () => {
    const [oRes, uRes] = await Promise.all([fetch('/api/admin/overview'), fetch('/api/admin/users')])
    if (oRes.ok) setOverview(await oRes.json())
    if (uRes.ok) setUsers(await uRes.json())
    else if (uRes.status === 403) setErr('Admin role required.')
  }

  useEffect(() => {
    if (user.role === 'admin') void load()
  }, [user.role])

  if (user.role !== 'admin') {
    return (
      <div className="min-h-screen flex items-center justify-center p-6" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
        <div className="max-w-sm text-center space-y-3 p-6 rounded-2xl border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <Shield className="w-8 h-8 mx-auto" style={{ color: '#DC2626' }} />
          <h1 className="text-xl font-semibold">Admin access required</h1>
          <p className="text-[13px]" style={{ color: 'var(--nf-muted)' }}>Only admin accounts can view the system console.</p>
          <button onClick={() => navigate('/app')} className="px-4 py-2 rounded-xl text-[13px] font-semibold" style={{ background: 'var(--nf-accent)', color: '#fff' }}>Return to studio</button>
        </div>
      </div>
    )
  }

  const flash = (m: string) => {
    setErr('')
    setMsg(m)
    window.setTimeout(() => setMsg(''), 2500)
  }

  const toggleSetting = async (key: 'guest_mode_enabled' | 'allow_lan' | 'registration_enabled', val: boolean) => {
    const res = await fetch('/api/admin/settings', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [key]: val }),
    })
    if (res.ok) {
      flash('Server setting updated')
      void load()
    }
  }

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault()
    const res = await fetch('/api/admin/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...newUser, email: newUser.email || null }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Could not create user.')
    setCreatedCodes(data.recovery_codes ?? null)
    setNewUser({ username: '', password: '', email: '', role: 'user', storage_quota_mb: 2048 })
    flash(`Created @${data.user.username}`)
    void load()
  }

  const patchUser = async (id: string, patch: Record<string, unknown>) => {
    const res = await fetch(`/api/admin/users/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Update failed.')
    flash('Account updated')
    void load()
  }

  const deleteUser = async (row: AdminUserRow) => {
    if (!window.confirm(`Permanently delete @${row.username} and ALL of their files & notes?`)) return
    const res = await fetch(`/api/admin/users/${row.id}`, { method: 'DELETE' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setErr(data.detail || 'Delete failed.')
    flash(`Deleted @${row.username}`)
    void load()
  }

  return (
    <div className="min-h-screen" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
      <header className="px-6 py-4 flex items-center justify-between border-b" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
        <div className="flex items-center gap-4">
          <button onClick={() => navigate('/app')} className="inline-flex items-center gap-1.5 text-[13px] font-medium hover:opacity-80" style={{ color: 'var(--nf-muted)' }}>
            <ArrowLeft className="w-4 h-4" /> Studio
          </button>
          <BrandMark size={24} />
        </div>
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11.5px] font-semibold" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>
          <Shield className="w-3.5 h-3.5" /> Admin Console
        </span>
      </header>

      <main className="max-w-5xl mx-auto p-6 space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-3xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>Admin Console</h1>
            <p className="text-[13px] mt-0.5" style={{ color: 'var(--nf-muted)' }}>
              Privacy rule: Admins see account metadata &amp; aggregate usage only — <strong>never</strong> other users&apos; notes content.
            </p>
          </div>
        </div>

        {msg && <div className="px-4 py-2 rounded-xl text-[13px] font-medium flex items-center gap-2" style={{ background: '#DCFCE7', color: '#166534' }}><Check className="w-4 h-4" /> {msg}</div>}
        {err && <div className="px-4 py-2 rounded-xl text-[13px] font-medium" style={{ background: '#FEE2E2', color: '#991B1B' }}>{err}</div>}

        {/* Overview KPIs */}
        {overview && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <Kpi label="Users" value={String(overview.total_users)} sub={overview.guest_users ? `${overview.guest_users} guest` : '0 guests'} />
            <Kpi label="Total Disk" value={formatBytes(overview.total_disk_bytes)} sub="Isolated per user" />
            <Kpi label="Jobs" value={String(overview.total_jobs)} sub={`Queue depth: ${overview.gpu_queue.queue_depth}`} />
            <Kpi label="GPU Seconds" value={`${overview.total_gpu_seconds.toFixed(1)} s`} sub={overview.gpu_queue.busy ? 'Slot busy' : 'Slot idle'} />
          </div>
        )}

        {/* Global server toggles */}
        {overview && (
          <section className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <h2 className="font-semibold text-[15px] inline-flex items-center gap-2"><Wifi className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> Access &amp; Network Policy</h2>
            <ToggleRow label="Allow public registration" desc="Let new people create accounts at /signup." checked={overview.registration_enabled} onChange={(v) => toggleSetting('registration_enabled', v)} />
            <ToggleRow label="Guest mode (off by default)" desc="Allow temporary workspaces deleted on sign-out or after 24 hours." checked={overview.guest_mode_enabled} onChange={(v) => toggleSetting('guest_mode_enabled', v)} />
            <ToggleRow label="Allow other devices on my network (LAN)" desc="Warning: requires login on every device. Run start_lan.bat to bind 0.0.0.0." checked={overview.allow_lan} onChange={(v) => toggleSetting('allow_lan', v)} />
            {overview.allow_lan && overview.lan_urls.length > 0 && (
              <div className="p-3 rounded-xl border text-[12px] font-mono" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                LAN access URLs: {overview.lan_urls.join(' · ')}
              </div>
            )}
          </section>
        )}

        {/* Create user */}
        <form onSubmit={createUser} className="p-5 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <h2 className="font-semibold text-[15px] inline-flex items-center gap-2"><Plus className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> Create User</h2>
          <div className="grid sm:grid-cols-5 gap-2.5">
            <input required value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} placeholder="username" className="nf-input" />
            <input type="password" required value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} placeholder="password (10+)" className="nf-input" />
            <input value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} placeholder="email (optional)" className="nf-input" />
            <input type="number" min={64} max={102400} value={newUser.storage_quota_mb} onChange={(e) => setNewUser({ ...newUser, storage_quota_mb: Number(e.target.value) })} className="nf-input" title="Quota (MB)" />
            <button type="submit" className="px-4 py-2 rounded-xl text-[13px] font-semibold" style={{ background: 'var(--nf-accent)', color: '#fff' }}>Add user</button>
          </div>
          {createdCodes && (
            <div className="p-3 rounded-xl border text-[11.5px] font-mono space-y-1" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
              <div className="font-sans font-semibold">One-time recovery codes (share privately with user — shown once):</div>
              <div className="grid grid-cols-5 gap-1">{createdCodes.map((c) => <span key={c}>{c}</span>)}</div>
            </div>
          )}
        </form>

        {/* Users table (zero content columns!) */}
        <section className="rounded-2xl border overflow-x-auto" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
          <div className="px-5 py-3.5 border-b flex items-center gap-2 font-semibold text-[15px]" style={{ borderColor: 'var(--nf-line)' }}>
            <Users className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> Accounts ({users.length})
          </div>
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="text-left border-b" style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
                <th className="py-2.5 px-4">User</th>
                <th className="py-2.5 px-3">Role</th>
                <th className="py-2.5 px-3">Disk / Quota</th>
                <th className="py-2.5 px-3">Projects / Jobs</th>
                <th className="py-2.5 px-3">GPU s</th>
                <th className="py-2.5 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((r) => (
                <tr key={r.id} className="border-b last:border-0" style={{ borderColor: 'var(--nf-line)' }}>
                  <td className="py-2.5 px-4">
                    <div className="font-medium">@{r.username} {r.disabled && <span className="text-[10.5px] px-1.5 py-0.5 rounded bg-red-100 text-red-700 ml-1">Disabled</span>}</div>
                    <div className="text-[11px]" style={{ color: 'var(--nf-muted)' }}>{r.email || 'no email'}</div>
                  </td>
                  <td className="py-2.5 px-3 uppercase text-[11px] font-semibold">{r.role}</td>
                  <td className="py-2.5 px-3">{formatBytes(r.disk_bytes_used)} / {formatBytes(r.storage_quota_bytes)}</td>
                  <td className="py-2.5 px-3">{r.project_count} / {r.job_count}</td>
                  <td className="py-2.5 px-3">{r.gpu_seconds.toFixed(1)}</td>
                  <td className="py-2.5 px-4">
                    <div className="flex items-center justify-end gap-1.5">
                      <button
                        onClick={() => {
                          const mb = window.prompt('New storage quota in MB:', String(Math.round(r.storage_quota_bytes / (1024 * 1024))))
                          if (mb && Number(mb) >= 64) void patchUser(r.id, { storage_quota_mb: Number(mb) })
                        }}
                        className="px-2 py-1 rounded-lg border text-[11px]"
                        style={{ borderColor: 'var(--nf-line)' }}
                      >
                        Quota
                      </button>
                      <button
                        onClick={() => {
                          const pw = window.prompt(`Reset password for @${r.username} (min 10 chars):`)
                          if (pw) void patchUser(r.id, { reset_password: pw })
                        }}
                        className="p-1.5 rounded-lg border"
                        style={{ borderColor: 'var(--nf-line)' }}
                        title="Reset password"
                      >
                        <KeyRound className="w-3.5 h-3.5" />
                      </button>
                      {r.id !== user.id && (
                        <>
                          <button
                            onClick={() => void patchUser(r.id, { disabled: !r.disabled })}
                            className="px-2 py-1 rounded-lg border text-[11px]"
                            style={{ borderColor: 'var(--nf-line)' }}
                          >
                            {r.disabled ? 'Enable' : 'Disable'}
                          </button>
                          <button
                            onClick={() => void deleteUser(r)}
                            className="p-1.5 rounded-lg border text-red-600"
                            style={{ borderColor: 'var(--nf-line)' }}
                            title="Delete user"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </main>
    </div>
  )
}

function Kpi({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="p-4 rounded-2xl border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
      <div className="text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>{label}</div>
      <div className="text-2xl font-semibold mt-0.5">{value}</div>
      <div className="text-[11px] mt-0.5" style={{ color: 'var(--nf-muted)' }}>{sub}</div>
    </div>
  )
}

function ToggleRow({ label, desc, checked, onChange }: { label: string; desc: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center justify-between gap-4 py-1.5 cursor-pointer">
      <div>
        <div className="text-[13px] font-medium">{label}</div>
        <div className="text-[11.5px]" style={{ color: 'var(--nf-muted)' }}>{desc}</div>
      </div>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="w-4 h-4 shrink-0" style={{ accentColor: 'var(--nf-accent)' }} />
    </label>
  )
}
