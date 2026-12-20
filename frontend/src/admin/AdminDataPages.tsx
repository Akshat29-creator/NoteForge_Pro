/** Dense operational table pages: Users, Queue, Jobs, Models, Admins, Security/Audit.
 *  Uses shared DataTable, right-side Drawer, RowActionMenu, CopyId, ConfirmDangerDialog & DangerZone. */

import { useCallback, useEffect, useState } from 'react'
import { type AdminUser, adminFetch } from './adminClient'
import {
  Button,
  ConfirmDangerDialog,
  CopyId,
  DangerRow,
  DangerZone,
  DataTable,
  Dialog,
  Drawer,
  Input,
  PageHeader,
  RelativeTime,
  RowActionMenu,
  Select,
  StateBadge,
  type TableColumn,
  fmtBytes,
  useToast,
} from '../ui/primitives'

/* ==================== 1. USERS ==================== */
export function UsersTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const canWrite = role !== 'support'
  const [users, setUsers] = useState<any[]>([])
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState('all')
  const [selected, setSelected] = useState<string[]>([])
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ username: '', display_name: '', email: '', password: '', storage_quota_mb: 2048 })
  const [codes, setCodes] = useState<string[] | null>(null)
  const [activeUser, setActiveUser] = useState<any>(null)
  const [usage, setUsage] = useState<any>(null)
  const [delTarget, setDelTarget] = useState<any>(null)

  const load = useCallback(() => {
    adminFetch<any[]>(`/users?q=${encodeURIComponent(q)}&status=${filter}`)
      .then(setUsers)
      .catch((e) => toast.push(e.message, 'err'))
  }, [q, filter, toast])

  useEffect(() => { load() }, [load])

  const openDrawer = useCallback((u: any) => {
    setActiveUser(u)
    setUsage(null)
    adminFetch(`/users/${u.id}/usage`).then(setUsage).catch(() => {})
  }, [])

  const bulk = async (action: string) => {
    try {
      await adminFetch('/users/bulk', { method: 'POST', body: JSON.stringify({ user_ids: selected, action }) })
      setSelected([])
      toast.push(`Updated ${selected.length} users.`, 'ok')
      load()
    } catch (err: any) {
      toast.push(err.message, 'err')
    }
  }

  const columns: TableColumn<any>[] = [
    {
      id: 'id',
      header: 'ID',
      defaultHidden: true,
      sortValue: (u) => u.id,
      csvValue: (u) => u.id,
      render: (u) => <CopyId value={u.id} maxLen={10} />,
    },
    {
      id: 'user',
      header: 'User',
      sortValue: (u) => u.display_name || u.username,
      csvValue: (u) => `${u.display_name} (@${u.username})`,
      render: (u) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          <span style={{ fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 220 }}>
            {u.display_name || u.username}
          </span>
          <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>@{u.username}</span>
        </div>
      ),
    },
    {
      id: 'status',
      header: 'State',
      sortValue: (u) => (u.disabled ? 'Disabled' : 'Active'),
      csvValue: (u) => (u.disabled ? 'Disabled' : 'Active'),
      render: (u) => <StateBadge label={u.disabled ? 'Disabled' : u.is_guest ? 'Guest' : 'Active'} tone={u.disabled ? 'err' : 'ok'} />,
    },
    {
      id: 'disk',
      header: 'Disk / quota',
      align: 'right',
      sortValue: (u) => u.disk_bytes_used || 0,
      csvValue: (u) => `${fmtBytes(u.disk_bytes_used)} / ${fmtBytes(u.storage_quota_bytes)}`,
      render: (u) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{fmtBytes(u.disk_bytes_used)} / {fmtBytes(u.storage_quota_bytes)}</span>,
    },
    {
      id: 'projects',
      header: 'Projects',
      align: 'right',
      sortValue: (u) => u.project_count || 0,
      csvValue: (u) => u.project_count || 0,
      render: (u) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{u.project_count}</span>,
    },
    {
      id: 'jobs',
      header: 'Jobs',
      align: 'right',
      sortValue: (u) => u.job_count || 0,
      csvValue: (u) => u.job_count || 0,
      render: (u) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{u.job_count}</span>,
    },
    {
      id: 'gpu',
      header: 'GPU s',
      align: 'right',
      sortValue: (u) => u.gpu_seconds || 0,
      csvValue: (u) => u.gpu_seconds || 0,
      render: (u) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{u.gpu_seconds} s</span>,
    },
    {
      id: 'last_login',
      header: 'Last login',
      sortValue: (u) => u.last_login_at || '',
      csvValue: (u) => u.last_login_at || 'Never',
      render: (u) => <RelativeTime iso={u.last_login_at} />,
    },
    {
      id: 'actions',
      header: '',
      align: 'right',
      render: (u) =>
        canWrite ? (
          <RowActionMenu
            label={`Actions for @${u.username}`}
            actions={[
              { label: 'View details', onClick: () => openDrawer(u) },
              {
                label: 'Regenerate recovery codes',
                onClick: async () => {
                  try {
                    const r = await adminFetch(`/users/${u.id}/recovery-codes`, { method: 'POST' })
                    setCodes(r.recovery_codes)
                  } catch (e: any) { toast.push(e.message, 'err') }
                },
              },
              {
                label: u.disabled ? 'Enable user' : 'Disable user',
                onClick: async () => {
                  try {
                    await adminFetch(`/users/${u.id}/${u.disabled ? 'enable' : 'disable'}`, { method: 'POST' })
                    toast.push(`${u.disabled ? 'Enabled' : 'Disabled'} @${u.username}.`, 'ok')
                    load()
                  } catch (e: any) { toast.push(e.message, 'err') }
                },
              },
              {
                label: 'Force sign-out',
                onClick: async () => {
                  try {
                    await adminFetch(`/users/${u.id}/force-logout`, { method: 'POST' })
                    toast.push(`Signed out @${u.username}.`, 'ok')
                    load()
                  } catch (e: any) { toast.push(e.message, 'err') }
                },
              },
              { label: 'Delete user', danger: true, onClick: () => setDelTarget(u) },
            ]}
          />
        ) : null,
    },
  ]

  return (
    <div>
      <PageHeader
        breadcrumb={['Operate', 'Users']}
        title="Users"
        actions={canWrite ? <Button variant="primary" onClick={() => setShowCreate(true)}>Create user</Button> : undefined}
      />

      <DataTable
        tableId="users"
        rows={users}
        rowKey={(u) => u.id}
        columns={columns}
        emptyMessage="No users match the current filter."
        searchPlaceholder="Filter username or name (/)"
        searchValue={q}
        onSearchChange={setQ}
        filterSlot={
          <Select value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: 130 }} aria-label="Filter by state">
            <option value="all">All states</option>
            <option value="active">Active</option>
            <option value="disabled">Disabled</option>
            <option value="guest">Guests</option>
          </Select>
        }
        savedFilters={[
          { id: 'all', label: 'All', active: filter === 'all', apply: () => setFilter('all') },
          { id: 'disabled', label: 'Disabled', active: filter === 'disabled', apply: () => setFilter('disabled') },
          { id: 'guests', label: 'Guests', active: filter === 'guest', apply: () => setFilter('guest') },
        ]}
        selectable={canWrite}
        selectedIds={selected}
        onSelectionChange={setSelected}
        bulkActions={
          <>
            <Button size="sm" onClick={() => bulk('disable')}>Disable</Button>
            <Button size="sm" onClick={() => bulk('enable')}>Enable</Button>
            <Button size="sm" onClick={() => bulk('force_logout')}>Sign out</Button>
          </>
        }
        onRowOpen={openDrawer}
        csvFilename="users.csv"
      />

      {activeUser && (
        <Drawer
          title={activeUser.display_name || activeUser.username}
          subtitle={`@${activeUser.username} · ${activeUser.id}`}
          onClose={() => setActiveUser(null)}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, fontSize: 13 }}>
              <DetailKV label="State" value={<StateBadge label={activeUser.disabled ? 'Disabled' : 'Active'} tone={activeUser.disabled ? 'err' : 'ok'} />} />
              <DetailKV label="Sessions" value={<span className="ops-mono">{activeUser.session_count}</span>} />
              <DetailKV label="Disk used" value={<span className="ops-mono">{fmtBytes(activeUser.disk_bytes_used)}</span>} />
              <DetailKV label="GPU seconds" value={<span className="ops-mono">{activeUser.gpu_seconds} s</span>} />
            </div>

            {canWrite && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault()
                  const fd = new FormData(e.currentTarget)
                  try {
                    await adminFetch(`/users/${activeUser.id}/quotas`, {
                      method: 'PUT',
                      body: JSON.stringify({
                        storage_quota_mb: Number(fd.get('storage_quota_mb')),
                        jobs_per_day: Number(fd.get('jobs_per_day')),
                        gpu_seconds_per_day: Number(fd.get('gpu_seconds_per_day')),
                        max_pages: Number(fd.get('max_pages')),
                        max_upload_mb: Number(fd.get('max_upload_mb')),
                      }),
                    })
                    toast.push('Quotas updated.', 'ok')
                    load()
                  } catch (err: any) { toast.push(err.message, 'err') }
                }}
                style={{ borderTop: '1px solid var(--ops-gray-3)', paddingTop: 14, display: 'flex', flexDirection: 'column', gap: 10 }}
              >
                <div style={{ fontSize: 14, fontWeight: 600 }}>Quotas</div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                  <label style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Storage (MB)<Input name="storage_quota_mb" type="number" defaultValue={Math.round(activeUser.storage_quota_bytes / (1024 * 1024))} style={{ marginTop: 4 }} /></label>
                  <label style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Jobs / day<Input name="jobs_per_day" type="number" defaultValue={activeUser.quotas?.jobs_per_day ?? 100} style={{ marginTop: 4 }} /></label>
                  <label style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>GPU s / day<Input name="gpu_seconds_per_day" type="number" defaultValue={activeUser.quotas?.gpu_seconds_per_day ?? 3600} style={{ marginTop: 4 }} /></label>
                  <label style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Max pages<Input name="max_pages" type="number" defaultValue={activeUser.quotas?.max_pages ?? 60} style={{ marginTop: 4 }} /></label>
                  <label style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Max upload (MB)<Input name="max_upload_mb" type="number" defaultValue={activeUser.quotas?.max_upload_mb ?? 50} style={{ marginTop: 4 }} /></label>
                </div>
                <div>
                  <Button type="submit" variant="primary" size="sm">Save quotas</Button>
                </div>
              </form>
            )}

            <div style={{ borderTop: '1px solid var(--ops-gray-3)', paddingTop: 14 }}>
              <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>Recent jobs</div>
              {!usage ? (
                <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Loading usage…</div>
              ) : (usage.recent_jobs || []).length === 0 ? (
                <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>No jobs for this user.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  {usage.recent_jobs.slice(0, 12).map((j: any) => (
                    <div key={j.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 12, padding: '4px 0', borderBottom: '1px solid var(--ops-gray-3)' }}>
                      <span className="ops-mono">{j.job_type || 'job'}</span>
                      <StateBadge label={j.status} tone={j.status === 'error' ? 'err' : j.status === 'done' ? 'ok' : 'muted'} />
                    </div>
                  ))}
                </div>
              )}
            </div>

            {canWrite && (
              <DangerZone>
                <DangerRow
                  title="Delete user"
                  description="Deleting a user removes their notes and files. This cannot be undone."
                  actionLabel="Delete user"
                  onAction={() => setDelTarget(activeUser)}
                />
              </DangerZone>
            )}
          </div>
        </Drawer>
      )}

      {showCreate && (
        <Dialog title="Create user" onClose={() => setShowCreate(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault()
              try {
                const r = await adminFetch('/users', { method: 'POST', body: JSON.stringify(form) })
                setCodes(r.recovery_codes)
                setShowCreate(false)
                setForm({ username: '', display_name: '', email: '', password: '', storage_quota_mb: 2048 })
                toast.push(`Created @${r.username}.`, 'ok')
                load()
              } catch (err: any) { toast.push(err.message, 'err') }
            }}
            style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
          >
            <label style={{ fontSize: 13 }}>Username<Input required value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} style={{ marginTop: 4 }} /></label>
            <label style={{ fontSize: 13 }}>Display name<Input value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} style={{ marginTop: 4 }} /></label>
            <label style={{ fontSize: 13 }}>Email (optional identifier)<Input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} style={{ marginTop: 4 }} /></label>
            <label style={{ fontSize: 13 }}>Password<Input required type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} style={{ marginTop: 4 }} /></label>
            <label style={{ fontSize: 13 }}>Storage quota (MB)<Input type="number" min={64} value={form.storage_quota_mb} onChange={(e) => setForm({ ...form, storage_quota_mb: Number(e.target.value) })} style={{ marginTop: 4 }} /></label>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
              <Button variant="secondary" onClick={() => setShowCreate(false)}>Cancel</Button>
              <Button type="submit" variant="primary">Create user</Button>
            </div>
          </form>
        </Dialog>
      )}

      {delTarget && (
        <ConfirmDangerDialog
          title={`Delete @${delTarget.username}`}
          impact={`Deletes @${delTarget.username}, ${delTarget.project_count} projects, and ${fmtBytes(delTarget.disk_bytes_used)} of files. This cannot be undone.`}
          confirmPhrase={delTarget.username}
          confirmLabel="Delete user"
          onClose={() => setDelTarget(null)}
          onConfirm={async () => {
            try {
              const r = await adminFetch(`/users/${delTarget.id}/delete`, { method: 'POST', body: JSON.stringify({ confirm_username: delTarget.username }) })
              setActiveUser(null)
              toast.push(`Deleted @${delTarget.username} (${r.receipt_id}).`, 'ok')
              load()
            } catch (err: any) { toast.push(err.message, 'err') }
          }}
        />
      )}

      {codes && (
        <Dialog title="One-time recovery codes" onClose={() => setCodes(null)}>
          <p style={{ margin: '0 0 10px 0', fontSize: 13, color: 'var(--ops-gray-5)' }}>Shown once. Store offline.</p>
          <div className="ops-mono" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, padding: 12, borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-0)', fontSize: 13 }}>
            {codes.map((c) => <div key={c}>{c}</div>)}
          </div>
        </Dialog>
      )}
    </div>
  )
}

/* ==================== 2. QUEUE ==================== */
export function QueueTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const load = useCallback(() => { adminFetch('/gpu').then(setData).catch(() => {}) }, [])
  useEffect(() => { load(); const id = window.setInterval(load, 3000); return () => window.clearInterval(id) }, [load])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading queue…</div>
  const canEdit = role !== 'support'

  const columns: TableColumn<any>[] = [
    { id: 'id', header: 'Job ID', sortValue: (r) => r.job_id, csvValue: (r) => r.job_id, render: (r) => <CopyId value={r.job_id} maxLen={12} /> },
    { id: 'user', header: 'User', sortValue: (r) => r.user_display_name, csvValue: (r) => r.user_display_name, render: (r) => r.user_display_name },
    { id: 'type', header: 'Type', sortValue: (r) => r.job_type, csvValue: (r) => r.job_type, render: (r) => <span className="ops-mono" style={{ fontSize: 12 }}>{r.job_type}</span> },
    { id: 'state', header: 'State', sortValue: (r) => r.state, csvValue: (r) => r.state, render: (r) => <StateBadge label={r.state} tone={r.state === 'running' ? 'ok' : 'muted'} /> },
    { id: 'wait', header: 'Wait', align: 'right', sortValue: (r) => r.wait_s || 0, csvValue: (r) => r.wait_s || 0, render: (r) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{r.wait_s} s</span> },
    { id: 'handoff', header: 'Hand-off', sortValue: (r) => r.handoff_state || '', csvValue: (r) => r.handoff_state || '', render: (r) => <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{r.handoff_state || '—'}</span> },
    {
      id: 'act',
      header: '',
      align: 'right',
      render: (r) => canEdit ? <Button variant="danger" size="sm" onClick={async () => { await adminFetch(`/gpu/jobs/${r.job_id}/cancel`, { method: 'POST' }); toast.push('Job cancelled.', 'ok'); load() }}>Cancel</Button> : null,
    },
  ]

  return (
    <div>
      <PageHeader
        breadcrumb={['Operate', 'Queue']}
        title="Queue"
        description={`Order: Q&A > edits > generation > images. Safety margin ${data.vram_safety_mb} MB, timeout ${data.timeout_s} s, limit ${data.per_user_limit} per user.`}
        actions={
          canEdit ? (
            <Button
              variant={data.paused ? 'primary' : 'secondary'}
              onClick={async () => {
                await adminFetch(data.paused ? '/gpu/resume' : '/gpu/pause', { method: 'POST' })
                toast.push(data.paused ? 'Queue resumed.' : 'Queue paused.', 'ok')
                load()
              }}
            >
              {data.paused ? 'Resume queue' : 'Pause queue'}
            </Button>
          ) : undefined
        }
      />

      <DataTable
        tableId="queue"
        rows={data.items || []}
        rowKey={(r) => r.job_id}
        columns={columns}
        emptyMessage="Queue is idle. Active jobs appear here while waiting for the GPU."
        csvFilename="queue.csv"
      />
    </div>
  )
}

/* ==================== 3. JOBS ==================== */
export function JobsTab() {
  const [data, setData] = useState<any>(null)
  const [status, setStatus] = useState('all')
  const [q, setQ] = useState('')
  const [activeJob, setActiveJob] = useState<any>(null)

  useEffect(() => {
    adminFetch(`/jobs?status=${status}&limit=300`).then(setData).catch(() => {})
  }, [status])

  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading jobs…</div>
  const filtered = (data.items || []).filter((j: any) =>
    !q.trim() || [j.id, j.user_display_name, j.current_stage, j.error].some((v) => String(v || '').toLowerCase().includes(q.toLowerCase())),
  )

  const columns: TableColumn<any>[] = [
    { id: 'id', header: 'ID', sortValue: (j) => j.id, csvValue: (j) => j.id, render: (j) => <CopyId value={j.id} maxLen={12} /> },
    { id: 'time', header: 'Time', sortValue: (j) => j.created_at || '', csvValue: (j) => j.created_at || '', render: (j) => <RelativeTime iso={j.created_at} /> },
    { id: 'user', header: 'User', sortValue: (j) => j.user_display_name || '', csvValue: (j) => j.user_display_name || '', render: (j) => <span style={{ maxWidth: 180, display: 'inline-block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', verticalAlign: 'bottom' }}>{j.user_display_name}</span> },
    { id: 'stage', header: 'Type', sortValue: (j) => j.current_stage || '', csvValue: (j) => j.current_stage || '', render: (j) => <span className="ops-mono" style={{ fontSize: 12 }}>{j.current_stage || '—'}</span> },
    { id: 'status', header: 'State', sortValue: (j) => j.status, csvValue: (j) => j.status, render: (j) => <StateBadge label={j.status} tone={j.status === 'error' ? 'err' : j.status === 'done' ? 'ok' : j.status === 'running' ? 'warn' : 'muted'} /> },
    { id: 'err', header: 'Error', sortValue: (j) => j.error || '', csvValue: (j) => j.error || '', render: (j) => <span style={{ fontSize: 12, color: j.error ? 'var(--ops-err)' : 'var(--ops-gray-5)', maxWidth: 260, display: 'inline-block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', verticalAlign: 'bottom' }}>{j.error || '—'}</span> },
  ]

  return (
    <div>
      <PageHeader breadcrumb={['Operate', 'Jobs']} title="Jobs" description={`Retention: ${data.retention_days} days.`} />
      <DataTable
        tableId="jobs"
        rows={filtered}
        rowKey={(j) => j.id}
        columns={columns}
        emptyMessage="No jobs yet. Jobs appear here after someone generates notes."
        searchPlaceholder="Filter jobs (/)"
        searchValue={q}
        onSearchChange={setQ}
        filterSlot={
          <Select value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: 130 }} aria-label="Filter by status">
            <option value="all">All states</option>
            <option value="running">Running</option>
            <option value="done">Done</option>
            <option value="error">Error</option>
          </Select>
        }
        savedFilters={[
          { id: 'all', label: 'All', active: status === 'all', apply: () => setStatus('all') },
          { id: 'err', label: 'Failed', active: status === 'error', apply: () => setStatus('error') },
          { id: 'run', label: 'Running', active: status === 'running', apply: () => setStatus('running') },
        ]}
        onRowOpen={setActiveJob}
        csvFilename="jobs.csv"
        maxHeight="calc(100vh - 220px)"
      />

      {activeJob && (
        <Drawer title="Job details" subtitle={activeJob.id} onClose={() => setActiveJob(null)}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <DetailKV label="User" value={activeJob.user_display_name} />
              <DetailKV label="State" value={<StateBadge label={activeJob.status} tone={activeJob.status === 'error' ? 'err' : activeJob.status === 'done' ? 'ok' : 'muted'} />} />
              <DetailKV label="Stage" value={<span className="ops-mono">{activeJob.current_stage || '—'}</span>} />
              <DetailKV label="Created" value={<RelativeTime iso={activeJob.created_at} />} />
            </div>
            {activeJob.error && (
              <div style={{ padding: 10, borderRadius: 4, border: '1px solid var(--ops-err-border)', background: 'var(--ops-err-tint)', color: 'var(--ops-err)', fontSize: 12 }} className="ops-mono">
                {activeJob.error}
              </div>
            )}
            <div style={{ borderTop: '1px solid var(--ops-gray-3)', paddingTop: 12 }}>
              <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>Stages</div>
              {(activeJob.stages || []).length === 0 ? (
                <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>No stage timings recorded.</div>
              ) : (
                activeJob.stages.map((s: any, idx: number) => (
                  <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', padding: '5px 0', borderBottom: '1px solid var(--ops-gray-3)', fontSize: 12 }}>
                    <span className="ops-mono">{s.name || `stage_${idx}`}</span>
                    <span className="ops-mono ops-num" style={{ color: 'var(--ops-gray-5)' }}>{s.status}{typeof s.elapsed_s === 'number' ? ` · ${s.elapsed_s.toFixed(1)} s` : ''}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </Drawer>
      )}
    </div>
  )
}

/* ==================== 4. MODELS (OLLAMA) ==================== */
export function ModelsTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const [activeModel, setActiveModel] = useState<any>(null)
  const [testOut, setTestOut] = useState('')
  const [pullName, setPullName] = useState('')
  const [pullLog, setPullLog] = useState('')
  const [delModel, setDelModel] = useState<any>(null)

  const load = useCallback(() => { adminFetch('/models').then(setData).catch(() => {}) }, [])
  useEffect(() => { load() }, [load])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading models…</div>

  const columns: TableColumn<any>[] = [
    {
      id: 'name',
      header: 'Model',
      sortValue: (m) => m.name,
      csvValue: (m) => m.name,
      render: (m) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span className="ops-mono" style={{ fontWeight: 500 }}>{m.name}</span>
          {m.is_default && <StateBadge label="Default" tone="muted" />}
          {m.loaded && <StateBadge label="Loaded" tone="ok" />}
        </div>
      ),
    },
    { id: 'size', header: 'Size', align: 'right', sortValue: (m) => m.size_gb || 0, csvValue: (m) => `${m.size_gb} GB`, render: (m) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{m.size_gb} GB</span> },
    { id: 'quant', header: 'Quant', sortValue: (m) => m.quantization || '', csvValue: (m) => m.quantization || '', render: (m) => <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{m.quantization || '—'}</span> },
    { id: 'caps', header: 'Capabilities', render: (m) => <span style={{ fontSize: 12, color: 'var(--ops-gray-6)' }}>{[m.vision && 'Vision', m.thinking && 'Thinking'].filter(Boolean).join(', ') || 'Text'}</span> },
    { id: 'fit', header: 'VRAM fit (4k / 8k / 16k)', render: (m) => <span className="ops-mono" style={{ fontSize: 12 }}>{m.vram_fit['4096']} / {m.vram_fit['8192']} / {m.vram_fit['16384']}</span> },
    {
      id: 'actions',
      header: '',
      align: 'right',
      render: (m) =>
        role !== 'support' ? (
          <RowActionMenu
            label={`Actions for ${m.name}`}
            actions={[
              { label: 'Inspect model', onClick: () => { setTestOut(''); setActiveModel(m) } },
              {
                label: 'Set as default',
                onClick: async () => { await adminFetch('/models/default', { method: 'POST', body: JSON.stringify({ model: m.name }) }); toast.push(`Default set to ${m.name}.`, 'ok'); load() },
              },
              {
                label: 'Unload from VRAM',
                onClick: async () => { await adminFetch('/models/unload', { method: 'POST', body: JSON.stringify({ model: m.name }) }); toast.push(`Unloaded ${m.name}.`, 'ok'); load() },
              },
              ...(role === 'owner' ? [{ label: 'Delete model', danger: true, onClick: () => setDelModel(m) }] : []),
            ]}
          />
        ) : null,
    },
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader
        breadcrumb={['Configure', 'Models']}
        title="Models"
        description={data.online ? `Total GPU memory: ${Math.round(data.vram_total_mb)} MB.` : 'Could not reach Ollama at 127.0.0.1:11434. Check that it is running.'}
        actions={<Button onClick={load}>Refresh</Button>}
      />

      <DataTable
        tableId="models"
        rows={data.models || []}
        rowKey={(m) => m.name}
        columns={columns}
        emptyMessage={data.online ? 'No models installed in Ollama.' : 'Could not reach Ollama at 127.0.0.1:11434. Check that it is running.'}
        onRowOpen={(m) => { setTestOut(''); setActiveModel(m) }}
        csvFilename="models.csv"
      />

      {role === 'owner' && (
        <div className="ops-surface" style={{ padding: 16, maxWidth: 640 }}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4 }}>Pull model</div>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', marginBottom: 10 }}>
            Downloads a model over the internet. {data.pull_enabled ? 'Enabled in Settings.' : 'Currently disabled in Settings.'}
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <Input value={pullName} onChange={(e) => setPullName(e.target.value)} aria-label="Model name to pull" style={{ maxWidth: 280 }} />
            <Button
              variant="primary"
              disabled={!data.pull_enabled || !pullName.trim()}
              onClick={async () => {
                setPullLog('Starting pull…')
                try {
                  const res = await fetch('/admin/api/models/pull', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: pullName.trim() }) })
                  setPullLog(await res.text())
                  load()
                } catch (e: any) { setPullLog(e.message) }
              }}
            >
              Pull model
            </Button>
          </div>
          {pullLog && <pre className="ops-mono" style={{ marginTop: 10, fontSize: 12, color: 'var(--ops-gray-5)', maxHeight: 120, overflow: 'auto' }}>{pullLog}</pre>}
        </div>
      )}

      {activeModel && (
        <Drawer title={activeModel.name} subtitle={`${activeModel.size_gb} GB · ${activeModel.quantization || 'unknown'}`} onClose={() => setActiveModel(null)}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <DetailKV label="4k context" value={activeModel.vram_fit['4096']} />
              <DetailKV label="8k context" value={activeModel.vram_fit['8192']} />
              <DetailKV label="16k context" value={activeModel.vram_fit['16384']} />
              <DetailKV label="Loaded" value={activeModel.loaded ? 'Yes' : 'No'} />
            </div>
            {role !== 'support' && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                <Button variant="primary" size="sm" onClick={async () => {
                  try {
                    const r = await adminFetch('/models/test', { method: 'POST', body: JSON.stringify({ model: activeModel.name }) })
                    setTestOut(`${r.latency_ms} ms — ${r.response}`)
                  } catch (e: any) { toast.push(e.message, 'err') }
                }}>Run test prompt</Button>
                <Button size="sm" onClick={async () => { await adminFetch('/models/default', { method: 'POST', body: JSON.stringify({ model: activeModel.name }) }); toast.push('Default updated.', 'ok'); load() }}>Set default</Button>
                <Button size="sm" onClick={async () => { await adminFetch('/models/unload', { method: 'POST', body: JSON.stringify({ model: activeModel.name }) }); toast.push('Unloaded.', 'ok'); load() }}>Unload</Button>
              </div>
            )}
            {testOut && <div className="ops-mono" style={{ padding: 10, borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-0)', fontSize: 12 }}>{testOut}</div>}
            {role === 'owner' && (
              <DangerZone>
                <DangerRow
                  title="Delete model"
                  description="Removes this model from local Ollama storage. Pull again to restore."
                  actionLabel="Delete model"
                  onAction={() => setDelModel(activeModel)}
                />
              </DangerZone>
            )}
          </div>
        </Drawer>
      )}

      {delModel && (
        <ConfirmDangerDialog
          title={`Delete ${delModel.name}`}
          impact={`Removes ${delModel.name} (${delModel.size_gb} GB) from local Ollama storage.`}
          confirmPhrase={delModel.name}
          confirmLabel="Delete model"
          onClose={() => setDelModel(null)}
          onConfirm={async () => {
            try {
              await adminFetch(`/models/${encodeURIComponent(delModel.name)}`, { method: 'DELETE' })
              setActiveModel(null)
              toast.push(`Deleted ${delModel.name}.`, 'ok')
              load()
            } catch (e: any) { toast.push(e.message, 'err') }
          }}
        />
      )}
    </div>
  )
}

/* ==================== 5. ADMINS ==================== */
export function AdminsTab({ me }: { me: AdminUser }) {
  const toast = useToast()
  const [admins, setAdmins] = useState<any[]>([])
  const [invites, setInvites] = useState<any[]>([])
  const [showInv, setShowInv] = useState(false)
  const [invForm, setInvForm] = useState({ name: '', username: '', role: 'support', expires_hours: 24 })
  const [shownSecret, setShownSecret] = useState<{ label: string; value: string } | null>(null)
  const [delAdmin, setDelAdmin] = useState<any>(null)

  const load = useCallback(() => {
    adminFetch<any[]>('/admins').then(setAdmins).catch(() => {})
    adminFetch<any[]>('/invites').then(setInvites).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])

  const pending = admins.filter((a) => a.status === 'pending')
  const isOwner = me.role === 'owner'
  const canManage = me.role !== 'support'

  const columns: TableColumn<any>[] = [
    {
      id: 'admin',
      header: 'Admin',
      sortValue: (a) => a.display_name || a.username,
      csvValue: (a) => `${a.display_name} (@${a.username})`,
      render: (a) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontWeight: 500 }}>{a.display_name}</span>
          <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>@{a.username}</span>
        </div>
      ),
    },
    { id: 'role', header: 'Role', sortValue: (a) => a.role, csvValue: (a) => a.role, render: (a) => <StateBadge label={a.role.charAt(0).toUpperCase() + a.role.slice(1)} /> },
    {
      id: 'status',
      header: 'State',
      sortValue: (a) => a.status,
      csvValue: (a) => a.status,
      render: (a) => (
        <StateBadge
          label={a.status.charAt(0).toUpperCase() + a.status.slice(1)}
          tone={a.status === 'active' ? 'ok' : a.status === 'pending' ? 'warn' : 'err'}
        />
      ),
    },
    { id: 'totp', header: '2FA', render: (a) => <span style={{ fontSize: 12 }}>{a.totp_enabled ? 'Enrolled' : 'Missing'}</span> },
    { id: 'sessions', header: 'Sessions', align: 'right', sortValue: (a) => a.session_count || 0, csvValue: (a) => a.session_count || 0, render: (a) => <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{a.session_count}</span> },
    { id: 'last_login', header: 'Last login', sortValue: (a) => a.last_login_at || '', csvValue: (a) => a.last_login_at || 'Never', render: (a) => <RelativeTime iso={a.last_login_at} /> },
    {
      id: 'actions',
      header: '',
      align: 'right',
      render: (a) =>
        isOwner && a.status !== 'pending' ? (
          <RowActionMenu
            label={`Actions for @${a.username}`}
            actions={[
              { label: a.status === 'active' ? 'Disable admin' : 'Enable admin', onClick: async () => { try { await adminFetch(`/admins/${a.id}/${a.status === 'active' ? 'disable' : 'enable'}`, { method: 'POST' }); load() } catch (e: any) { toast.push(e.message, 'err') } } },
              { label: 'Force sign-out', onClick: async () => { try { await adminFetch(`/admins/${a.id}/force-logout`, { method: 'POST' }); toast.push('Signed out.', 'ok'); load() } catch (e: any) { toast.push(e.message, 'err') } } },
              { label: 'Reset password', onClick: async () => { try { const r = await adminFetch(`/admins/${a.id}/reset-password`, { method: 'POST' }); setShownSecret({ label: `Temporary reset code for @${a.username}`, value: r.temp_code }) } catch (e: any) { toast.push(e.message, 'err') } } },
              { label: 'Remove admin', danger: true, onClick: () => setDelAdmin(a) },
            ]}
          />
        ) : null,
    },
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader
        breadcrumb={['Safety', 'Admins']}
        title="Admins"
        actions={canManage ? <Button variant="primary" onClick={() => setShowInv(true)}>Invite admin</Button> : undefined}
      />

      {pending.length > 0 && (
        <section className="ops-surface" style={{ padding: '14px 16px', borderLeft: '3px solid var(--ops-warn)' }}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 10 }}>Pending approvals ({pending.length})</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {pending.map((p) => (
              <div key={p.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 12, paddingTop: 8, borderTop: '1px solid var(--ops-gray-3)' }}>
                <div>
                  <div style={{ fontSize: 13, fontWeight: 500 }}>{p.display_name} <span className="ops-mono" style={{ color: 'var(--ops-gray-5)' }}>@{p.username}</span> · {p.role}</div>
                  <div className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Invited by {p.invited_by || 'unknown'} · {p.invite_ip || 'local'}</div>
                </div>
                {canManage && (
                  <div style={{ display: 'flex', gap: 8 }}>
                    <Button variant="primary" size="sm" onClick={async () => { try { await adminFetch(`/admins/${p.id}/approve`, { method: 'POST' }); toast.push(`Approved @${p.username}.`, 'ok'); load() } catch (e: any) { toast.push(e.message, 'err') } }}>Approve admin</Button>
                    <Button variant="danger" size="sm" onClick={async () => { try { await adminFetch(`/admins/${p.id}/reject`, { method: 'POST', body: JSON.stringify({ reason: 'Rejected' }) }); toast.push(`Rejected @${p.username}.`, 'ok'); load() } catch (e: any) { toast.push(e.message, 'err') } }}>Reject</Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      <DataTable tableId="admins" rows={admins} rowKey={(a) => a.id} columns={columns} emptyMessage="No admin accounts found." csvFilename="admins.csv" />

      <section className="ops-surface" style={{ padding: '14px 16px' }}>
        <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>Invitations</div>
        {invites.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>No invitations issued yet.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column' }}>
            {invites.map((inv) => (
              <div key={inv.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10, padding: '8px 0', borderTop: '1px solid var(--ops-gray-3)', fontSize: 13 }}>
                <div>
                  <span style={{ fontWeight: 500 }}>{inv.target_name}</span>{' '}
                  <span className="ops-mono" style={{ color: 'var(--ops-gray-5)', fontSize: 12 }}>@{inv.target_username} · {inv.role} · {inv.failed_attempts}/{inv.max_attempts} attempts</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12, color: 'var(--ops-gray-5)' }}>
                  <span>{inv.revoked_at ? 'Revoked' : inv.used_at ? 'Used' : `Expires ${inv.expires_at.slice(0, 16)}`}</span>
                  {canManage && !inv.used_at && !inv.revoked_at && (
                    <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={async () => { await adminFetch(`/invites/${inv.id}/revoke`, { method: 'POST' }); load() }}>Revoke</button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {showInv && (
        <Dialog title="Invite admin" onClose={() => setShowInv(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault()
              try {
                const r = await adminFetch('/invites', { method: 'POST', body: JSON.stringify(invForm) })
                setShowInv(false)
                setShownSecret({ label: 'One-time invite code', value: r.invite_code })
                load()
              } catch (err: any) { toast.push(err.message, 'err') }
            }}
            style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
          >
            <label style={{ fontSize: 13 }}>Full name<Input required value={invForm.name} onChange={(e) => setInvForm({ ...invForm, name: e.target.value })} style={{ marginTop: 4 }} /></label>
            <label style={{ fontSize: 13 }}>Username<Input required value={invForm.username} onChange={(e) => setInvForm({ ...invForm, username: e.target.value })} style={{ marginTop: 4 }} /></label>
            <label style={{ fontSize: 13 }}>Role
              <Select value={invForm.role} onChange={(e) => setInvForm({ ...invForm, role: e.target.value })} style={{ marginTop: 4 }}>
                <option value="support">Support (read-only)</option>
                {isOwner && <option value="admin">Admin</option>}
                {isOwner && <option value="owner">Owner</option>}
              </Select>
            </label>
            <label style={{ fontSize: 13 }}>Expiry (hours)<Input type="number" min={1} max={168} value={invForm.expires_hours} onChange={(e) => setInvForm({ ...invForm, expires_hours: Number(e.target.value) })} style={{ marginTop: 4 }} /></label>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <Button variant="secondary" onClick={() => setShowInv(false)}>Cancel</Button>
              <Button type="submit" variant="primary">Generate code</Button>
            </div>
          </form>
        </Dialog>
      )}

      {delAdmin && (
        <ConfirmDangerDialog
          title={`Remove @${delAdmin.username}`}
          impact={`Removes admin account @${delAdmin.username} and revokes its sessions.`}
          confirmPhrase={delAdmin.username}
          confirmLabel="Remove admin"
          onClose={() => setDelAdmin(null)}
          onConfirm={async () => {
            try { await adminFetch(`/admins/${delAdmin.id}`, { method: 'DELETE' }); toast.push('Admin removed.', 'ok'); load() }
            catch (e: any) { toast.push(e.message, 'err') }
          }}
        />
      )}

      {shownSecret && (
        <Dialog title={shownSecret.label} onClose={() => setShownSecret(null)}>
          <div className="ops-mono" style={{ padding: 14, borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-0)', textAlign: 'center', fontSize: 16, userSelect: 'all' }}>
            {shownSecret.value}
          </div>
          <p style={{ margin: '10px 0 0 0', fontSize: 12, color: 'var(--ops-gray-5)' }}>Shown once. Stored hashed.</p>
        </Dialog>
      )}
    </div>
  )
}

/* ==================== 6. SECURITY & AUDIT LOG ==================== */
export function SecurityTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [sec, setSec] = useState<any>(null)
  const [audit, setAudit] = useState<any[]>([])
  const [filter, setFilter] = useState('')
  const [chain, setChain] = useState<any>(null)
  const [selfTest, setSelfTest] = useState<any>(null)
  const [lockOpen, setLockOpen] = useState(false)

  const load = useCallback(() => {
    adminFetch('/security/overview').then(setSec).catch(() => {})
    adminFetch<any[]>(`/audit?action=${encodeURIComponent(filter)}`).then(setAudit).catch(() => {})
  }, [filter])
  useEffect(() => { load() }, [load])

  const columns: TableColumn<any>[] = [
    { id: 'id', header: '#', align: 'right', sortValue: (a) => a.id, csvValue: (a) => a.id, render: (a) => <span className="ops-mono ops-num" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{a.id}</span> },
    { id: 'time', header: 'Time', sortValue: (a) => a.ts || '', csvValue: (a) => a.ts || '', render: (a) => <RelativeTime iso={a.ts} /> },
    { id: 'actor', header: 'Actor', sortValue: (a) => a.actor_name, csvValue: (a) => `${a.actor_name} (${a.actor_role})`, render: (a) => <span className="ops-mono" style={{ fontSize: 12 }}>{a.actor_name} ({a.actor_role})</span> },
    { id: 'action', header: 'Action', sortValue: (a) => a.action, csvValue: (a) => a.action, render: (a) => <span className="ops-mono" style={{ fontSize: 12, color: a.success ? 'var(--ops-gray-7)' : 'var(--ops-err)' }}>{a.action}</span> },
    { id: 'target', header: 'Target', sortValue: (a) => a.target_id || '', csvValue: (a) => `${a.target_type}:${a.target_id}`, render: (a) => <CopyId value={`${a.target_type}:${a.target_id}`} maxLen={22} /> },
    { id: 'ip', header: 'IP', sortValue: (a) => a.ip_addr || '', csvValue: (a) => a.ip_addr || '', render: (a) => <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{a.ip_addr}</span> },
    { id: 'hash', header: 'Hash', render: (a) => <CopyId value={a.entry_hash || ''} maxLen={10} /> },
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader
        breadcrumb={['Safety', 'Security']}
        title="Security"
        actions={
          <>
            <Button
              onClick={async () => {
                const r = await adminFetch('/audit/verify')
                setChain(r)
                toast.push(r.valid ? `Audit chain valid (${r.checked} entries).` : 'Audit integrity check failed.', r.valid ? 'ok' : 'err')
              }}
            >
              Verify integrity
            </Button>
            <Button onClick={async () => setSelfTest(await adminFetch('/security/self-test', { method: 'POST' }))}>
              Run self-test
            </Button>
          </>
        }
      />

      {chain && (
        <div
          className="ops-mono"
          style={{
            padding: '10px 12px',
            borderRadius: 4,
            border: `1px solid ${chain.valid ? 'var(--ops-ok)' : 'var(--ops-err-border)'}`,
            background: chain.valid ? 'var(--ops-ok-tint)' : 'var(--ops-err-tint)',
            color: chain.valid ? 'var(--ops-ok)' : 'var(--ops-err)',
            fontSize: 12,
          }}
        >
          {chain.valid ? `Valid (${chain.checked} entries). Head ${String(chain.head_hash || '').slice(0, 16)}.` : `Tamper detected at id=${chain.broken_id}: ${chain.reason}`}
        </div>
      )}

      {selfTest && (
        <div className="ops-surface" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 6 }}>
          {selfTest.checks.map((c: any) => (
            <div key={c.name} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, fontSize: 13 }}>
              <span style={{ color: c.passed ? 'var(--ops-ok)' : 'var(--ops-err)' }}>{c.name}</span>
              <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{c.detail}</span>
            </div>
          ))}
        </div>
      )}

      {sec && (
        <div className="ops-surface" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))' }}>
          <div style={{ padding: '12px 16px', borderRight: '1px solid var(--ops-gray-3)' }}>
            <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Active sessions</div>
            <div className="ops-mono ops-num" style={{ fontSize: 16, fontWeight: 600, marginTop: 2 }}>{sec.active_user_sessions} user · {sec.active_admin_sessions} admin</div>
          </div>
          <div style={{ padding: '12px 16px', borderRight: '1px solid var(--ops-gray-3)' }}>
            <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Session cookies</div>
            <div className="ops-mono" style={{ fontSize: 12, marginTop: 6 }}>nf_user / nf_admin (Path=/admin)</div>
          </div>
          <div style={{ padding: '12px 16px' }}>
            <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Code sandbox</div>
            <div style={{ fontSize: 12, color: 'var(--ops-gray-6)', marginTop: 4 }}>{sec.sandbox_status}</div>
          </div>
        </div>
      )}

      <DataTable
        tableId="audit"
        rows={audit}
        rowKey={(a) => String(a.id)}
        columns={columns}
        emptyMessage="No audit entries match the filter."
        searchPlaceholder="Filter action (/)"
        searchValue={filter}
        onSearchChange={setFilter}
        csvFilename="audit.csv"
        maxHeight="calc(100vh - 300px)"
      />

      {role === 'owner' && (
        <DangerZone>
          <DangerRow
            title="Lock down instance"
            description="Disables new signups, signs out all users and other admins, and pauses the GPU queue."
            actionLabel="Lock down"
            onAction={() => setLockOpen(true)}
          />
        </DangerZone>
      )}

      {lockOpen && (
        <ConfirmDangerDialog
          title="Lock down instance"
          impact="Closes signups, revokes every user and other admin session, and pauses the GPU queue."
          confirmPhrase="LOCKDOWN"
          confirmLabel="Lock down"
          onClose={() => setLockOpen(false)}
          onConfirm={async () => {
            try {
              const r = await adminFetch('/security/lockdown', { method: 'POST' })
              toast.push(`Lockdown active (${r.user_sessions_revoked} sessions revoked).`, 'warn')
            } catch (e: any) { toast.push(e.message, 'err') }
          }}
        />
      )}
    </div>
  )
}

function DetailKV({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--ops-gray-7)' }}>{value}</div>
    </div>
  )
}
