/** Public Admin entrance shell (`/admin/login`, `/admin/setup`, `/admin/accept-invite`).
 *  Never imports AdminConsole. */

import '../ui/tokens.css'
import { useEffect, useState } from 'react'
import { AdminAuthPage } from './AdminAuthPage'
import { fetchAdminStatus } from './adminClient'

export function AdminPortal({ pathname }: { pathname: string }) {
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    try {
      const t = localStorage.getItem('ops_theme')
      if (t === 'light' || t === 'dark') document.documentElement.setAttribute('data-ops-theme', t)
      else document.documentElement.removeAttribute('data-ops-theme')
    } catch {}
    const link = document.querySelector<HTMLLinkElement>("link[rel='icon']")
    const prev = link?.getAttribute('href') || '/favicon.svg'
    if (link) link.setAttribute('href', '/admin-favicon.svg')
    const prevTitle = document.title
    document.title = 'Admin · NoteForge Pro'
    return () => {
      if (link) link.setAttribute('href', prev)
      document.title = prevTitle
    }
  }, [])

  useEffect(() => {
    if (pathname.startsWith('/admin/setup') || pathname.startsWith('/admin/accept-invite')) {
      setLoading(false)
      return
    }
    fetchAdminStatus()
      .then((s) => {
        if (s.authenticated) window.location.replace('/admin')
        else setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [pathname])

  if (loading) {
    return (
      <div className="ops-root" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--ops-gray-5)', fontSize: 13 }}>
        Loading…
      </div>
    )
  }

  if (pathname.startsWith('/admin/setup')) {
    return <AdminAuthPage mode="setup" onAuthenticated={() => window.location.assign('/admin')} />
  }
  if (pathname.startsWith('/admin/accept-invite')) {
    return <AdminAuthPage mode="accept-invite" onAuthenticated={() => window.location.assign('/admin/login')} />
  }
  return <AdminAuthPage mode="login" onAuthenticated={() => window.location.assign('/admin')} />
}
