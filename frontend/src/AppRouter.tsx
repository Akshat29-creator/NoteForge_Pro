import { Suspense, lazy, useCallback, useEffect, useState } from 'react'
import { OnboardingWizard } from './components/OnboardingWizard'
import { AdminPortal } from './admin/AdminPortal'
import { AccountPage } from './pages/AccountPage'
import { AuthPage } from './pages/AuthPage'
import {
  type AuthStatus,
  type AuthUser,
  fetchAuthStatus,
  navigate,
  setCsrfToken,
  usePathname,
} from './utils/authClient'

// Code-split heavy studio bundle & landing bundle separately for fast first paint
const StudioApp = lazy(() => import('./App'))
const LandingPage = lazy(() => import('./landing/LandingPage'))
const AboutPage = lazy(() => import('./landing/AboutPage'))

export function AppRouter() {
  const pathname = usePathname()
  const [status, setStatus] = useState<AuthStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [wizardOpen, setWizardOpen] = useState(false)
  const [wizardCodes, setWizardCodes] = useState<string[] | null>(null)

  const refreshStatus = useCallback(async () => {
    try {
      const s = await fetchAuthStatus()
      setStatus(s)
    } catch {
      setStatus(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const savedUiTheme = localStorage.getItem('nf_ui_theme') || 'light'
    const resolvedTheme =
      savedUiTheme === 'system'
        ? window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
        : savedUiTheme
    document.documentElement.dataset.theme = resolvedTheme
    document.documentElement.dataset.uiTheme = resolvedTheme
    void refreshStatus()
  }, [refreshStatus])

  // Redirect to /login on any mid-session 401
  useEffect(() => {
    const onUnauth = () => {
      setCsrfToken(null)
      setStatus((prev) => (prev ? { ...prev, authenticated: false, user: null, csrf_token: null } : prev))
      if (window.location.pathname.startsWith('/app')) {
        navigate('/login', true)
      }
    }
    window.addEventListener('nf:unauthorized', onUnauth)
    return () => window.removeEventListener('nf:unauthorized', onUnauth)
  }, [])

  // Route guards (user routes only — /admin* has its own completely separate auth guard!)
  useEffect(() => {
    if (loading || !status) return
    if (pathname.startsWith('/admin')) return
    const isProtected = pathname.startsWith('/app')
    if (isProtected && !status.authenticated) {
      navigate('/login', true)
    } else if ((pathname === '/login' || pathname === '/signup') && status.authenticated) {
      navigate('/app', true)
    }
  }, [pathname, loading, status])

  const handleAuthSuccess = ({
    user,
    recoveryCodes,
  }: {
    user: AuthUser
    recoveryCodes?: string[]
    isFirstAdmin?: boolean
  }) => {
    setStatus((prev) =>
      prev
        ? { ...prev, needs_setup: false, has_users: true, authenticated: true, user }
        : {
            needs_setup: false,
            has_users: true,
            guest_mode_enabled: false,
            registration_enabled: true,
            allow_lan: false,
            lan_urls: [],
            authenticated: true,
            user,
            csrf_token: null,
          },
    )
    if (recoveryCodes && recoveryCodes.length > 0) {
      setWizardCodes(recoveryCodes)
      setWizardOpen(true)
    } else if (!user.onboarding_done && !user.is_guest) {
      setWizardCodes(null)
      setWizardOpen(true)
    }
    navigate('/app')
  }

  const handleLoggedOut = () => {
    setCsrfToken(null)
    setWizardOpen(false)
    setWizardCodes(null)
    void refreshStatus()
    navigate('/login', true)
  }

  const user = status?.user ?? null
  const isAdminRoute = pathname.startsWith('/admin')
  const isPublicLanding = pathname === '/' || pathname === '/about'

  if (isAdminRoute) {
    return <AdminPortal pathname={pathname} />
  }

  if (loading && !isPublicLanding) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--nf-bg)', color: 'var(--nf-muted)' }}>
        <span className="text-[13.5px]">Loading NoteForge Pro…</span>
      </div>
    )
  }

  let view: React.ReactNode
  if (pathname === '/about') {
    view = <AboutPage />
  } else if (pathname === '/signup') {
    view = <AuthPage mode="signup" status={status} onAuthSuccess={handleAuthSuccess} />
  } else if (pathname === '/login') {
    view = <AuthPage mode="login" status={status} onAuthSuccess={handleAuthSuccess} />
  } else if (pathname === '/app/account' && user) {
    view = (
      <AccountPage
        user={user}
        onUserUpdated={(u) => setStatus((prev) => (prev ? { ...prev, user: u } : prev))}
        onLoggedOut={handleLoggedOut}
        onOpenOnboarding={(codes) => {
          setWizardCodes(codes ?? null)
          setWizardOpen(true)
        }}
      />
    )
  } else if (pathname.startsWith('/app') && user) {
    view = (
      <StudioApp
        authUser={user}
        onLogout={async () => {
          await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {})
          handleLoggedOut()
        }}
        onOpenOnboarding={() => {
          setWizardCodes(null)
          setWizardOpen(true)
        }}
      />
    )
  } else {
    view = <LandingPage status={status} />
  }

  return (
    <div key={pathname} className="nf-route-fade">
      <Suspense
        fallback={
          <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--nf-bg)', color: 'var(--nf-muted)' }}>
            <span className="text-[13.5px]">Loading…</span>
          </div>
        }
      >
        {view}
      </Suspense>
      {wizardOpen && user && (
        <OnboardingWizard
          user={user}
          recoveryCodes={wizardCodes}
          onComplete={({ defaultTheme }) => {
            setWizardOpen(false)
            setWizardCodes(null)
            setStatus((prev) =>
              prev && prev.user
                ? { ...prev, user: { ...prev.user, onboarding_done: true, default_theme: defaultTheme } }
                : prev,
            )
          }}
          onClose={() => {
            setWizardOpen(false)
            setWizardCodes(null)
          }}
        />
      )}
    </div>
  )
}
