/** Admin Overview: single hairline status strip (7 cells), Needs attention list,
 *  Recent jobs & Activity tables, and real y-axis chart only when >= 3 non-zero points exist. */

import { useEffect, useState } from 'react'
import { adminFetch } from './adminClient'
import {
  EmptyState,
  PageHeader,
  RelativeTime,
  StateBadge,
  StatusDot,
  type Tone,
  fmtBytes,
} from '../ui/primitives'

function jobDuration(createdAt: string | null | undefined, updatedAt: string | null | undefined, stages: any[] | undefined): string {
  if (stages && stages.length) {
    const sum = stages.reduce((acc, s) => acc + (typeof s?.elapsed_s === 'number' ? s.elapsed_s : 0), 0)
    if (sum > 0) return `${sum.toFixed(1)} s`
  }
  if (createdAt && updatedAt) {
    const d = (Date.parse(updatedAt) - Date.parse(createdAt)) / 1000
    if (!Number.isNaN(d) && d >= 0) return d < 60 ? `${d.toFixed(1)} s` : `${(d / 60).toFixed(1)} m`
  }
  return '—'
}

let cachedOverview: any = null
let cachedJobs: any[] = []
let cachedAudit: any[] = []
let cachedStorage: any = null
let cachedModelsMeta: any = null

export function OverviewTab({ onNav }: { onNav: (k: string) => void }) {
  const [data, setData] = useState<any>(cachedOverview)
  const [recentJobs, setRecentJobs] = useState<any[]>(cachedJobs)
  const [activity, setActivity] = useState<any[]>(cachedAudit)
  const [storage, setStorage] = useState<any>(cachedStorage)
  const [modelsMeta, setModelsMeta] = useState<any>(cachedModelsMeta)
  const [live, setLive] = useState(true)
  const [err, setErr] = useState('')

  useEffect(() => {
    adminFetch('/overview').then((d) => { cachedOverview = d; setData(d) }).catch((e) => setErr(e.message))
    adminFetch('/jobs?limit=10').then((d) => { cachedJobs = d.items || []; setRecentJobs(cachedJobs) }).catch(() => {})
    adminFetch<any[]>('/audit?limit=10').then((d) => { cachedAudit = Array.isArray(d) ? d.slice(0, 10) : []; setActivity(cachedAudit) }).catch(() => {})
    adminFetch('/storage').then((d) => { cachedStorage = d; setStorage(d) }).catch(() => {})
    adminFetch('/models').then((d) => { cachedModelsMeta = d; setModelsMeta(d) }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!live) return
    const es = new EventSource('/admin/api/overview/stream')
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data)
        cachedOverview = parsed
        setData(parsed)
      } catch {}
    }
    return () => es.close()
  }, [live])

  if (err && !data) {
    return (
      <div className="ops-surface" style={{ padding: 20, fontSize: 13, color: 'var(--ops-err)' }}>
        Could not load overview metrics: {err}
      </div>
    )
  }
  if (!data) {
    return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading overview…</div>
  }

  const { health, counts, flags, charts, last_backup } = data
  const vramPct = Math.max(0, Math.min(100, Number(health.vram.pct || 0)))
  const vramTone: Tone = vramPct > 90 ? 'err' : vramPct > 75 ? 'warn' : 'ok'
  const ollamaTone: Tone = health.ollama.online ? 'ok' : 'err'
  const comfyTone: Tone = health.comfyui.online ? 'ok' : 'muted'

  // Build "Needs attention" items from real state
  const attention: { id: string; tone: Tone; text: string; target: string; action: string }[] = []
  if (flags.lockdown_active) {
    attention.push({ id: 'lockdown', tone: 'err', text: 'Lockdown is active. New signups are disabled and the GPU queue is paused.', target: 'security', action: 'Open security' })
  }
  if (flags.maintenance_mode) {
    attention.push({ id: 'maint', tone: 'warn', text: 'Maintenance mode is enabled. New jobs are blocked.', target: 'settings', action: 'Open settings' })
  }
  if (counts.pending_admin_approvals > 0) {
    attention.push({
      id: 'pending',
      tone: 'warn',
      text: `${counts.pending_admin_approvals} pending admin ${counts.pending_admin_approvals === 1 ? 'approval' : 'approvals'} waiting for review.`,
      target: 'admins',
      action: 'Review',
    })
  }
  if (!health.ollama.online) {
    attention.push({ id: 'ollama', tone: 'err', text: 'Could not reach Ollama at 127.0.0.1:11434. Check that it is running.', target: 'models', action: 'Open models' })
  } else if (modelsMeta && Array.isArray(modelsMeta.models) && modelsMeta.models.length === 0) {
    attention.push({ id: 'nomodel', tone: 'warn', text: 'No local Ollama models are installed.', target: 'models', action: 'Open models' })
  }
  const failedRecentCount = counts.jobs_failed_today || recentJobs.filter((j) => j.status === 'error').length
  if (failedRecentCount > 0) {
    attention.push({
      id: 'failed',
      tone: 'err',
      text: `${failedRecentCount} failed ${failedRecentCount === 1 ? 'job' : 'jobs'} in recent runs.`,
      target: 'jobs',
      action: 'Inspect jobs',
    })
  }
  const diskFreeBytes = storage?.disk_free_bytes
  if (typeof diskFreeBytes === 'number' && diskFreeBytes > 0 && diskFreeBytes < 10 * 1024 ** 3) {
    attention.push({
      id: 'disk',
      tone: diskFreeBytes < 3 * 1024 ** 3 ? 'err' : 'warn',
      text: `Low disk space: ${fmtBytes(diskFreeBytes)} free.`,
      target: 'storage',
      action: 'Open backups',
    })
  }
  const backupAgeDays = last_backup?.created_at ? (Date.now() - Date.parse(last_backup.created_at)) / 86_400_000 : null
  if (!last_backup || (backupAgeDays !== null && backupAgeDays > 7)) {
    attention.push({
      id: 'backup',
      tone: 'warn',
      text: !last_backup ? 'No backups exist yet.' : `Last backup is ${Math.floor(backupAgeDays!)} days old.`,
      target: 'storage',
      action: 'Create backup',
    })
  }

  // Real y-axis chart only when >= 3 days have non-zero jobs
  const jobSeries: { day: string; count: number }[] = charts?.jobs_per_day || []
  const nonZeroDays = jobSeries.filter((d) => Number(d.count) > 0).length
  const showChart = nonZeroDays >= 3
  const maxVal = Math.max(1, ...jobSeries.map((d) => Number(d.count) || 0))
  const yTicks = [maxVal, Math.round(maxVal / 2), 0]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <PageHeader
        breadcrumb={['Operate', 'Overview']}
        title="Overview"
        liveIndicator={{
          active: live,
          tooltip: live ? 'Live updates active (every 3 s). Click to pause.' : 'Live updates paused. Click to resume.',
          onToggle: () => setLive((v) => !v),
        }}
      />

      {/* Single Bordered Status Strip (7 hairline cells) */}
      <div
        className="ops-surface"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
          overflow: 'hidden',
        }}
      >
        <StripCell
          label="Ollama"
          value={health.ollama.online ? 'Online' : 'Offline'}
          detail={health.ollama.loaded_models?.[0] || 'No model loaded'}
          tone={ollamaTone}
          onClick={() => onNav('models')}
        />
        <StripCell
          label="Image engine"
          value={health.comfyui.online ? 'Online' : 'Standby'}
          detail={health.comfyui.models_ready ? 'Checkpoints ready' : 'Not loaded'}
          tone={comfyTone}
          onClick={() => onNav('images')}
        />
        <StripCell
          label="GPU memory"
          value={health.vram.total_mb ? `${Math.round(health.vram.used_mb || 0)} MB` : 'N/A'}
          detail={
            health.vram.total_mb
              ? `of ${(Number(health.vram.total_mb) / 1024).toFixed(1)} GB${health.vram.temp_c ? ` · ${Math.round(Number(health.vram.temp_c))} °C` : ''}`
              : 'CPU mode'
          }
          tone={vramTone}
          barPct={health.vram.total_mb ? vramPct : undefined}
          onClick={() => onNav('gpu')}
        />
        <StripCell
          label="RAM"
          value={`${Number(health.ram.used_gb).toFixed(1)} GB`}
          detail={`of ${Number(health.ram.total_gb).toFixed(1)} GB · CPU ${Math.round(health.cpu_pct || 0)}%`}
          tone={(health.ram.pct || 0) > 90 ? 'err' : 'muted'}
        />
        <StripCell
          label="Queue"
          value={`${health.queue_depth} waiting`}
          detail={health.queue_paused ? 'Paused' : health.queue_busy ? 'Processing' : 'Idle'}
          tone={health.queue_paused ? 'warn' : 'muted'}
          onClick={() => onNav('gpu')}
        />
        <StripCell
          label="Users (24 h)"
          value={`${counts.total_users} total`}
          detail={`${counts.active_users_24h} active in 24 h`}
          tone="muted"
          onClick={() => onNav('users')}
        />
        <StripCell
          label="Last backup"
          value={last_backup ? fmtBytes(last_backup.size_bytes) : 'None'}
          detail={last_backup ? `${last_backup.created_at.slice(0, 10)}` : `Disk ${fmtBytes(counts.total_storage_bytes)}`}
          tone={!last_backup ? 'warn' : 'muted'}
          last
          onClick={() => onNav('storage')}
        />
      </div>

      {/* Needs attention */}
      <section className="ops-surface" style={{ padding: '14px 18px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: attention.length ? 10 : 0 }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: 0, color: 'var(--ops-gray-7)' }}>Needs attention</h2>
          {attention.length > 0 && (
            <span className="ops-mono ops-num" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>
              {attention.length}
            </span>
          )}
        </div>
        {attention.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)', marginTop: 4 }}>Nothing needs attention.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column' }}>
            {attention.map((a, idx) => (
              <div
                key={a.id}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                  padding: '8px 0',
                  borderTop: idx === 0 ? '1px solid var(--ops-gray-3)' : '1px solid var(--ops-gray-3)',
                  fontSize: 13,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 9, minWidth: 0 }}>
                  <StatusDot tone={a.tone} size={7} />
                  <span style={{ color: 'var(--ops-gray-7)' }}>{a.text}</span>
                </div>
                <button type="button" className="ops-link" style={{ fontSize: 12, whiteSpace: 'nowrap' }} onClick={() => onNav(a.target)}>
                  {a.action}
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Two panels: Recent jobs + Activity */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))', gap: 16 }}>
        <section className="ops-surface" style={{ overflow: 'hidden' }}>
          <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--ops-gray-3)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <h2 style={{ fontSize: 14, fontWeight: 600, margin: 0 }}>Recent jobs</h2>
            <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={() => onNav('jobs')}>View all</button>
          </div>
          {recentJobs.length === 0 ? (
            <EmptyState message="No jobs yet. Jobs appear here after someone generates notes." />
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr>
                    <th className="ops-th">Time</th>
                    <th className="ops-th">User</th>
                    <th className="ops-th">Type</th>
                    <th className="ops-th">Model</th>
                    <th className="ops-th" style={{ textAlign: 'right' }}>Duration</th>
                    <th className="ops-th">State</th>
                  </tr>
                </thead>
                <tbody>
                  {recentJobs.slice(0, 10).map((j) => (
                    <tr key={j.id} className="ops-tr">
                      <td className="ops-td"><RelativeTime iso={j.created_at} /></td>
                      <td className="ops-td" style={{ maxWidth: 130, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{j.user_display_name}</td>
                      <td className="ops-td ops-mono" style={{ fontSize: 12 }}>{j.current_stage || '—'}</td>
                      <td className="ops-td ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{j.model || '—'}</td>
                      <td className="ops-td ops-mono ops-num" style={{ fontSize: 12, textAlign: 'right' }}>{jobDuration(j.created_at, j.updated_at, j.stages)}</td>
                      <td className="ops-td">
                        <StateBadge
                          label={j.status}
                          tone={j.status === 'error' ? 'err' : j.status === 'done' ? 'ok' : j.status === 'running' ? 'warn' : 'muted'}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="ops-surface" style={{ overflow: 'hidden' }}>
          <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--ops-gray-3)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <h2 style={{ fontSize: 14, fontWeight: 600, margin: 0 }}>Activity</h2>
            <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={() => onNav('security')}>View all</button>
          </div>
          {activity.length === 0 ? (
            <EmptyState message="No audit entries yet." />
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr>
                    <th className="ops-th">Time</th>
                    <th className="ops-th">Admin</th>
                    <th className="ops-th">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {activity.slice(0, 10).map((a) => (
                    <tr key={a.id} className="ops-tr">
                      <td className="ops-td"><RelativeTime iso={a.ts} /></td>
                      <td className="ops-td ops-mono" style={{ fontSize: 12 }}>{a.actor_name}</td>
                      <td className="ops-td ops-mono" style={{ fontSize: 12, color: a.success ? 'var(--ops-gray-7)' : 'var(--ops-err)' }}>
                        {a.action}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      {/* Compact Jobs/day Chart (ONLY when >= 3 non-zero points exist) */}
      <section className="ops-surface" style={{ padding: '14px 18px' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 12 }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: 0 }}>Jobs per day (last 7 days)</h2>
          <span className="ops-mono ops-num" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>
            {counts.jobs_today} today · {counts.jobs_failed_today} failed
          </span>
        </div>
        {!showChart ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)', padding: '16px 0' }}>Not enough data yet</div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: '36px 1fr', gap: 10, alignItems: 'stretch', height: 150, paddingBottom: 22 }}>
            <div className="ops-mono ops-num" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', fontSize: 12, color: 'var(--ops-gray-5)', textAlign: 'right' }}>
              {yTicks.map((t, i) => <span key={i}>{t}</span>)}
            </div>
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 12, borderLeft: '1px solid var(--ops-gray-3)', borderBottom: '1px solid var(--ops-gray-3)', padding: '6px 12px 0', position: 'relative' }}>
              {jobSeries.map((d) => {
                const hPct = Math.round(((Number(d.count) || 0) / maxVal) * 100)
                return (
                  <div key={d.day} style={{ flex: 1, height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end', alignItems: 'center', position: 'relative' }}>
                    <div
                      title={`${d.day}: ${d.count} jobs`}
                      style={{
                        width: '100%',
                        maxWidth: 44,
                        height: `${Math.max(d.count > 0 ? 4 : 0, Math.round(hPct * 0.92))}%`,
                        background: 'var(--ops-accent)',
                        borderRadius: '2px 2px 0 0',
                      }}
                    />
                    <span className="ops-mono ops-num" style={{ fontSize: 12, color: 'var(--ops-gray-5)', position: 'absolute', bottom: -22, whiteSpace: 'nowrap' }}>
                      {d.day}
                    </span>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </section>
    </div>
  )
}

function StripCell({
  label,
  value,
  detail,
  tone,
  barPct,
  last,
  onClick,
}: {
  label: string
  value: string
  detail: string
  tone: Tone
  barPct?: number
  last?: boolean
  onClick?: () => void
}) {
  const barColor = tone === 'err' ? 'var(--ops-err)' : tone === 'warn' ? 'var(--ops-warn)' : 'var(--ops-accent)'
  const inner = (
    <div style={{ padding: '12px 16px', display: 'flex', flexDirection: 'column', gap: 4, textAlign: 'left', width: '100%' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, fontSize: 12, color: 'var(--ops-gray-5)' }}>
        <span>{label}</span>
        {tone !== 'muted' && <StatusDot tone={tone} size={6} />}
      </div>
      <div className="ops-num" style={{ fontSize: 20, fontWeight: 600, lineHeight: 1.2, color: 'var(--ops-gray-7)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
        {value}
      </div>
      {typeof barPct === 'number' && (
        <div style={{ height: 3, width: '100%', background: 'var(--ops-gray-3)', borderRadius: 2, overflow: 'hidden', marginTop: 2 }}>
          <div style={{ height: '100%', width: `${barPct}%`, background: barColor }} />
        </div>
      )}
      <div style={{ fontSize: 12, color: 'var(--ops-gray-5)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
        {detail}
      </div>
    </div>
  )
  return (
    <div style={{ borderRight: last ? 0 : '1px solid var(--ops-gray-3)', borderBottom: '1px solid transparent' }}>
      {onClick ? (
        <button
          type="button"
          onClick={onClick}
          style={{ width: '100%', background: 'transparent', border: 0, padding: 0, cursor: 'pointer', display: 'block' }}
          onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--ops-row-hover)' }}
          onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent' }}
        >
          {inner}
        </button>
      ) : inner}
    </div>
  )
}
