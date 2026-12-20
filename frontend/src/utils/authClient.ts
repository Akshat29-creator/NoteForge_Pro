/** Shared auth state, CSRF-protected fetch interceptor, and lightweight History API routing. */

import { useEffect, useState } from 'react'

export interface AuthUser {
  id: string
  username: string
  email: string | null
  display_name: string
  avatar: string
  role: 'admin' | 'user'
  is_guest: boolean
  disabled: boolean
  storage_quota_bytes: number
  disk_bytes_used: number
  gpu_seconds: number
  onboarding_done: boolean
  default_model: string | null
  default_theme: string | null
  created_at: string
  last_login_at: string | null
}

export interface AuthStatus {
  needs_setup: boolean
  has_users: boolean
  guest_mode_enabled: boolean
  registration_enabled: boolean
  allow_lan: boolean
  lan_urls: string[]
  authenticated: boolean
  user: AuthUser | null
  csrf_token: string | null
  hash_algo?: string
}

const MUTATION_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

let _csrfToken = ''
let _fetchInstalled = false

export function setCsrfToken(tok: string | null | undefined): void {
  _csrfToken = tok || ''
}

export function getCsrfToken(): string {
  return _csrfToken
}

export function installAuthFetch(): void {
  if (_fetchInstalled || typeof window === 'undefined') return
  _fetchInstalled = true
  const origFetch = window.fetch.bind(window)
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const rawUrl = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
    const isLocalApi =
      rawUrl.startsWith('/api/') ||
      rawUrl.startsWith(`${window.location.origin}/api/`)

    if (!isLocalApi) {
      return origFetch(input, init)
    }

    const method = (init?.method || (input instanceof Request ? input.method : 'GET')).toUpperCase()
    const headers = new Headers(init?.headers || (input instanceof Request ? input.headers : undefined))
    if (MUTATION_METHODS.has(method) && _csrfToken && !headers.has('X-CSRF-Token')) {
      headers.set('X-CSRF-Token', _csrfToken)
    }

    const resp = await origFetch(input, {
      ...init,
      credentials: 'same-origin',
      headers,
    })

    if (
      resp.status === 401 &&
      !rawUrl.includes('/api/auth/login') &&
      !rawUrl.includes('/api/auth/signup') &&
      !rawUrl.includes('/api/auth/recover') &&
      !rawUrl.includes('/api/auth/status')
    ) {
      window.dispatchEvent(new CustomEvent('nf:unauthorized'))
    }
    return resp
  }
}

export async function fetchAuthStatus(): Promise<AuthStatus> {
  const res = await fetch('/api/auth/status', { credentials: 'same-origin' })
  if (!res.ok) throw new Error(`Auth status failed (${res.status})`)
  const data = (await res.json()) as AuthStatus
  setCsrfToken(data.csrf_token)
  return data
}

export function navigate(path: string, replace = false): void {
  if (typeof window === 'undefined') return
  if (window.location.pathname === path) return
  if (replace) {
    window.history.replaceState({}, '', path)
  } else {
    window.history.pushState({}, '', path)
  }
  window.dispatchEvent(new PopStateEvent('popstate'))
  window.scrollTo({ top: 0, behavior: 'auto' })
}

export function usePathname(): string {
  const [pathname, setPathname] = useState(() =>
    typeof window !== 'undefined' ? window.location.pathname : '/',
  )
  useEffect(() => {
    const onPop = () => setPathname(window.location.pathname)
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])
  return pathname
}

export function formatBytes(bytes: number): string {
  if (!bytes || bytes < 1024) return `${Math.max(0, Math.round(bytes || 0))} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let v = bytes / 1024
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(v >= 10 ? 1 : 2)} ${units[i]}`
}
