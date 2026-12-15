import '../practice.css'
import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { Navigate } from 'react-router-dom'
import { api, errorMessage, withAccess } from '../../api/client'
import { useSession } from '../auth/session'
import { eventTime } from '../learning/presentation'

const tabs = [
  ['users', 'Accounts'], ['documents', 'Uploads'], ['ai-usage', 'AI usage'], ['reports', 'Reports'], ['settings', 'Settings'],
] as const
type Tab = typeof tabs[number][0]
type Row = Record<string, string | number | boolean | null>
const titles: Record<string, string> = {
  users: 'Accounts', sources: 'Uploads', quiz_attempts: 'Quiz attempts', flashcard_decks: 'Flashcard decks',
  ai_calls: 'AI requests', reports: 'Reports',
}

export default function Admin() {
  const { user } = useSession()
  const cache = useQueryClient()
  const root = ['admin', user?.id]
  const authorized = user?.role === 'admin'
  const [tab, setTab] = useState<Tab>('users')
  const [page, setPage] = useState(1)
  const [resolved, setResolved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const summary = useQuery({ queryKey: [...root, 'stats'], enabled: authorized, retry: false, queryFn: async () =>
    (await withAccess(() => api.get<Record<string, number>>('/admin/statistics'))).data })
  const list = useQuery({ queryKey: [...root, tab, page, resolved], enabled: authorized && tab !== 'settings', retry: false, queryFn: async () =>
    (await withAccess(() => api.get<{ items: Row[]; has_more: boolean }>('/admin/' + tab, { params: { page, resolved } }))).data })
  const settings = useQuery({ queryKey: [...root, 'settings'], enabled: authorized && tab === 'settings', retry: false, queryFn: async () =>
    (await withAccess(() => api.get<{ registration_open: boolean }>('/admin/settings'))).data })

  if (!authorized) return <Navigate to="/app" replace />
  async function change(path: string, body: Row) {
    setError('')
    setBusy(true)
    try {
      await withAccess(() => api.patch('/admin/' + path, body))
      await cache.invalidateQueries({ queryKey: root })
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  function rowData(row: Row) {
    const id = String(row.id)
    const when = typeof row.created_at === 'string' ? eventTime(row.created_at) : ''
    if (tab === 'users') return <><strong>{row.email}</strong><small>{row.role} · {row.disabled_at ? 'Disabled' : 'Active'} · {when}</small>
      {row.role === 'student' && <button className="button quiet" disabled={busy} onClick={() => void change('users/' + id, { disabled: !row.disabled_at })}>
        {row.disabled_at ? 'Reactivate account' : 'Disable account'}</button>}</>
    if (tab === 'documents') return <><strong>{row.filename}</strong><small>{row.source_type} · {row.status} · {when}</small></>
    if (tab === 'ai-usage') return <><strong>{String(row.operation).replaceAll('_', ' ')}</strong>
      <small>{row.provider} · {row.model} · {row.latency_ms} ms · {row.error_code || 'Completed'}</small></>
    return <><strong>{row.reason}</strong><p>{row.text}</p><small>{when}</small>
      <button className="button quiet" disabled={busy} onClick={() => void change('reports/' + id, { resolved: !row.resolved })}>
        {row.resolved ? 'Reopen report' : 'Resolve report'}</button></>
  }

  return <section className="practice-page"><header className="practice-heading"><div><h1>Administration</h1>
    <p className="subdued">Review accounts, source processing, AI usage, and reported answers.</p></div></header>
    {summary.data && <dl className="admin-stats">{Object.entries(summary.data).map(([name, amount]) =>
      <div className="practice-panel" key={name}><dt>{titles[name] ?? name}</dt><dd>{amount}</dd></div>)}</dl>}
    <section className="practice-panel">
      <div className="practice-modes" role="group" aria-label="Administration view">{tabs.map(([value, label]) =>
        <button key={value} aria-pressed={value === tab} onClick={() => { setTab(value); setPage(1); setError('') }}>{label}</button>)}</div>
      {tab === 'reports' && <label className="admin-toggle"><input type="checkbox" checked={resolved} onChange={(event) => {
        setResolved(event.target.checked); setPage(1)
      }} />Show resolved reports</label>}
      {error && <div role="alert" className="notice warning">{error}</div>}
      {(summary.isError || list.isError && tab !== 'settings' || settings.isError && tab === 'settings') &&
        <div role="alert" className="notice warning">{errorMessage(summary.error || list.error || settings.error)}
          <button className="text-link" onClick={() => { void cache.invalidateQueries({ queryKey: root }) }}>Try again</button></div>}
      {tab === 'settings' ? settings.isPending ? <p role="status">Loading settings…</p> : settings.data && <label className="admin-toggle">
        <input type="checkbox" checked={settings.data.registration_open} disabled={busy}
          onChange={(event) => void change('settings', { registration_open: event.target.checked })} />Allow new accounts</label>
        : list.isPending ? <p role="status">Loading records…</p> : <>
          {list.data?.items.length === 0 && <p className="practice-empty">There are no records in this view.</p>}
          <ul className="admin-records">{list.data?.items.map((row) => <li key={String(row.id)}>{rowData(row)}</li>)}</ul>
          {(page > 1 || list.data?.has_more) && <div className="practice-pagination">
            <button className="icon-button" aria-label="Previous records" disabled={page === 1} onClick={() => setPage(page - 1)}><ArrowLeft size={18} /></button>
            <span>Page {page}</span><button className="icon-button" aria-label="More records" disabled={!list.data?.has_more}
              onClick={() => setPage(page + 1)}><ArrowRight size={18} /></button>
          </div>}
        </>}
    </section>
  </section>
}
