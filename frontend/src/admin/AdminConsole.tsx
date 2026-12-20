/** NoteForge Pro Admin Console shell: 220px collapsible grouped sidebar (Operate / Configure / Safety),
 *  quiet topbar with account menu (step-up countdown inside menu), Ctrl+K palette, `?` shortcut sheet. */

import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  Bell,
  Cpu,
  FileCode2,
  FlaskConical,
  Flag,
  Globe,
  HardDrive,
  Image as ImageIcon,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Palette,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Shield,
  ShieldCheck,
  Terminal,
  User,
  Users,
} from 'lucide-react'
import { type AdminUser, adminFetch } from './adminClient'
import { Button, Dialog, Input, StatusDot, ToastProvider, useToast } from '../ui/primitives'
import { OverviewTab } from './AdminOverview'
import { AdminsTab, JobsTab, ModelsTab, QueueTab, SecurityTab, UsersTab } from './AdminDataPages'
import {
  AccessTab,
  BackupsTab,
  EvalsTab,
  FlagsTab,
  ImagesTab,
  LandingTab,
  LogsTab,
  MyAccountTab,
  PromptsTab,
  SettingsTab,
  ThemesTab,
} from './AdminConfigPages'

interface NavItem {
  id: string
  label: string
  group: 'Operate' | 'Configure' | 'Safety'
  icon: typeof LayoutDashboard
}

const NAV_GROUPS: { label: 'Operate' | 'Configure' | 'Safety'; items: NavItem[] }[] = [
  {
    label: 'Operate',
    items: [
      { id: 'overview', label: 'Overview', group: 'Operate', icon: LayoutDashboard },
      { id: 'users', label: 'Users', group: 'Operate', icon: Users },
      { id: 'gpu', label: 'Queue', group: 'Operate', icon: Activity },
      { id: 'jobs', label: 'Jobs', group: 'Operate', icon: ListChecks },
    ],
  },
  {
    label: 'Configure',
    items: [
      { id: 'models', label: 'Models', group: 'Configure', icon: Cpu },
      { id: 'images', label: 'Images', group: 'Configure', icon: ImageIcon },
      { id: 'prompts', label: 'Prompts', group: 'Configure', icon: FileCode2 },
      { id: 'themes', label: 'Themes', group: 'Configure', icon: Palette },
      { id: 'flags', label: 'Flags', group: 'Configure', icon: Flag },
      { id: 'landing', label: 'Landing', group: 'Configure', icon: Globe },
    ],
  },
  {
    label: 'Safety',
    items: [
      { id: 'admins', label: 'Admins', group: 'Safety', icon: ShieldCheck },
      { id: 'access', label: 'Access', group: 'Safety', icon: KeyRound },
      { id: 'security', label: 'Security', group: 'Safety', icon: Shield },
      { id: 'storage', label: 'Backups', group: 'Safety', icon: HardDrive },
      { id: 'evals', label: 'Evals', group: 'Safety', icon: FlaskConical },
      { id: 'diagnostics', label: 'Logs', group: 'Safety', icon: Terminal },
      { id: 'settings', label: 'Settings', group: 'Safety', icon: Settings },
    ],
  },
]

const ALL_PAGES: NavItem[] = [
  ...NAV_GROUPS.flatMap((g) => g.items),
  { id: 'account', label: 'My account', group: 'Safety', icon: User },
]

function applyOpsTheme(choice: 'system' | 'light' | 'dark') {
  try {
    if (choice === 'system') {
      localStorage.removeItem('ops_theme')
      document.documentElement.removeAttribute('data-ops-theme')
    } else {
      localStorage.setItem('ops_theme', choice)
      document.documentElement.setAttribute('data-ops-theme', choice)
    }
  } catch {}
}

function fmtCountdown(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

function AdminShellInner({
  admin,
  onLoggedOut,
  onRefreshAdmin,
}: {
  admin: AdminUser
  onLoggedOut: () => void
  onRefreshAdmin: () => void
}) {
  const toast = useToast()
  const [tab, setTab] = useState<string>(() => {
    const h = window.location.hash.replace('#', '')
    return ALL_PAGES.some((p) => p.id === h) ? h : 'overview'
  })
  const [collapsed, setCollapsed] = useState(false)
  const [themeChoice, setThemeChoice] = useState<'system' | 'light' | 'dark'>(() => {
    try {
      const saved = localStorage.getItem('ops_theme')
      if (saved === 'light' || saved === 'dark') return saved
    } catch {}
    return 'system'
  })

  const [cmdOpen, setCmdOpen] = useState(false)
  const [cmdQ, setCmdQ] = useState('')
  const [helpOpen, setHelpOpen] = useState(false)
  const [acctOpen, setAcctOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [notifs, setNotifs] = useState<any[]>([])

  // Step-up re-authentication modal + local 5-minute countdown for account menu
  const [stepUpOpen, setStepUpOpen] = useState(false)
  const [stepUpUntil, setStepUpUntil] = useState<number>(() => (admin.step_up_valid ? Date.now() + 300_000 : 0))
  const [nowMs, setNowMs] = useState(Date.now())
  const [suPw, setSuPw] = useState('')
  const [suTotp, setSuTotp] = useState('')
  const [suErr, setSuErr] = useState('')

  const acctRef = useRef<HTMLDivElement>(null)
  const notifRef = useRef<HTMLDivElement>(null)

  const navigate = useCallback((id: string) => {
    setTab(id)
    window.history.replaceState(null, '', `#${id}`)
  }, [])

  const loadNotifs = useCallback(() => {
    adminFetch<any[]>('/notifications').then(setNotifs).catch(() => {})
  }, [])

  useEffect(() => {
    loadNotifs()
    const tick = window.setInterval(() => setNowMs(Date.now()), 1000)
    const onStepUp = () => setStepUpOpen(true)
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      const inField = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCmdQ('')
        setCmdOpen((v) => !v)
      } else if (!inField && e.key === '?') {
        e.preventDefault()
        setHelpOpen((v) => !v)
      }
    }
    const onDoc = (e: MouseEvent) => {
      if (acctRef.current && !acctRef.current.contains(e.target as Node)) setAcctOpen(false)
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) setNotifOpen(false)
    }
    window.addEventListener('nf:admin-stepup-required', onStepUp)
    window.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onDoc)
    return () => {
      window.clearInterval(tick)
      window.removeEventListener('nf:admin-stepup-required', onStepUp)
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onDoc)
    }
  }, [loadNotifs])

  useEffect(() => {
    if (admin.step_up_valid && stepUpUntil <= Date.now()) {
      setStepUpUntil(Date.now() + 300_000)
    }
  }, [admin.step_up_valid, stepUpUntil])

  const unreadCount = notifs.filter((n) => !n.read).length
  const stepUpLeftS = Math.max(0, Math.floor((stepUpUntil - nowMs) / 1000))
  const currentMeta = ALL_PAGES.find((p) => p.id === tab) || ALL_PAGES[0]
  void currentMeta
  const cmdMatches = ALL_PAGES.filter((p) => p.label.toLowerCase().includes(cmdQ.toLowerCase()) || p.group.toLowerCase().includes(cmdQ.toLowerCase()))

  const submitStepUp = async (e: React.FormEvent) => {
    e.preventDefault()
    setSuErr('')
    try {
      await adminFetch('/auth/step-up', { method: 'POST', body: JSON.stringify({ password: suPw, totp_code: suTotp }) })
      setStepUpOpen(false)
      setSuPw('')
      setSuTotp('')
      setStepUpUntil(Date.now() + 300_000)
      onRefreshAdmin()
      toast.push('Step-up verified for 5 minutes. Retry your action.', 'ok')
    } catch (err: any) {
      setSuErr(err.message)
    }
  }

  return (
    <div className="ops-root" style={{ minHeight: '100vh', display: 'flex' }}>
      {/* Collapsible 220px Grouped Sidebar */}
      <aside
        style={{
          width: collapsed ? 52 : 220,
          flexShrink: 0,
          background: 'var(--ops-gray-1)',
          borderRight: '1px solid var(--ops-gray-3)',
          display: 'flex',
          flexDirection: 'column',
          transition: 'width 150ms ease',
        }}
      >
        <div
          style={{
            height: 48,
            padding: collapsed ? '0 8px' : '0 14px',
            borderBottom: '1px solid var(--ops-gray-3)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: collapsed ? 'center' : 'space-between',
          }}
        >
          {!collapsed && (
            <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--ops-gray-7)', letterSpacing: '-0.01em' }}>
              NoteForge
            </span>
          )}
          <Button
            variant="ghost"
            size="sm"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? <PanelLeftOpen size={16} strokeWidth={1.65} /> : <PanelLeftClose size={16} strokeWidth={1.65} />}
          </Button>
        </div>

        <nav style={{ flex: 1, overflowY: 'auto', padding: collapsed ? '8px 6px' : '10px 8px', display: 'flex', flexDirection: 'column', gap: 14 }}>
          {NAV_GROUPS.map((grp) => (
            <div key={grp.label} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              {!collapsed && (
                <div style={{ padding: '0 10px 4px', fontSize: 12, fontWeight: 500, color: 'var(--ops-gray-5)' }}>
                  {grp.label}
                </div>
              )}
              {grp.items.map((it) => {
                const Icon = it.icon
                const active = tab === it.id
                return (
                  <button
                    key={it.id}
                    type="button"
                    data-active={active}
                    title={collapsed ? it.label : undefined}
                    onClick={() => navigate(it.id)}
                    className="ops-nav-item"
                    style={collapsed ? { justifyContent: 'center', padding: 0 } : undefined}
                  >
                    <Icon size={16} strokeWidth={1.65} style={{ flexShrink: 0, color: active ? 'var(--ops-accent)' : 'var(--ops-gray-5)' }} />
                    {!collapsed && <span>{it.label}</span>}
                  </button>
                )
              })}
            </div>
          ))}
        </nav>

        <div style={{ borderTop: '1px solid var(--ops-gray-3)', padding: collapsed ? '8px 6px' : '8px' }}>
          <button
            type="button"
            data-active={tab === 'account'}
            onClick={() => navigate('account')}
            className="ops-nav-item"
            title={collapsed ? `@${admin.username}` : undefined}
            style={collapsed ? { justifyContent: 'center', padding: 0 } : undefined}
          >
            <User size={16} strokeWidth={1.65} style={{ flexShrink: 0, color: 'var(--ops-gray-5)' }} />
            {!collapsed && <span className="ops-mono" style={{ fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis' }}>@{admin.username}</span>}
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
        <header
          style={{
            height: 48,
            padding: '0 24px',
            background: 'var(--ops-gray-1)',
            borderBottom: '1px solid var(--ops-gray-3)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
          }}
        >
          <div />

          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Button variant="ghost" size="sm" onClick={() => { setCmdQ(''); setCmdOpen(true) }}>
              Jump… <span className="ops-mono" style={{ color: 'var(--ops-gray-5)', fontSize: 12 }}>Ctrl+K</span>
            </Button>

            <div ref={notifRef} style={{ position: 'relative' }}>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Notifications (${unreadCount} unread)`}
                onClick={() => {
                  setNotifOpen((v) => !v)
                  loadNotifs()
                }}
                style={{ position: 'relative' }}
              >
                <Bell size={16} strokeWidth={1.65} />
                {unreadCount > 0 && (
                  <span style={{ position: 'absolute', top: 3, right: 3, width: 7, height: 7, borderRadius: 9999, background: 'var(--ops-warn)' }} />
                )}
              </Button>
              {notifOpen && (
                <div
                  className="ops-popover"
                  style={{ position: 'absolute', right: 0, top: 'calc(100% + 6px)', width: 320, padding: 12, zIndex: 45, maxHeight: 360, overflowY: 'auto' }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
                    <span style={{ fontSize: 13, fontWeight: 600 }}>Notifications</span>
                    <button
                      type="button"
                      className="ops-link"
                      style={{ fontSize: 12 }}
                      onClick={async () => {
                        await adminFetch('/notifications/read', { method: 'POST' })
                        loadNotifs()
                      }}
                    >
                      Mark read
                    </button>
                  </div>
                  {notifs.length === 0 ? (
                    <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', padding: '8px 0' }}>No notifications.</div>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {notifs.map((n) => (
                        <div key={n.id} style={{ padding: 8, borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: n.read ? 'transparent' : 'var(--ops-gray-0)' }}>
                          <div style={{ fontSize: 12, fontWeight: 500, color: 'var(--ops-gray-7)' }}>{n.title}</div>
                          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{n.body}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div ref={acctRef} style={{ position: 'relative' }}>
              <Button variant="secondary" size="sm" onClick={() => setAcctOpen((v) => !v)}>
                <span className="ops-mono">{admin.username}</span>
              </Button>
              {acctOpen && (
                <div
                  className="ops-popover"
                  style={{ position: 'absolute', right: 0, top: 'calc(100% + 6px)', width: 236, padding: 6, zIndex: 45, display: 'flex', flexDirection: 'column', gap: 2 }}
                >
                  <div style={{ padding: '6px 10px 8px', borderBottom: '1px solid var(--ops-gray-3)', marginBottom: 4 }}>
                    <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--ops-gray-7)' }}>{admin.display_name}</div>
                    <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Role: {admin.role}</div>
                    {stepUpLeftS > 0 ? (
                      <div className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-ok)', marginTop: 4, display: 'flex', alignItems: 'center', gap: 6 }}>
                        <StatusDot tone="ok" size={6} /> Step-up active ({fmtCountdown(stepUpLeftS)})
                      </div>
                    ) : (
                      <button
                        type="button"
                        className="ops-link"
                        style={{ fontSize: 12, marginTop: 4 }}
                        onClick={() => {
                          setAcctOpen(false)
                          setStepUpOpen(true)
                        }}
                      >
                        Verify step-up
                      </button>
                    )}
                  </div>

                  <div style={{ padding: '4px 10px', fontSize: 12, color: 'var(--ops-gray-5)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                    <span>Theme</span>
                    <select
                      aria-label="Console theme"
                      value={themeChoice}
                      onChange={(e) => {
                        const v = e.target.value as 'system' | 'light' | 'dark'
                        setThemeChoice(v)
                        applyOpsTheme(v)
                      }}
                      className="ops-select"
                      style={{ height: 24, width: 96, fontSize: 12, padding: '0 6px' }}
                    >
                      <option value="system">System</option>
                      <option value="light">Light</option>
                      <option value="dark">Dark</option>
                    </select>
                  </div>

                  <MenuBtn onClick={() => { setAcctOpen(false); navigate('account') }}>My account</MenuBtn>
                  <MenuBtn onClick={() => { setAcctOpen(false); setHelpOpen(true) }}>Keyboard shortcuts</MenuBtn>
                  <div style={{ borderTop: '1px solid var(--ops-gray-3)', margin: '4px 0' }} />
                  <MenuBtn
                    onClick={async () => {
                      await adminFetch('/auth/logout', { method: 'POST' }).catch(() => {})
                      onLoggedOut()
                    }}
                  >
                    Sign out
                  </MenuBtn>
                </div>
              )}
            </div>
          </div>
        </header>

        <main style={{ flex: 1, padding: '24px 28px 40px', width: '100%' }}>
          {tab === 'overview' && <OverviewTab onNav={navigate} />}
          {tab === 'users' && <UsersTab role={admin.role} />}
          {tab === 'gpu' && <QueueTab role={admin.role} />}
          {tab === 'jobs' && <JobsTab />}
          {tab === 'models' && <ModelsTab role={admin.role} />}
          {tab === 'images' && <ImagesTab role={admin.role} />}
          {tab === 'prompts' && <PromptsTab role={admin.role} />}
          {tab === 'themes' && <ThemesTab role={admin.role} />}
          {tab === 'flags' && <FlagsTab role={admin.role} />}
          {tab === 'landing' && <LandingTab role={admin.role} />}
          {tab === 'admins' && <AdminsTab me={admin} />}
          {tab === 'access' && <AccessTab role={admin.role} />}
          {tab === 'security' && <SecurityTab role={admin.role} />}
          {tab === 'storage' && <BackupsTab role={admin.role} />}
          {tab === 'evals' && <EvalsTab role={admin.role} />}
          {tab === 'diagnostics' && <LogsTab />}
          {tab === 'settings' && <SettingsTab role={admin.role} />}
          {tab === 'account' && <MyAccountTab admin={admin} />}
        </main>
      </div>

      {/* Ctrl+K Searchable Command Palette */}
      {cmdOpen && (
        <Dialog title="Jump to page" onClose={() => setCmdOpen(false)} width={420}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <Input
              autoFocus
              value={cmdQ}
              onChange={(e) => setCmdQ(e.target.value)}
              placeholder="Type a page name…"
              aria-label="Search pages"
            />
            <div style={{ maxHeight: 280, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 2 }}>
              {cmdMatches.map((it) => {
                const Icon = it.icon
                return (
                  <button
                    key={it.id}
                    type="button"
                    onClick={() => {
                      navigate(it.id)
                      setCmdOpen(false)
                    }}
                    className="ops-nav-item"
                  >
                    <Icon size={15} strokeWidth={1.65} style={{ color: 'var(--ops-gray-5)' }} />
                    <span style={{ flex: 1 }}>{it.label}</span>
                    <span style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{it.group}</span>
                  </button>
                )
              })}
              {cmdMatches.length === 0 && (
                <div style={{ padding: '12px 10px', fontSize: 13, color: 'var(--ops-gray-5)' }}>No matching pages.</div>
              )}
            </div>
          </div>
        </Dialog>
      )}

      {/* `?` Keyboard Shortcut Sheet */}
      {helpOpen && (
        <Dialog title="Keyboard shortcuts" onClose={() => setHelpOpen(false)} width={380}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 13 }}>
            {[
              ['Ctrl+K', 'Open page switcher'],
              ['?', 'Toggle shortcut sheet'],
              ['/', 'Focus table filter'],
              ['j / k', 'Move table selection'],
              ['Enter', 'Open selected row drawer'],
              ['Esc', 'Close dialog, menu, or drawer'],
            ].map(([k, desc]) => (
              <div key={k} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '5px 0', borderBottom: '1px solid var(--ops-gray-3)' }}>
                <span style={{ color: 'var(--ops-gray-6)' }}>{desc}</span>
                <code className="ops-mono" style={{ fontSize: 12, padding: '2px 6px', borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-0)' }}>{k}</code>
              </div>
            ))}
          </div>
        </Dialog>
      )}

      {/* Step-up Re-authentication Dialog */}
      {stepUpOpen && (
        <Dialog title="Verify step-up" onClose={() => setStepUpOpen(false)} width={400}>
          <form onSubmit={submitStepUp} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <p style={{ margin: 0, fontSize: 13, color: 'var(--ops-gray-5)' }}>
              Enter your password and a 6-digit code to authorize sensitive actions for 5 minutes.
            </p>
            {suErr && (
              <div style={{ padding: '8px 10px', borderRadius: 4, border: '1px solid var(--ops-err-border)', background: 'var(--ops-err-tint)', color: 'var(--ops-err)', fontSize: 13 }}>
                {suErr}
              </div>
            )}
            <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 13 }}>
              <span>Password</span>
              <Input required autoFocus type="password" autoComplete="current-password" value={suPw} onChange={(e) => setSuPw(e.target.value)} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 13 }}>
              <span>6-digit code or backup code</span>
              <Input required autoComplete="one-time-code" value={suTotp} onChange={(e) => setSuTotp(e.target.value)} className="ops-mono" />
            </label>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
              <Button variant="secondary" onClick={() => setStepUpOpen(false)}>Cancel</Button>
              <Button type="submit" variant="primary">Verify</Button>
            </div>
          </form>
        </Dialog>
      )}
    </div>
  )
}

function MenuBtn({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        display: 'block',
        width: '100%',
        textAlign: 'left',
        padding: '6px 10px',
        borderRadius: 4,
        border: 0,
        background: 'transparent',
        fontSize: 13,
        color: 'var(--ops-gray-7)',
        cursor: 'pointer',
      }}
      onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--ops-gray-2)' }}
      onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent' }}
    >
      {children}
    </button>
  )
}

export default function AdminConsole(props: {
  admin: AdminUser
  onLoggedOut: () => void
  onRefreshAdmin: () => void
}) {
  return (
    <ToastProvider>
      <AdminShellInner {...props} />
    </ToastProvider>
  )
}
