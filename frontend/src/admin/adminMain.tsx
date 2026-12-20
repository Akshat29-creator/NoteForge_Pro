/** Standalone entrypoint for the protected Admin Console bundle (`dist-admin/`). */

import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import '@fontsource/jetbrains-mono/700.css'
import '../index.css'
import '../ui/tokens.css'

import { StrictMode, useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import AdminConsole from './AdminConsole'
import { type AdminUser, fetchAdminStatus, setAdminCsrf } from './adminClient'

function AdminBoot() {
  const [admin, setAdmin] = useState<AdminUser | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      const s = await fetchAdminStatus()
      if (!s.authenticated || !s.admin) {
        window.location.replace('/admin/login')
        return
      }
      setAdmin(s.admin)
    } catch {
      window.location.replace('/admin/login')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
    const onUnauth = () => {
      setAdminCsrf(null)
      window.location.replace('/admin/login')
    }
    window.addEventListener('nf:admin-unauthorized', onUnauth)
    return () => window.removeEventListener('nf:admin-unauthorized', onUnauth)
  }, [refresh])

  if (loading || !admin) {
    return (
      <div className="ops-root" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--ops-gray-5)', fontSize: 13 }}>
        Checking session…
      </div>
    )
  }

  return (
    <AdminConsole
      admin={admin}
      onLoggedOut={() => {
        setAdminCsrf(null)
        window.location.assign('/admin/login')
      }}
      onRefreshAdmin={() => void refresh()}
    />
  )
}

createRoot(document.getElementById('admin-root')!).render(
  <StrictMode>
    <AdminBoot />
  </StrictMode>,
)
