/** Configuration, content, safety & account pages.
 *  Explicit save ONLY (no autosave): dirty dots, sticky Save/Discard bar, and Diff Dialog before committing. */

import { useCallback, useEffect, useState } from 'react'
import { type AdminUser, adminFetch } from './adminClient'
import {
  Button,
  ConfirmDangerDialog,
  DangerRow,
  DangerZone,
  Dialog,
  DirtySaveBar,
  EmptyState,
  FormRow,
  Input,
  PageHeader,
  RelativeTime,
  Select,
  StateBadge,
  Textarea,
  fmtBytes,
  useToast,
} from '../ui/primitives'

/* ==================== DIFF CONFIRM DIALOG ==================== */
function DiffSaveDialog({
  diffs,
  onConfirm,
  onClose,
}: {
  diffs: { key: string; before: unknown; after: unknown }[]
  onConfirm: () => Promise<void>
  onClose: () => void
}) {
  const [busy, setBusy] = useState(false)
  return (
    <Dialog title={`${diffs.length} ${diffs.length === 1 ? 'setting' : 'settings'} changed`} onClose={onClose} width={520}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div className="ops-surface" style={{ overflow: 'hidden' }}>
          {diffs.map((d) => (
            <div key={d.key} style={{ padding: '8px 12px', borderBottom: '1px solid var(--ops-gray-3)', fontSize: 12 }}>
              <div className="ops-mono" style={{ fontWeight: 500, color: 'var(--ops-gray-7)', marginBottom: 3 }}>{d.key}</div>
              <div className="ops-mono" style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <span style={{ color: 'var(--ops-err)' }}>− {JSON.stringify(d.before)}</span>
                <span style={{ color: 'var(--ops-ok)' }}>+ {JSON.stringify(d.after)}</span>
              </div>
            </div>
          ))}
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button
            variant="primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true)
              try {
                await onConfirm()
                onClose()
              } finally {
                setBusy(false)
              }
            }}
          >
            {busy ? 'Saving…' : 'Confirm save'}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}

/* ==================== 7. IMAGES (COMFYUI) ==================== */
export function ImagesTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const load = useCallback(() => { adminFetch('/images/status').then(setData).catch(() => {}) }, [])
  useEffect(() => { load() }, [load])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Checking image engine…</div>

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18, maxWidth: 1280 }}>
      <PageHeader
        breadcrumb={['Configure', 'Images']}
        title="Images"
        description="Ollama unloads before image generation and restores afterward to share 8 GB VRAM."
        actions={
          role !== 'support' ? (
            <Button onClick={async () => { await adminFetch('/images/free', { method: 'POST' }); toast.push('Image engine VRAM freed.', 'ok'); load() }}>
              Free VRAM
            </Button>
          ) : undefined
        }
      />

      <div className="ops-surface" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))' }}>
        <div style={{ padding: '12px 16px', borderRight: '1px solid var(--ops-gray-3)' }}>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>ComfyUI server</div>
          <div style={{ fontSize: 20, fontWeight: 600, marginTop: 2 }}>{data.health.online ? 'Online' : 'Standby'}</div>
          <div className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{data.base_url}</div>
        </div>
        <div style={{ padding: '12px 16px', borderRight: '1px solid var(--ops-gray-3)' }}>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Model files</div>
          <div style={{ fontSize: 20, fontWeight: 600, marginTop: 2 }}>{data.health.all_models_ready ? 'Ready' : 'Missing'}</div>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Local checkpoint bundle</div>
        </div>
        <div style={{ padding: '12px 16px' }}>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Hand-off state</div>
          <div className="ops-mono" style={{ fontSize: 20, fontWeight: 600, marginTop: 2 }}>{data.handoff}</div>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Limit {data.per_user_limit} per user</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 16 }}>
        <section className="ops-surface" style={{ padding: '14px 16px' }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 8px 0' }}>Checkpoints</h2>
          {(data.checkpoints || []).length ? (
            <div className="ops-mono" style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4, color: 'var(--ops-gray-6)' }}>
              {data.checkpoints.map((c: string) => <div key={c}>{c}</div>)}
            </div>
          ) : (
            <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>No checkpoints detected.</div>
          )}
        </section>

        <section className="ops-surface" style={{ padding: '14px 16px' }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 8px 0' }}>Recent hand-offs</h2>
          {(data.recent || []).length ? (
            <div className="ops-mono" style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
              {data.recent.map((r: any) => (
                <div key={r.job_id}>{r.job_id} · {r.elapsed_s} s · VRAM {r.vram_before_mb ?? '?'}→{r.vram_after_mb ?? '?'} MB</div>
              ))}
            </div>
          ) : (
            <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>No recent image jobs.</div>
          )}
        </section>
      </div>
    </div>
  )
}

/* ==================== 8. PROMPTS ==================== */
export function PromptsTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [list, setList] = useState<any[]>([])
  const [activeKey, setActiveKey] = useState('')
  const [content, setContent] = useState('')
  const [savedContent, setSavedContent] = useState('')
  const [evalRes, setEvalRes] = useState<any>(null)

  useEffect(() => {
    adminFetch<any[]>('/prompts').then((r) => {
      setList(r)
      if (r[0]) setActiveKey(r[0].key)
    }).catch(() => {})
  }, [])
  useEffect(() => {
    if (!activeKey) return
    adminFetch<any>(`/prompts/item?key=${encodeURIComponent(activeKey)}`)
      .then((d) => {
        const v = d.draft?.content ?? d.live ?? ''
        setContent(v)
        setSavedContent(v)
        setEvalRes(null)
      })
      .catch(() => {})
  }, [activeKey])

  const dirty = content !== savedContent
  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader breadcrumb={['Configure', 'Prompts']} title="Prompts" description="Publishing requires a passing golden eval run." />
      <div style={{ display: 'grid', gridTemplateColumns: '240px minmax(0, 1fr)', gap: 16 }}>
        <div className="ops-surface" style={{ padding: 6, maxHeight: 540, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 2 }}>
          {list.map((it) => (
            <button
              key={it.key}
              type="button"
              data-active={activeKey === it.key}
              className="ops-nav-item ops-mono"
              style={{ fontSize: 12 }}
              onClick={() => setActiveKey(it.key)}
            >
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{it.key}</span>
              {it.has_draft && <span style={{ color: 'var(--ops-warn)', marginLeft: 'auto' }}>•</span>}
            </button>
          ))}
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Textarea value={content} onChange={(e) => setContent(e.target.value)} rows={20} className="ops-mono" style={{ fontSize: 12 }} />
          {role !== 'support' && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <Button disabled={!dirty} onClick={async () => { try { await adminFetch(`/prompts/draft?key=${encodeURIComponent(activeKey)}`, { method: 'POST', body: JSON.stringify({ content }) }); setSavedContent(content); toast.push('Draft saved.', 'ok') } catch (e: any) { toast.push(e.message, 'err') } }}>Save draft</Button>
              <Button onClick={async () => { try { setEvalRes(await adminFetch(`/prompts/eval?key=${encodeURIComponent(activeKey)}`, { method: 'POST' })) } catch (e: any) { toast.push(e.message, 'err') } }}>Run eval</Button>
              <Button variant="primary" onClick={async () => { try { await adminFetch(`/prompts/publish?key=${encodeURIComponent(activeKey)}`, { method: 'POST' }); toast.push('Prompt published.', 'ok') } catch (e: any) { toast.push(e.message, 'err') } }}>Publish</Button>
            </div>
          )}
          {evalRes && (
            <div className="ops-mono" style={{ padding: '8px 12px', borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-1)', fontSize: 12 }}>
              Score {evalRes.score}% (delta {evalRes.delta}) — {evalRes.passed ? 'passed' : 'failed'}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

/* ==================== 9. THEMES (Explicit save!) ==================== */
export function ThemesTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const [draft, setDraft] = useState<string[]>([])
  const [diffOpen, setDiffOpen] = useState(false)

  const load = useCallback(() => {
    adminFetch('/themes-pdf').then((d) => {
      setData(d)
      setDraft(d.enabled_themes || [])
    }).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading themes…</div>

  const orig: string[] = data.enabled_themes || []
  const changed = JSON.stringify([...draft].sort()) !== JSON.stringify([...orig].sort())

  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader
        breadcrumb={['Configure', 'Themes']}
        title="Themes"
        actions={
          role !== 'support' ? (
            <Button onClick={async () => { const r = await adminFetch('/themes-pdf/rebuild-thumbs', { method: 'POST' }); toast.push(`Cleared ${r.cleared} thumbnails.`, 'ok') }}>
              Clear thumbnail cache
            </Button>
          ) : undefined
        }
      />
      <div className="ops-surface" style={{ padding: '0 18px' }}>
        {data.themes.map((t: any) => {
          const on = draft.includes(t.id)
          const wasOn = orig.includes(t.id)
          return (
            <FormRow key={t.id} label={t.name} help={t.id} dirty={on !== wasOn}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: role === 'support' ? 'default' : 'pointer', paddingTop: 5 }}>
                <input
                  type="checkbox"
                  disabled={role === 'support'}
                  checked={on}
                  onChange={(e) => setDraft((prev) => e.target.checked ? [...prev, t.id] : prev.filter((x) => x !== t.id))}
                />
                <span>{on ? 'Enabled' : 'Disabled'}</span>
              </label>
            </FormRow>
          )
        })}
      </div>
      <DirtySaveBar dirtyCount={changed ? 1 : 0} onDiscard={() => setDraft(orig)} onSave={() => setDiffOpen(true)} />
      {diffOpen && (
        <DiffSaveDialog
          diffs={[{ key: 'enabled_themes', before: orig.length, after: draft.length }]}
          onClose={() => setDiffOpen(false)}
          onConfirm={async () => {
            await adminFetch('/themes-pdf', { method: 'PATCH', body: JSON.stringify({ enabled_themes: draft }) })
            toast.push('Themes saved.', 'ok')
            load()
          }}
        />
      )}
    </div>
  )
}

/* ==================== 10. FEATURE FLAGS (Explicit save!) ==================== */
export function FlagsTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [flags, setFlags] = useState<any[]>([])
  const [draft, setDraft] = useState<Record<string, boolean>>({})
  const [diffOpen, setDiffOpen] = useState(false)

  const load = useCallback(() => {
    adminFetch<any[]>('/feature-flags').then((list) => {
      setFlags(list)
      setDraft(Object.fromEntries(list.map((f) => [f.key, Boolean(f.enabled)])))
    }).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])

  const diffs = flags
    .filter((f) => Boolean(draft[f.key]) !== Boolean(f.enabled))
    .map((f) => ({ key: f.key, before: Boolean(f.enabled), after: Boolean(draft[f.key]) }))

  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader breadcrumb={['Configure', 'Flags']} title="Flags" />
      <div className="ops-surface" style={{ padding: '0 18px' }}>
        {flags.map((f) => (
          <FormRow key={f.key} label={f.key} help={f.description} dirty={Boolean(draft[f.key]) !== Boolean(f.enabled)}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, paddingTop: 5, fontSize: 13 }}>
              <input
                type="checkbox"
                disabled={role === 'support'}
                checked={Boolean(draft[f.key])}
                onChange={(e) => setDraft((prev) => ({ ...prev, [f.key]: e.target.checked }))}
              />
              <span>{draft[f.key] ? 'Enabled' : 'Disabled'}</span>
            </label>
          </FormRow>
        ))}
        {flags.length === 0 && <EmptyState message="No feature flags defined." />}
      </div>
      <DirtySaveBar
        dirtyCount={diffs.length}
        onDiscard={() => setDraft(Object.fromEntries(flags.map((f) => [f.key, Boolean(f.enabled)])))}
        onSave={() => setDiffOpen(true)}
      />
      {diffOpen && (
        <DiffSaveDialog
          diffs={diffs}
          onClose={() => setDiffOpen(false)}
          onConfirm={async () => {
            for (const d of diffs) {
              const meta = flags.find((f) => f.key === d.key)
              await adminFetch(`/feature-flags/${d.key}`, { method: 'PATCH', body: JSON.stringify({ enabled: d.after, role_overrides: meta?.role_overrides }) })
            }
            toast.push(`Updated ${diffs.length} flags.`, 'ok')
            load()
          }}
        />
      )}
    </div>
  )
}

/* ==================== 11. LANDING CONTENT ==================== */
export function LandingTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [orig, setOrig] = useState<any>(null)
  const [draft, setDraft] = useState<any>(null)
  const [diffOpen, setDiffOpen] = useState(false)

  useEffect(() => {
    adminFetch('/landing-content').then((d) => {
      setOrig(d)
      setDraft(d)
    }).catch(() => {})
  }, [])
  if (!draft || !orig) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading content…</div>

  const diffs = (['announcement_banner', 'landing_yaml', 'site_yaml'] as const)
    .filter((k) => draft[k] !== orig[k])
    .map((k) => ({ key: k, before: `${String(orig[k] || '').length} chars`, after: `${String(draft[k] || '').length} chars` }))

  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader breadcrumb={['Configure', 'Landing']} title="Landing" description="Changes are sanitized and versioned on save." />
      <div className="ops-surface" style={{ padding: '0 18px' }}>
        <FormRow label="Announcement banner" help="Optional text shown at the top of the public page." dirty={draft.announcement_banner !== orig.announcement_banner}>
          <Input disabled={role === 'support'} value={draft.announcement_banner || ''} onChange={(e) => setDraft({ ...draft, announcement_banner: e.target.value })} />
        </FormRow>
        <FormRow label="content/landing.yaml" dirty={draft.landing_yaml !== orig.landing_yaml}>
          <Textarea rows={12} disabled={role === 'support'} value={draft.landing_yaml || ''} onChange={(e) => setDraft({ ...draft, landing_yaml: e.target.value })} className="ops-mono" style={{ fontSize: 12 }} />
        </FormRow>
        <FormRow label="config/site.yaml" dirty={draft.site_yaml !== orig.site_yaml}>
          <Textarea rows={10} disabled={role === 'support'} value={draft.site_yaml || ''} onChange={(e) => setDraft({ ...draft, site_yaml: e.target.value })} className="ops-mono" style={{ fontSize: 12 }} />
        </FormRow>
      </div>
      <DirtySaveBar dirtyCount={diffs.length} onDiscard={() => setDraft(orig)} onSave={() => setDiffOpen(true)} />
      {diffOpen && (
        <DiffSaveDialog
          diffs={diffs}
          onClose={() => setDiffOpen(false)}
          onConfirm={async () => {
            await adminFetch('/landing-content', { method: 'PATCH', body: JSON.stringify({ landing_yaml: draft.landing_yaml, site_yaml: draft.site_yaml, announcement_banner: draft.announcement_banner }) })
            setOrig(draft)
            toast.push('Landing content saved.', 'ok')
          }}
        />
      )}
    </div>
  )
}

/* ==================== 12. ACCESS (Explicit save!) ==================== */
export function AccessTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const [draft, setDraft] = useState<any>(null)
  const [cidrText, setCidrText] = useState('')
  const [origCidr, setOrigCidr] = useState('')
  const [newCode, setNewCode] = useState<string | null>(null)
  const [diffOpen, setDiffOpen] = useState(false)

  const load = useCallback(() => {
    adminFetch('/access').then((d) => {
      setData(d)
      setDraft({ ...d.policy })
      const c = (d.policy.ip_allowlist_cidrs || []).join('\n')
      setCidrText(c)
      setOrigCidr(c)
    }).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])
  if (!data || !draft) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading access policy…</div>

  const p = data.policy
  const canEdit = role !== 'support'
  const diffs: { key: string; before: unknown; after: unknown }[] = []
  for (const k of ['registration_mode', 'guest_mode_enabled', 'dual_control_enabled', 'allow_lan'] as const) {
    if (draft[k] !== p[k]) diffs.push({ key: k, before: p[k], after: draft[k] })
  }
  if (cidrText.trim() !== origCidr.trim()) {
    diffs.push({ key: 'ip_allowlist_cidrs', before: origCidr.split('\n').filter(Boolean), after: cidrText.split('\n').map((s) => s.trim()).filter(Boolean) })
  }

  return (
    <div style={{ maxWidth: 1280, display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader breadcrumb={['Safety', 'Access']} title="Access" />

      <div className="ops-surface" style={{ padding: '0 18px' }}>
        <FormRow label="Signup mode" help="Controls who can create a user account." dirty={draft.registration_mode !== p.registration_mode}>
          <Select disabled={!canEdit} value={draft.registration_mode} onChange={(e) => setDraft({ ...draft, registration_mode: e.target.value })} style={{ maxWidth: 260 }}>
            <option value="open">Open</option>
            <option value="invite_only">Invite only</option>
            <option value="closed">Closed</option>
          </Select>
        </FormRow>
        <FormRow label="Guest mode" help="Temporary workspaces are deleted after 24 hours." dirty={Boolean(draft.guest_mode_enabled) !== Boolean(p.guest_mode_enabled)}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, paddingTop: 5 }}>
            <input type="checkbox" disabled={!canEdit} checked={Boolean(draft.guest_mode_enabled)} onChange={(e) => setDraft({ ...draft, guest_mode_enabled: e.target.checked })} />
            <span>{draft.guest_mode_enabled ? 'Enabled' : 'Disabled'}</span>
          </label>
        </FormRow>
        <FormRow label="Dual-control approvals" help="Requires a different admin to approve invited admins when two or more exist." dirty={Boolean(draft.dual_control_enabled) !== Boolean(p.dual_control_enabled)}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, paddingTop: 5 }}>
            <input type="checkbox" disabled={!canEdit} checked={Boolean(draft.dual_control_enabled)} onChange={(e) => setDraft({ ...draft, dual_control_enabled: e.target.checked })} />
            <span>{draft.dual_control_enabled ? 'Required' : 'Optional'}</span>
          </label>
        </FormRow>
        <FormRow label="LAN access" help="Allows connections from other devices on the local network." dirty={Boolean(draft.allow_lan) !== Boolean(p.allow_lan)}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, paddingTop: 5 }}>
            <input type="checkbox" disabled={!canEdit} checked={Boolean(draft.allow_lan)} onChange={(e) => setDraft({ ...draft, allow_lan: e.target.checked })} />
            <span>{draft.allow_lan ? 'Enabled' : 'Localhost only'}</span>
          </label>
        </FormRow>
        <FormRow label="Admin IP allowlist" help="One CIDR per line. Leave blank to allow any permitted interface." dirty={cidrText.trim() !== origCidr.trim()}>
          <Textarea rows={3} disabled={role !== 'owner'} value={cidrText} onChange={(e) => setCidrText(e.target.value)} className="ops-mono" style={{ maxWidth: 340, fontSize: 12 }} />
        </FormRow>
      </div>

      <DirtySaveBar
        dirtyCount={diffs.length}
        onDiscard={() => { setDraft({ ...p }); setCidrText(origCidr) }}
        onSave={() => setDiffOpen(true)}
      />

      <section className="ops-surface" style={{ padding: '14px 18px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: 0 }}>User invite codes</h2>
          {canEdit && (
            <Button size="sm" onClick={async () => { const r = await adminFetch('/user-invites', { method: 'POST', body: JSON.stringify({ label: 'Cohort', max_uses: 10, expires_hours: 72 }) }); setNewCode(r.code); load() }}>
              Create invite code
            </Button>
          )}
        </div>
        {newCode && <div className="ops-mono" style={{ padding: 10, marginBottom: 10, borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-0)', fontSize: 13 }}>{newCode}</div>}
        {(data.user_invites || []).length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>No user invite codes created yet.</div>
        ) : (
          data.user_invites.map((inv: any) => (
            <div key={inv.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '7px 0', borderTop: '1px solid var(--ops-gray-3)', fontSize: 12 }}>
              <span className="ops-mono">{inv.label || 'Invite'} · {inv.used_count}/{inv.max_uses} used · expires {inv.expires_at.slice(0, 10)}</span>
              {!inv.revoked_at && canEdit && <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={async () => { await adminFetch(`/user-invites/${inv.id}`, { method: 'DELETE' }); load() }}>Revoke</button>}
            </div>
          ))
        )}
      </section>

      {diffOpen && (
        <DiffSaveDialog
          diffs={diffs}
          onClose={() => setDiffOpen(false)}
          onConfirm={async () => {
            const patch: Record<string, unknown> = {}
            for (const d of diffs) patch[d.key] = d.after
            await adminFetch('/access', { method: 'PATCH', body: JSON.stringify(patch) })
            toast.push('Access policy saved.', 'ok')
            load()
          }}
        />
      )}
    </div>
  )
}

/* ==================== 13. BACKUPS ==================== */
export function BackupsTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const [pw, setPw] = useState('')
  const [restoreTarget, setRestoreTarget] = useState<any>(null)
  const load = useCallback(() => { adminFetch('/storage').then(setData).catch(() => {}) }, [])
  useEffect(() => { load() }, [load])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading storage…</div>

  const lowDisk = data.disk_free_bytes > 0 && data.disk_free_bytes < 10 * 1024 ** 3

  return (
    <div style={{ maxWidth: 1280, display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader
        breadcrumb={['Safety', 'Backups']}
        title="Backups"
        actions={
          role === 'owner' ? (
            <Button onClick={async () => { const r = await adminFetch('/storage/vacuum', { method: 'POST' }); toast.push(`Database check: ${r.integrity}.`, 'ok') }}>
              Run integrity check
            </Button>
          ) : undefined
        }
      />

      <div className="ops-surface" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))' }}>
        <div style={{ padding: '12px 16px', borderRight: '1px solid var(--ops-gray-3)' }}>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Database</div>
          <div className="ops-mono ops-num" style={{ fontSize: 20, fontWeight: 600 }}>{fmtBytes(data.db_size_bytes)}</div>
        </div>
        <div style={{ padding: '12px 16px', borderRight: '1px solid var(--ops-gray-3)' }}>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Thumbnail cache</div>
          <div className="ops-mono ops-num" style={{ fontSize: 20, fontWeight: 600 }}>{fmtBytes(data.thumbs_cache_bytes)}</div>
        </div>
        <div style={{ padding: '12px 16px' }}>
          <div style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>Disk free</div>
          <div className="ops-mono ops-num" style={{ fontSize: 20, fontWeight: 600, color: lowDisk ? 'var(--ops-warn)' : 'var(--ops-gray-7)' }}>
            {fmtBytes(data.disk_free_bytes)}
          </div>
        </div>
      </div>

      {role !== 'support' && (
        <div className="ops-surface" style={{ padding: '14px 16px', display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
          <Input type="password" value={pw} onChange={(e) => setPw(e.target.value)} aria-label="Optional encryption passphrase" placeholder="Encryption passphrase (optional)" style={{ maxWidth: 280 }} />
          <Button
            variant="primary"
            onClick={async () => {
              try {
                const r = await adminFetch('/backups/create', { method: 'POST', body: JSON.stringify({ passphrase: pw }) })
                setPw('')
                toast.push(`Created ${r.filename}.`, 'ok')
                load()
              } catch (e: any) { toast.push(e.message, 'err') }
            }}
          >
            Create backup
          </Button>
        </div>
      )}

      <section className="ops-surface" style={{ padding: '14px 16px' }}>
        <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 8px 0' }}>Snapshots</h2>
        {(data.backups || []).length === 0 ? (
          <EmptyState message="No backups yet. Create one before upgrading or restoring." />
        ) : (
          data.backups.map((b: any) => (
            <div key={b.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10, padding: '8px 0', borderTop: '1px solid var(--ops-gray-3)', fontSize: 13 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="ops-mono">{b.filename}</span>
                <span className="ops-mono" style={{ fontSize: 12, color: 'var(--ops-gray-5)' }}>{fmtBytes(b.size_bytes)}</span>
                {b.encrypted && <StateBadge label="Encrypted" />}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <RelativeTime iso={b.created_at} />
                {role === 'owner' && (
                  <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={() => setRestoreTarget(b)}>Restore</button>
                )}
              </div>
            </div>
          ))
        )}
      </section>

      {restoreTarget && (
        <ConfirmDangerDialog
          title="Restore backup"
          impact={`Replaces the current database with ${restoreTarget.filename} after taking a pre-restore snapshot.`}
          confirmPhrase={restoreTarget.filename}
          confirmLabel="Restore backup"
          onClose={() => setRestoreTarget(null)}
          onConfirm={async () => {
            try {
              const r = await adminFetch(`/backups/${restoreTarget.id}/restore`, { method: 'POST', body: JSON.stringify({ passphrase: pw }) })
              toast.push(`Restored (${r.pre_restore_snapshot}).`, 'ok')
            } catch (e: any) { toast.push(e.message, 'err') }
          }}
        />
      )}
    </div>
  )
}

/* ==================== 14. EVALS ==================== */
export function EvalsTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [runs, setRuns] = useState<any[]>([])
  const load = useCallback(() => { adminFetch<any[]>('/evals').then(setRuns).catch(() => {}) }, [])
  useEffect(() => { load() }, [load])
  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader
        breadcrumb={['Safety', 'Evals']}
        title="Evals"
        actions={role !== 'support' ? <Button variant="primary" onClick={async () => { await adminFetch('/evals/run', { method: 'POST' }); toast.push('Eval completed.', 'ok'); load() }}>Run eval</Button> : undefined}
      />
      <div className="ops-surface">
        {runs.length === 0 ? (
          <EmptyState message="No eval runs yet. Run an eval to record a baseline score." />
        ) : (
          runs.map((r) => (
            <div key={r.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 14px', borderBottom: '1px solid var(--ops-gray-3)', fontSize: 13 }}>
              <span className="ops-mono">{r.prompt_key} · {r.model}</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span className="ops-mono ops-num" style={{ fontSize: 12 }}>{r.score}% (delta {r.delta})</span>
                <StateBadge label={r.passed ? 'Pass' : 'Fail'} tone={r.passed ? 'ok' : 'err'} />
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  )
}

/* ==================== 15. LOGS / DIAGNOSTICS ==================== */
export function LogsTab() {
  const [data, setData] = useState<any>(null)
  useEffect(() => { adminFetch('/diagnostics').then(setData).catch(() => {}) }, [])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading diagnostics…</div>
  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader
        breadcrumb={['Safety', 'Logs']}
        title="Logs"
        actions={<a href="/admin/api/diagnostics/bundle" className="ops-btn ops-btn-primary" style={{ textDecoration: 'none' }}>Download bundle</a>}
      />
      <pre className="ops-surface ops-mono" style={{ padding: 14, fontSize: 12, color: 'var(--ops-gray-6)', overflow: 'auto', maxHeight: 'calc(100vh - 200px)' }}>
        {JSON.stringify(data, null, 2)}
      </pre>
    </div>
  )
}

/* ==================== 16. SYSTEM SETTINGS (Explicit save + Diff Dialog!) ==================== */
export function SettingsTab({ role }: { role: AdminUser['role'] }) {
  const toast = useToast()
  const [data, setData] = useState<any>(null)
  const [draft, setDraft] = useState<Record<string, any>>({})
  const [diffOpen, setDiffOpen] = useState(false)

  const load = useCallback(() => {
    adminFetch('/system-settings').then((d) => {
      setData(d)
      setDraft({ ...d.settings })
    }).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])
  if (!data) return <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Loading settings…</div>

  const orig = data.settings || {}
  const keys = Object.keys(orig).filter((k) => k !== 'maintenance_mode' && k !== 'lockdown_active')
  const diffs = keys
    .filter((k) => JSON.stringify(draft[k]) !== JSON.stringify(orig[k]))
    .map((k) => ({ key: k, before: orig[k], after: draft[k] }))

  const canEdit = role !== 'support'
  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader
        breadcrumb={['Safety', 'Settings']}
        title="Settings"
        description="Explicit save creates a versioned entry and records a diff in the audit log."
      />

      <div className="ops-surface" style={{ padding: '0 18px' }}>
        {keys.map((k) => {
          const val = draft[k]
          const dirty = JSON.stringify(val) !== JSON.stringify(orig[k])
          const isBool = typeof orig[k] === 'boolean'
          const isNum = typeof orig[k] === 'number'
          const isArrOrObj = typeof orig[k] === 'object' && orig[k] !== null
          const needsRestart = (data.restart_required_keys || []).includes(k)
          return (
            <FormRow key={k} label={k} help={needsRestart ? 'Restart required after changing this value.' : undefined} dirty={dirty}>
              {isBool ? (
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, paddingTop: 5 }}>
                  <input type="checkbox" disabled={!canEdit} checked={Boolean(val)} onChange={(e) => setDraft((p) => ({ ...p, [k]: e.target.checked }))} />
                  <span>{val ? 'Enabled' : 'Disabled'}</span>
                </label>
              ) : isNum ? (
                <Input type="number" disabled={!canEdit} value={val ?? 0} onChange={(e) => setDraft((p) => ({ ...p, [k]: Number(e.target.value) }))} style={{ maxWidth: 220 }} />
              ) : isArrOrObj ? (
                <Textarea
                  rows={2}
                  disabled={!canEdit}
                  className="ops-mono"
                  style={{ fontSize: 12, maxWidth: 420 }}
                  value={typeof val === 'string' ? val : JSON.stringify(val)}
                  onChange={(e) => {
                    try { setDraft((p) => ({ ...p, [k]: JSON.parse(e.target.value) })) }
                    catch { setDraft((p) => ({ ...p, [k]: e.target.value })) }
                  }}
                />
              ) : (
                <Input disabled={!canEdit} value={val ?? ''} onChange={(e) => setDraft((p) => ({ ...p, [k]: e.target.value }))} style={{ maxWidth: 380 }} />
              )}
            </FormRow>
          )
        })}
      </div>

      <DirtySaveBar dirtyCount={diffs.length} onDiscard={() => setDraft({ ...orig })} onSave={() => setDiffOpen(true)} />

      <section className="ops-surface" style={{ padding: '14px 18px', marginTop: 20 }}>
        <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 8px 0' }}>Version history</h2>
        {(data.versions || []).length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>No previous revisions recorded.</div>
        ) : (
          data.versions.map((v: any) => (
            <div key={v.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '7px 0', borderTop: '1px solid var(--ops-gray-3)', fontSize: 12 }}>
              <span className="ops-mono">v{v.version_num} · {v.summary} · {v.created_by}</span>
              {role === 'owner' && (
                <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={async () => { try { await adminFetch('/system-settings/rollback', { method: 'POST', body: JSON.stringify({ version_id: v.id }) }); toast.push(`Rolled back to v${v.version_num}.`, 'ok'); load() } catch (e: any) { toast.push(e.message, 'err') } }}>
                  Rollback
                </button>
              )}
            </div>
          ))
        )}
      </section>

      {canEdit && (
        <DangerZone>
          <DangerRow
            title={orig.maintenance_mode ? 'Disable maintenance mode' : 'Enable maintenance mode'}
            description="Blocks new jobs while letting running jobs finish."
            actionLabel={orig.maintenance_mode ? 'Disable maintenance' : 'Enable maintenance'}
            onAction={async () => {
              try {
                await adminFetch('/maintenance', { method: 'POST', body: JSON.stringify({ enabled: !orig.maintenance_mode }) })
                toast.push(orig.maintenance_mode ? 'Maintenance disabled.' : 'Maintenance enabled.', 'ok')
                load()
              } catch (e: any) { toast.push(e.message, 'err') }
            }}
          />
        </DangerZone>
      )}

      {diffOpen && (
        <DiffSaveDialog
          diffs={diffs}
          onClose={() => setDiffOpen(false)}
          onConfirm={async () => {
            const patch: Record<string, any> = {}
            for (const d of diffs) patch[d.key] = d.after
            await adminFetch('/system-settings', { method: 'PATCH', body: JSON.stringify(patch) })
            toast.push(`Saved ${diffs.length} settings.`, 'ok')
            load()
          }}
        />
      )}
    </div>
  )
}

/* ==================== 17. MY ACCOUNT ==================== */
export function MyAccountTab({ admin }: { admin: AdminUser }) {
  const toast = useToast()
  const [me, setMe] = useState<any>(null)
  const [sessions, setSessions] = useState<any[]>([])
  const [audit, setAudit] = useState<any[]>([])
  const [codes, setCodes] = useState<string[] | null>(null)
  const [qr, setQr] = useState<any>(null)
  const [totpVerify, setTotpVerify] = useState('')

  const load = useCallback(() => {
    adminFetch('/auth/me').then(setMe).catch(() => {})
    adminFetch<any[]>('/auth/sessions').then(setSessions).catch(() => {})
    adminFetch<any[]>('/auth/my-audit').then(setAudit).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load])

  return (
    <div style={{ maxWidth: 1280, display: 'flex', flexDirection: 'column', gap: 18 }}>
      <PageHeader breadcrumb={['Safety', 'My account']} title={`My account (@${admin.username})`} description={`Role: ${admin.role}.`} />

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: 16 }}>
        <section className="ops-surface" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: 0 }}>Two-factor authentication</h2>
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>Unused backup codes: <span className="ops-mono">{me?.remaining_backup_codes ?? '—'}</span></div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <Button variant="primary" size="sm" onClick={async () => { try { const r = await adminFetch('/auth/backup-codes/regenerate', { method: 'POST' }); setCodes(r.backup_codes); load() } catch (e: any) { toast.push(e.message, 'err') } }}>Regenerate backup codes</Button>
            <Button size="sm" onClick={async () => { try { setQr(await adminFetch('/auth/totp/init-rotate', { method: 'POST' })) } catch (e: any) { toast.push(e.message, 'err') } }}>Rotate authenticator</Button>
          </div>
          {codes && (
            <div className="ops-mono" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, padding: 10, borderRadius: 4, border: '1px solid var(--ops-gray-3)', background: 'var(--ops-gray-0)', fontSize: 12 }}>
              {codes.map((c) => <div key={c}>{c}</div>)}
            </div>
          )}
          {qr && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, paddingTop: 8, borderTop: '1px solid var(--ops-gray-3)' }}>
              <img src={qr.qr_data_url} alt="Authenticator QR code" style={{ width: 128, height: 128, background: '#fff', padding: 4, border: '1px solid var(--ops-gray-3)', borderRadius: 4 }} />
              <div style={{ display: 'flex', gap: 8 }}>
                <Input value={totpVerify} onChange={(e) => setTotpVerify(e.target.value)} aria-label="6-digit code" style={{ maxWidth: 150 }} className="ops-mono" />
                <Button variant="primary" size="sm" onClick={async () => { await adminFetch('/auth/totp/confirm-rotate', { method: 'POST', body: JSON.stringify({ totp_handle: qr.totp_handle, totp_code: totpVerify }) }); setQr(null); toast.push('Authenticator rotated.', 'ok') }}>Confirm</Button>
              </div>
            </div>
          )}
        </section>

        <section className="ops-surface" style={{ padding: 16 }}>
          <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 10px 0' }}>Active sessions</h2>
          {sessions.map((s) => (
            <div key={s.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '7px 0', borderTop: '1px solid var(--ops-gray-3)', fontSize: 12 }}>
              <span className="ops-mono">{s.ip_addr}{s.is_current ? ' (current)' : ''}</span>
              {!s.is_current && <button type="button" className="ops-link" style={{ fontSize: 12 }} onClick={async () => { await adminFetch(`/auth/sessions/${s.id}`, { method: 'DELETE' }); load() }}>Revoke</button>}
            </div>
          ))}
        </section>
      </div>

      <section className="ops-surface" style={{ padding: 16 }}>
        <h2 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 8px 0' }}>Personal audit trail</h2>
        {audit.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--ops-gray-5)' }}>No recent actions.</div>
        ) : (
          audit.slice(0, 15).map((a) => (
            <div key={a.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderTop: '1px solid var(--ops-gray-3)', fontSize: 12 }}>
              <span className="ops-mono">{a.action}</span>
              <span className="ops-mono" style={{ color: 'var(--ops-gray-5)' }}>{a.ip_addr} · <RelativeTime iso={a.ts} /></span>
            </div>
          ))
        )}
      </section>
    </div>
  )
}
