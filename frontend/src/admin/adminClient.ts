/** Strictly isolated Admin Console API client (`/admin/api/*`, cookie `nf_admin` Path=/admin).
 *  ZERO shared tokens, cookies, or CSRF state with regular user auth (`authClient.ts`). */

let adminCsrf: string | null = null

export function setAdminCsrf(tok: string | null): void {
  adminCsrf = tok
}

export function getAdminCsrf(): string | null {
  return adminCsrf
}

export interface AdminUser {
  id: string
  username: string
  display_name: string
  role: 'owner' | 'admin' | 'support'
  status: 'pending' | 'active' | 'disabled'
  totp_enabled: boolean
  must_reset_password?: boolean
  session_id?: string
  step_up_valid?: boolean
  created_at?: string
  last_login_at?: string | null
}

export interface AdminAuthStatus {
  authenticated: boolean
  admin: AdminUser | null
  csrf_token: string | null
  step_up_valid: boolean
  has_admins: boolean
  is_loopback: boolean
  ip_allowed: boolean
  dual_control_enabled: boolean
  lockdown_active: boolean
}

export class StepUpRequiredError extends Error {
  constructor(msg = 'Step-up re-authentication (password + TOTP) required.') {
    super(msg)
    this.name = 'StepUpRequiredError'
  }
}

export async function adminFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || 'GET').toUpperCase()
  const headers = new Headers(init.headers || {})
  if (init.body && !headers.has('Content-Type') && !(init.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method) && adminCsrf) {
    headers.set('X-Admin-CSRF', adminCsrf)
  }
  const url = path.startsWith('/admin/api') ? path : `/admin/api${path.startsWith('/') ? '' : '/'}${path}`
  const res = await fetch(url, { ...init, headers, credentials: 'same-origin' })
  if (res.status === 401) {
    adminCsrf = null
    window.dispatchEvent(new CustomEvent('nf:admin-unauthorized'))
  }
  if (res.status === 403 && res.headers.get('X-Admin-StepUp-Required') === '1') {
    window.dispatchEvent(new CustomEvent('nf:admin-stepup-required'))
    throw new StepUpRequiredError()
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }))
    throw new Error(err.detail || `Request failed (${res.status})`)
  }
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) {
    return res.json()
  }
  return (await res.text()) as unknown as T
}

export async function fetchAdminStatus(): Promise<AdminAuthStatus> {
  const data = await adminFetch<AdminAuthStatus>('/auth/status')
  if (data.csrf_token) adminCsrf = data.csrf_token
  return data
}
