import React, { useMemo, useState } from 'react'
import {
  Copy,
  Library,
  LogOut,
  MoreHorizontal,
  PanelLeftClose,
  Pencil,
  Plus,
  Search,
  Settings,
  Shield,
  Trash2,
} from 'lucide-react'
import type { Project } from '../types'
import type { AuthUser } from '../utils/authClient'

interface SidebarProps {
  open: boolean
  projects: Project[]
  activeProjectId: string
  user?: AuthUser | null
  onToggle: () => void
  onNewProject: () => void
  onSelectProject: (id: string) => void
  onRenameProject: (id: string, newTitle: string) => void
  onDuplicateProject: (id: string) => void
  onDeleteProject: (id: string) => void
  onOpenLibrary: () => void
  onOpenSettings: () => void
  onOpenAccount?: () => void
  onOpenAdmin?: () => void
  onLogout?: () => void
}

function groupProjectsByDate(projects: Project[]) {
  const now = Date.now()
  const dayMs = 86_400_000
  const today: Project[] = []
  const week: Project[] = []
  const older: Project[] = []
  for (const p of projects) {
    const ts = Date.parse(p.updated_at || p.created_at || '') || now
    const diff = now - ts
    if (diff < dayMs) today.push(p)
    else if (diff < 7 * dayMs) week.push(p)
    else older.push(p)
  }
  return [
    { label: 'Today', items: today },
    { label: 'Last 7 days', items: week },
    { label: 'Older', items: older },
  ].filter((g) => g.items.length > 0)
}

export const Sidebar: React.FC<SidebarProps> = ({
  open,
  projects,
  activeProjectId,
  onToggle,
  onNewProject,
  onSelectProject,
  onRenameProject,
  onDuplicateProject,
  onDeleteProject,
  onOpenLibrary,
  onOpenSettings,
  user,
  onOpenAccount,
  onOpenAdmin,
  onLogout,
}) => {
  const [search, setSearch] = useState('')
  const [menuId, setMenuId] = useState<string | null>(null)
  const [renamingId, setRenamingId] = useState<string | null>(null)
  const [renameVal, setRenameVal] = useState('')

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return projects
    return projects.filter(
      (p) =>
        p.title.toLowerCase().includes(q) ||
        (p.cs_domain ?? '').toLowerCase().includes(q) ||
        (p.tags ?? []).some((t) => t.toLowerCase().includes(q)),
    )
  }, [projects, search])

  const groups = useMemo(() => groupProjectsByDate(filtered), [filtered])

  if (!open) return null

  return (
    <aside
      aria-label="Projects sidebar"
      className="w-[260px] shrink-0 h-full flex flex-col border-r nf-transition select-none"
      style={{
        background: 'var(--nf-surface-2)',
        borderColor: 'var(--nf-line)',
        color: 'var(--nf-ink)',
      }}
    >
      {/* Top brand + collapse */}
      <div className="px-3.5 pt-3.5 pb-2.5 flex items-center justify-between gap-2">
        <span className="nf-serif text-[17px] font-semibold tracking-tight truncate">
          NoteForge
        </span>
        <button
          onClick={onToggle}
          title="Collapse sidebar"
          className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
          style={{ color: 'var(--nf-muted)' }}
        >
          <PanelLeftClose className="w-4 h-4" />
        </button>
      </div>

      {/* New notes button */}
      <div className="px-3 pb-2.5">
        <button
          onClick={onNewProject}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-xl text-[13px] font-medium nf-transition hover:opacity-95"
          style={{
            background: 'var(--nf-surface)',
            border: '1px solid var(--nf-line)',
            color: 'var(--nf-ink)',
            boxShadow: 'var(--nf-shadow-sm)',
          }}
        >
          <Plus className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} />
          New notes
        </button>
      </div>

      {/* Search */}
      <div className="px-3 pb-2.5">
        <div
          className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg"
          style={{ background: 'var(--nf-bg)', border: '1px solid var(--nf-line)' }}
        >
          <Search className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--nf-muted)' }} />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search notes…"
            className="w-full bg-transparent text-[12.5px] focus:outline-none placeholder:opacity-60"
            style={{ color: 'var(--nf-ink)' }}
          />
        </div>
      </div>

      {/* Grouped projects list */}
      <div className="flex-1 overflow-y-auto px-2 pb-3 space-y-4">
        {groups.length === 0 ? (
          <div className="text-[12px] px-3 py-6 text-center" style={{ color: 'var(--nf-muted)' }}>
            No matching notes.
          </div>
        ) : (
          groups.map((g) => (
            <div key={g.label} className="space-y-0.5">
              <div
                className="px-2.5 pb-1 text-[10.5px] font-semibold uppercase tracking-wider"
                style={{ color: 'var(--nf-muted)' }}
              >
                {g.label}
              </div>
              {g.items.map((p) => {
                const active = p.id === activeProjectId
                const isRenaming = renamingId === p.id
                return (
                  <div
                    key={p.id}
                    className="group relative flex items-center rounded-lg nf-transition"
                    style={{
                      background: active ? 'var(--nf-surface)' : 'transparent',
                      border: active ? '1px solid var(--nf-line)' : '1px solid transparent',
                    }}
                  >
                    {isRenaming ? (
                      <input
                        autoFocus
                        value={renameVal}
                        onChange={(e) => setRenameVal(e.target.value)}
                        onBlur={() => {
                          if (renameVal.trim()) onRenameProject(p.id, renameVal.trim())
                          setRenamingId(null)
                        }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && renameVal.trim()) {
                            onRenameProject(p.id, renameVal.trim())
                            setRenamingId(null)
                          }
                          if (e.key === 'Escape') setRenamingId(null)
                        }}
                        className="w-full px-2.5 py-1.5 text-[12.5px] bg-transparent focus:outline-none"
                        style={{ color: 'var(--nf-ink)' }}
                      />
                    ) : (
                      <button
                        onClick={() => {
                          onSelectProject(p.id)
                          setMenuId(null)
                        }}
                        className="flex-1 min-w-0 text-left px-2.5 py-1.5"
                      >
                        <div className="text-[12.5px] font-medium truncate">{p.title}</div>
                        <div className="text-[10.5px] truncate" style={{ color: 'var(--nf-muted)' }}>
                          {p.page_count ? `${p.page_count}p` : p.word_count ? `${p.word_count}w` : 'Empty'}
                          {p.cs_domain && p.cs_domain !== 'general' ? ` · ${p.cs_domain.toUpperCase()}` : ''}
                        </div>
                      </button>
                    )}

                    {!isRenaming && (
                      <button
                        aria-label={`Project options for ${p.title}`}
                        onClick={(e) => {
                          e.stopPropagation()
                          setMenuId(menuId === p.id ? null : p.id)
                        }}
                        className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1.5 mr-1 rounded-md nf-transition"
                        style={{ color: 'var(--nf-muted)' }}
                      >
                        <MoreHorizontal className="w-3.5 h-3.5" />
                      </button>
                    )}

                    {menuId === p.id && (
                      <div
                        className="absolute right-1 top-full mt-1 z-40 w-36 rounded-xl py-1 text-[12px]"
                        style={{
                          background: 'var(--nf-surface)',
                          border: '1px solid var(--nf-line)',
                          boxShadow: 'var(--nf-shadow-md)',
                        }}
                        onMouseLeave={() => setMenuId(null)}
                      >
                        <button
                          onClick={() => {
                            setRenameVal(p.title)
                            setRenamingId(p.id)
                            setMenuId(null)
                          }}
                          className="w-full flex items-center gap-2 px-3 py-1.5 text-left hover:bg-black/5 dark:hover:bg-white/5"
                        >
                          <Pencil className="w-3.5 h-3.5" /> Rename
                        </button>
                        <button
                          onClick={() => {
                            onDuplicateProject(p.id)
                            setMenuId(null)
                          }}
                          className="w-full flex items-center gap-2 px-3 py-1.5 text-left hover:bg-black/5 dark:hover:bg-white/5"
                        >
                          <Copy className="w-3.5 h-3.5" /> Duplicate
                        </button>
                        <button
                          onClick={() => {
                            onDeleteProject(p.id)
                            setMenuId(null)
                          }}
                          className="w-full flex items-center gap-2 px-3 py-1.5 text-left text-rose-600 hover:bg-rose-500/10"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> Delete
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          ))
        )}
      </div>

      {/* Footer links: Library, Settings, Account, Admin (role only), Sign out */}
      <div
        className="p-2.5 space-y-1 border-t"
        style={{ borderColor: 'var(--nf-line)' }}
      >
        <button
          onClick={onOpenLibrary}
          className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[12.5px] font-medium hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
          style={{ color: 'var(--nf-ink)' }}
        >
          <Library className="w-4 h-4" style={{ color: 'var(--nf-muted)' }} />
          Library &amp; Master Book
        </button>
        <button
          onClick={onOpenSettings}
          className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[12.5px] font-medium hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
          style={{ color: 'var(--nf-ink)' }}
        >
          <Settings className="w-4 h-4" style={{ color: 'var(--nf-muted)' }} />
          Settings
        </button>
        {user?.role === 'admin' && onOpenAdmin && (
          <button
            onClick={onOpenAdmin}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[12.5px] font-medium hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
            style={{ color: 'var(--nf-ink)' }}
          >
            <Shield className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} />
            Admin Console
          </button>
        )}
        {user && (
          <div
            className="mt-1 pt-1.5 flex items-center justify-between gap-2 border-t"
            style={{ borderColor: 'var(--nf-line)' }}
          >
            <button
              onClick={onOpenAccount}
              className="flex items-center gap-2 min-w-0 flex-1 px-1.5 py-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition text-left"
              title="Account & privacy settings"
            >
              {user.avatar?.startsWith('data:image/') ? (
                <img src={user.avatar} alt="" className="w-6 h-6 rounded-full object-cover shrink-0" />
              ) : (
                <span
                  className="w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-semibold text-white shrink-0"
                  style={{ background: user.avatar || 'var(--nf-accent)' }}
                >
                  {(user.display_name || user.username).slice(0, 1).toUpperCase()}
                </span>
              )}
              <span className="truncate text-[12px] font-medium" style={{ color: 'var(--nf-ink)' }}>
                {user.display_name || user.username}
              </span>
            </button>
            {onLogout && (
              <button
                onClick={onLogout}
                aria-label="Sign out"
                title="Sign out"
                className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 nf-transition"
                style={{ color: 'var(--nf-muted)' }}
              >
                <LogOut className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        )}
      </div>
    </aside>
  )
}
