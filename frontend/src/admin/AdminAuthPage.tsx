/** Admin entrance UI: /admin/login (2-step), /admin/setup, /admin/accept-invite.
 *  Plain neutral-gray design with one muted copper accent; zero marketing copy, zero fake placeholders. */

import { useEffect, useState } from 'react'
import { Download, Eye, EyeOff, Printer } from 'lucide-react'
import { type AdminUser, setAdminCsrf } from './adminClient'
import { Button, Input, StateBadge } from '../ui/primitives'

export function AdminAuthPage({
  mode,
  onAuthenticated,
}: {
  mode: 'setup' | 'login' | 'accept-invite'
  onAuthenticated: (admin: AdminUser, backupCodes?: string[]) => void
}) {
  const params = new URLSearchParams(window.location.search)
  const setupToken = params.get('token') || ''

  const [checking, setChecking] = useState(mode === 'setup')
  const [setupValid, setSetupValid] = useState(false)
  const [setupReason, setSetupReason] = useState('first_run')

  // 2-step sign-in state
  const [step, setStep] = useState<1 | 2>(1)
  const [useBackup, setUseBackup] = useState(false)

  // Shared fields
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [needsResetPw, setNeedsResetPw] = useState(false)
  const [enrollToken, setEnrollToken] = useState('')
  const [enrolledAdmin, setEnrolledAdmin] = useState<AdminUser | null>(null)
  const [totpCode, setTotpCode] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [inviteMeta, setInviteMeta] = useState<{ target_name: string; target_username: string; role: string } | null>(null)

  const [qrUrl, setQrUrl] = useState('')
  const [manualSecret, setManualSecret] = useState('')
  const [totpHandle, setTotpHandle] = useState('')

  const [backupCodes, setBackupCodes] = useState<string[] | null>(null)
  const [pendingDone, setPendingDone] = useState(false)

  const [showPw, setShowPw] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (mode !== 'setup') return
    if (!setupToken) {
      setSetupValid(false)
      setChecking(false)
      return
    }
    fetch(`/admin/api/auth/setup/check?token=${encodeURIComponent(setupToken)}`, { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.valid) {
          setSetupValid(true)
          setSetupReason(d.reason || 'first_run')
        } else setSetupValid(false)
      })
      .catch(() => setSetupValid(false))
      .finally(() => setChecking(false))
  }, [mode, setupToken])

  const initSetupTotp = async () => {
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/admin/api/auth/setup/init-totp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: setupToken, username: username || 'owner' }),
      })
      const d = await res.json().catch(() => ({}))
      if (!res.ok) return setError(d.detail || 'Could not generate authenticator secret.')
      setQrUrl(d.qr_data_url)
      setManualSecret(d.secret_manual)
      setTotpHandle(d.totp_handle)
    } finally {
      setLoading(false)
    }
  }

  const completeSetup = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/admin/api/auth/setup/complete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          token: setupToken,
          display_name: displayName.trim(),
          username: username.trim(),
          password,
          totp_handle: totpHandle,
          totp_code: totpCode.trim(),
        }),
      })
      const d = await res.json().catch(() => ({}))
      if (!res.ok) return setError(d.detail || 'Setup failed. Check the fields and try again.')
      setAdminCsrf(d.csrf_token)
      setBackupCodes(d.backup_codes || [])
      if (!d.backup_codes?.length) onAuthenticated(d.admin)
    } finally {
      setLoading(false)
    }
  }

  const handleStep1 = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (!username.trim() || !password) {
      setError('Enter your username and password.')
      return
    }
    setStep(2)
  }

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/admin/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          username: username.trim(),
          password,
          totp_code: totpCode.trim(),
          new_password: needsResetPw && newPassword ? newPassword : null,
        }),
      })
      if (res.headers.get('X-Admin-Totp-Enroll-Required') === '1') {
        const tok = res.headers.get('X-Admin-Enroll-Token') || ''
        setEnrollToken(tok)
        const rInit = await fetch('/admin/api/auth/enroll-totp/init', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({ enroll_token: tok }),
        })
        const initData = await rInit.json().catch(() => ({}))
        if (!rInit.ok) return setError(initData.detail || 'Could not start authenticator enrollment.')
        setQrUrl(initData.qr_data_url || '')
        setManualSecret(initData.secret_manual || '')
        setTotpHandle(initData.totp_handle || '')
        setNeedsResetPw(true)
        setError('')
        return
      }
      if (res.headers.get('X-Admin-Password-Reset-Required') === '1') {
        setNeedsResetPw(true)
        const d = await res.json().catch(() => ({}))
        return setError(d.detail || 'Set a new password to continue.')
      }
      const d = await res.json().catch(() => ({}))
      if (!res.ok) return setError(d.detail || 'Invalid credentials.')
      setAdminCsrf(d.csrf_token)
      onAuthenticated(d.admin)
    } catch {
      setError('Could not reach the local server. Check that it is running.')
    } finally {
      setLoading(false)
    }
  }

  const completeFirstEnroll = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/admin/api/auth/enroll-totp/complete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({
          enroll_token: enrollToken,
          new_password: newPassword,
          totp_handle: totpHandle,
          totp_code: totpCode.trim(),
        }),
      })
      const d = await res.json().catch(() => ({}))
      if (!res.ok) return setError(d.detail || 'Could not complete enrollment.')
      setAdminCsrf(d.csrf_token)
      setEnrolledAdmin(d.admin)
      setBackupCodes(d.backup_codes || [])
      if (!d.backup_codes?.length) onAuthenticated(d.admin)
    } catch {
      setError('Could not reach the local server. Check that it is running.')
    } finally {
      setLoading(false)
    }
  }

  const checkInvite = async () => {
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/admin/api/auth/invite/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: inviteCode.trim() }),
      })
      const d = await res.json().catch(() => ({}))
      if (!res.ok) return setError(d.detail || 'Invite code is invalid or expired.')
      setInviteMeta(d)
      setUsername(d.target_username || '')
      setDisplayName(d.target_name || '')
      const r2 = await fetch('/admin/api/auth/invite/init-totp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: inviteCode.trim() }),
      })
      const d2 = await r2.json().catch(() => ({}))
      if (r2.ok) {
        setQrUrl(d2.qr_data_url)
        setManualSecret(d2.secret_manual)
        setTotpHandle(d2.totp_handle)
      }
    } finally {
      setLoading(false)
    }
  }

  const acceptInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await fetch('/admin/api/auth/invite/accept', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: inviteCode.trim(),
          display_name: displayName.trim(),
          username: username.trim(),
          password,
          totp_handle: totpHandle,
          totp_code: totpCode.trim(),
        }),
      })
      const d = await res.json().catch(() => ({}))
      if (!res.ok) return setError(d.detail || 'Could not accept invite.')
      setBackupCodes(d.backup_codes || [])
      setPendingDone(true)
    } finally {
      setLoading(false)
    }
  }

  const downloadCodes = () => {
    if (!backupCodes) return
    const blob = new Blob(
      [`NoteForge admin backup codes (${username || 'owner'})\nEach code works once.\n\n` + backupCodes.join('\n') + '\n'],
      { type: 'text/plain' },
    )
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'noteforge-admin-backup-codes.txt'
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const fieldLabelStyle = { display: 'block', fontSize: 13, fontWeight: 500, color: 'var(--ops-gray-7)', marginBottom: 6 } as const

  return (
    <div className="ops-root" style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <header style={{ padding: '16px 24px' }}>
        <a href="/" style={{ fontSize: 14, fontWeight: 600, color: 'var(--ops-gray-7)', textDecoration: 'none' }}>
          NoteForge
        </a>
      </header>

      <main style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', padding: '10vh 20px 32px' }}>
        {mode === 'setup' && checking ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Checking setup token…</div>
        ) : mode === 'setup' && !setupValid ? (
          <div className="ops-surface" style={{ width: '100%', maxWidth: 400, padding: 24 }}>
            <h1 style={{ fontSize: 20, fontWeight: 600, margin: '0 0 8px 0' }}>Page not found</h1>
            <p style={{ fontSize: 13, color: 'var(--ops-gray-5)', margin: 0 }}>
              Setup requires a valid single-use token opened on this machine before an owner exists.
            </p>
          </div>
        ) : backupCodes && pendingDone ? (
          <div className="ops-surface" style={{ width: '100%', maxWidth: 440, padding: 24, display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Save backup codes</h1>
              <StateBadge label="Pending" tone="warn" />
            </div>
            <p style={{ fontSize: 13, color: 'var(--ops-gray-6)', margin: 0 }}>
              An existing admin must approve this account before you can sign in. Store these codes offline; they are shown once.
            </p>
            <div
              className="ops-mono"
              style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, padding: 12, background: 'var(--ops-gray-0)', border: '1px solid var(--ops-gray-3)', borderRadius: 4, fontSize: 13 }}
            >
              {backupCodes.map((c) => <div key={c}>{c}</div>)}
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <Button variant="primary" onClick={downloadCodes}><Download size={14} /> Download</Button>
              <Button variant="secondary" onClick={() => window.print()}><Printer size={14} /> Print</Button>
            </div>
          </div>
        ) : backupCodes && (mode === 'setup' || mode === 'login') ? (
          <div className="ops-surface" style={{ width: '100%', maxWidth: 440, padding: 24, display: 'flex', flexDirection: 'column', gap: 16 }}>
            <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Save backup codes</h1>
            <p style={{ fontSize: 13, color: 'var(--ops-gray-6)', margin: 0 }}>
              Each code signs you in once if you lose your authenticator app. Store them offline; they are shown once.
            </p>
            <div
              className="ops-mono"
              style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, padding: 12, background: 'var(--ops-gray-0)', border: '1px solid var(--ops-gray-3)', borderRadius: 4, fontSize: 13 }}
            >
              {backupCodes.map((c) => <div key={c}>{c}</div>)}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <Button variant="secondary" onClick={downloadCodes}><Download size={14} /> Download</Button>
              <Button variant="secondary" onClick={() => window.print()}><Printer size={14} /> Print</Button>
              <Button
                variant="primary"
                style={{ marginLeft: 'auto' }}
                onClick={() => (enrolledAdmin ? onAuthenticated(enrolledAdmin, backupCodes) : window.location.assign('/admin'))}
              >
                Open console
              </Button>
            </div>
          </div>
        ) : (
          <div style={{ width: '100%', maxWidth: 380 }}>
            <div className="ops-surface" style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 18 }}>
              <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0, color: 'var(--ops-gray-7)' }}>
                {mode === 'setup'
                  ? setupReason === 'reset_owner' ? 'Reset owner account' : 'Create owner account'
                  : mode === 'accept-invite'
                    ? 'Accept invite'
                    : mode === 'login' && enrollToken
                      ? 'First-time setup'
                      : step === 2
                        ? 'Verification code'
                        : 'Admin sign in'}
              </h1>

              {error && (
                <div
                  role="alert"
                  style={{
                    padding: '9px 11px',
                    borderRadius: 4,
                    border: '1px solid var(--ops-err-border)',
                    background: 'var(--ops-err-tint)',
                    color: 'var(--ops-err)',
                    fontSize: 13,
                  }}
                >
                  {error}
                </div>
              )}

              {mode === 'login' && step === 1 && (
                <form onSubmit={handleStep1} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div>
                    <label htmlFor="adm-user" style={fieldLabelStyle}>Username</label>
                    <Input
                      id="adm-user"
                      required
                      autoFocus
                      autoComplete="username"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                    />
                  </div>
                  <div>
                    <label htmlFor="adm-pw" style={fieldLabelStyle}>Password</label>
                    <div style={{ position: 'relative' }}>
                      <Input
                        id="adm-pw"
                        required
                        type={showPw ? 'text' : 'password'}
                        autoComplete="current-password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        style={{ paddingRight: 36 }}
                      />
                      <button
                        type="button"
                        onClick={() => setShowPw((s) => !s)}
                        aria-label={showPw ? 'Hide password' : 'Show password'}
                        style={{
                          position: 'absolute',
                          right: 6,
                          top: '50%',
                          transform: 'translateY(-50%)',
                          background: 'transparent',
                          border: 0,
                          color: 'var(--ops-gray-5)',
                          cursor: 'pointer',
                          padding: 4,
                          display: 'flex',
                        }}
                      >
                        {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>
                  <Button type="submit" variant="primary" style={{ width: '100%', height: 34 }}>
                    Continue
                  </Button>
                </form>
              )}

              {mode === 'login' && enrollToken ? (
                <form onSubmit={completeFirstEnroll} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <p style={{ fontSize: 13, color: 'var(--ops-gray-6)', margin: 0 }}>
                    Set a new strong password and enroll your authenticator app to finish first-time admin setup.
                  </p>
                  <div>
                    <label htmlFor="adm-enr-pw" style={fieldLabelStyle}>New password</label>
                    <Input
                      id="adm-enr-pw"
                      required
                      type="password"
                      autoComplete="new-password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                    />
                  </div>
                  {qrUrl && (
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, padding: 10, background: '#fff', border: '1px solid var(--ops-gray-3)', borderRadius: 4 }}>
                      <img src={qrUrl} alt="TOTP QR code" width={160} height={160} />
                      <div className="ops-mono" style={{ fontSize: 12, color: '#333', wordBreak: 'break-all', textAlign: 'center' }}>
                        {manualSecret}
                      </div>
                    </div>
                  )}
                  <div>
                    <label htmlFor="adm-enr-code" style={fieldLabelStyle}>6-digit code from authenticator</label>
                    <Input
                      id="adm-enr-code"
                      required
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      className="ops-mono"
                      style={{ fontSize: 14, letterSpacing: '0.16em' }}
                    />
                  </div>
                  <Button type="submit" variant="primary" disabled={loading} style={{ width: '100%', height: 34 }}>
                    {loading ? 'Saving…' : 'Complete setup'}
                  </Button>
                </form>
              ) : mode === 'login' && step === 2 && (
                <form onSubmit={handleLogin} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div>
                    <label htmlFor="adm-code" style={fieldLabelStyle}>
                      {useBackup ? 'Backup code' : '6-digit code'}
                    </label>
                    <Input
                      id="adm-code"
                      autoFocus
                      autoComplete="one-time-code"
                      inputMode={useBackup ? 'text' : 'numeric'}
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      className="ops-mono"
                      style={{ fontSize: 14, letterSpacing: useBackup ? '0.02em' : '0.16em' }}
                    />
                    <div style={{ marginTop: 6, fontSize: 12, color: 'var(--ops-gray-5)' }}>
                      First sign-in? Leave blank and click Sign in to set up your password and authenticator.
                    </div>
                    <div style={{ marginTop: 8 }}>
                      <button
                        type="button"
                        className="ops-link"
                        style={{ fontSize: 12 }}
                        onClick={() => {
                          setUseBackup((b) => !b)
                          setTotpCode('')
                          setError('')
                        }}
                      >
                        {useBackup ? 'Use authenticator code' : 'Use a backup code'}
                      </button>
                    </div>
                  </div>
                  {needsResetPw && (
                    <div>
                      <label htmlFor="adm-newpw" style={fieldLabelStyle}>New password</label>
                      <Input
                        id="adm-newpw"
                        required
                        type="password"
                        autoComplete="new-password"
                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                      />
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: 8 }}>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setStep(1)
                        setTotpCode('')
                        setError('')
                      }}
                    >
                      Back
                    </Button>
                    <Button type="submit" variant="primary" disabled={loading} style={{ flex: 1, height: 34 }}>
                      {loading ? 'Signing in…' : 'Sign in'}
                    </Button>
                  </div>
                </form>
              )}

              {mode === 'setup' && (
                <form onSubmit={completeSetup} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div>
                    <label htmlFor="setup-name" style={fieldLabelStyle}>Display name</label>
                    <Input id="setup-name" required value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
                  </div>
                  <div>
                    <label htmlFor="setup-user" style={fieldLabelStyle}>Username</label>
                    <Input id="setup-user" required autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
                  </div>
                  <div>
                    <label htmlFor="setup-pw" style={fieldLabelStyle}>Password</label>
                    <Input id="setup-pw" required type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                    <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', marginTop: 4 }}>Minimum 10 characters.</div>
                  </div>
                  {!qrUrl ? (
                    <Button type="button" variant="primary" disabled={loading || !username.trim()} onClick={initSetupTotp} style={{ width: '100%', height: 34 }}>
                      Generate authenticator QR
                    </Button>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, paddingTop: 4, borderTop: '1px solid var(--ops-gray-3)' }}>
                      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                        <img src={qrUrl} alt="Authenticator QR code" style={{ width: 148, height: 148, background: '#ffffff', padding: 6, border: '1px solid var(--ops-gray-3)', borderRadius: 4 }} />
                        <code className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-6)', userSelect: 'all', overflowWrap: 'anywhere', textAlign: 'center' }}>{manualSecret}</code>
                      </div>
                      <div>
                        <label htmlFor="setup-totp" style={fieldLabelStyle}>6-digit code</label>
                        <Input id="setup-totp" required inputMode="numeric" autoComplete="one-time-code" value={totpCode} onChange={(e) => setTotpCode(e.target.value)} className="ops-mono" />
                      </div>
                      <Button type="submit" variant="primary" disabled={loading} style={{ width: '100%', height: 34 }}>
                        {loading ? 'Creating…' : 'Create owner account'}
                      </Button>
                    </div>
                  )}
                </form>
              )}

              {mode === 'accept-invite' && !inviteMeta && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div>
                    <label htmlFor="inv-code" style={fieldLabelStyle}>Invite code</label>
                    <Input id="inv-code" autoFocus value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} className="ops-mono" />
                  </div>
                  <Button variant="primary" disabled={loading || !inviteCode.trim()} onClick={checkInvite} style={{ width: '100%', height: 34 }}>
                    Verify code
                  </Button>
                </div>
              )}

              {mode === 'accept-invite' && inviteMeta && (
                <form onSubmit={acceptInvite} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 13 }}>
                    <span>Assigned role</span>
                    <StateBadge label={inviteMeta.role} />
                  </div>
                  <div>
                    <label htmlFor="inv-name" style={fieldLabelStyle}>Display name</label>
                    <Input id="inv-name" required value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
                  </div>
                  <div>
                    <label htmlFor="inv-user" style={fieldLabelStyle}>Username</label>
                    <Input id="inv-user" required autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
                  </div>
                  <div>
                    <label htmlFor="inv-pw" style={fieldLabelStyle}>Password</label>
                    <Input id="inv-pw" required type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                  </div>
                  {qrUrl && (
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, paddingTop: 4, borderTop: '1px solid var(--ops-gray-3)' }}>
                      <img src={qrUrl} alt="Authenticator QR code" style={{ width: 132, height: 132, background: '#ffffff', padding: 6, border: '1px solid var(--ops-gray-3)', borderRadius: 4 }} />
                      <code className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-6)', userSelect: 'all', overflowWrap: 'anywhere', textAlign: 'center' }}>{manualSecret}</code>
                    </div>
                  )}
                  <div>
                    <label htmlFor="inv-totp" style={fieldLabelStyle}>6-digit code</label>
                    <Input id="inv-totp" required inputMode="numeric" autoComplete="one-time-code" value={totpCode} onChange={(e) => setTotpCode(e.target.value)} className="ops-mono" />
                  </div>
                  <Button type="submit" variant="primary" disabled={loading} style={{ width: '100%', height: 34 }}>
                    Submit for approval
                  </Button>
                </form>
              )}
            </div>

            <div style={{ marginTop: 14, textAlign: 'center', fontSize: 13 }}>
              {mode === 'login' ? (
                <a href="/admin/accept-invite" className="ops-link">Have an invite?</a>
              ) : (
                <a href="/admin/login" className="ops-link">Admin sign in</a>
              )}
            </div>
          </div>
        )}
      </main>

      <footer style={{ padding: '14px 24px', textAlign: 'center', fontSize: 12, color: 'var(--ops-gray-5)' }}>
        <a href="/" style={{ color: 'var(--ops-gray-5)', textDecoration: 'none' }}>Back to site</a>
      </footer>
    </div>
  )
}
