import { useCallback, useEffect, useState } from 'react'
import {
  Trash2, RefreshCw, RotateCcw, ShieldAlert, Users, UsersRound,
  Clock3, CalendarDays,
} from 'lucide-react'
import {
  getRecycleBin,
  restoreRecycleBinUser,
  restoreRecycleBinGroup,
  purgeRecycleBinUser,
  purgeRecycleBinGroup,
} from '../services/api'

function formatDate(value) {
  if (!value) return 'Unknown'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function RecycleBin({ admin }) {
  const [data, setData] = useState({ users: [], groups: [], retention_days: 60 })
  const [tab, setTab] = useState('users')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true)
    setError('')
    try {
      const result = await getRecycleBin()
      setData({
        users: Array.isArray(result.users) ? result.users : [],
        groups: Array.isArray(result.groups) ? result.groups : [],
        retention_days: result.retention_days || 60,
      })
    } catch (err) {
      setError(err.message || 'Unable to load the Recycle Bin.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      load()
    }, 0)

    return () => window.clearTimeout(timer)
  }, [load])

  if (admin?.role !== 'SUPER_ADMIN') {
    return (
      <section className="cp-card p-6 text-center">
        <ShieldAlert size={30} className="mx-auto mb-3 text-red-400" />
        <h2 className="font-semibold text-white">Access restricted</h2>
        <p className="mt-2 text-sm text-slate-400">
          Only the Super Admin can access the Recycle Bin.
        </p>
      </section>
    )
  }

  const items = tab === 'users' ? data.users : data.groups

  async function restore(item) {
    const label = tab === 'users' ? 'user' : 'group'
    if (!window.confirm(
      `Restore ${label} "${item.name || item.id}"? ${tab === 'users' ? 'The account will remain disabled until explicitly activated.' : 'Its saved memberships and permissions will be retained.'}`
    )) return

    const key = `${tab}:${item.id}`
    setBusy(key)
    setError('')
    setNotice('')
    try {
      if (tab === 'users') await restoreRecycleBinUser(item.id)
      else await restoreRecycleBinGroup(item.id)
      setNotice(`${label} "${item.name || item.id}" restored successfully.`)
      await load(false)
    } catch (err) {
      setError(err.message || `Unable to restore ${label}.`)
    } finally {
      setBusy('')
    }
  }

  async function purge(item) {
    const label = tab === 'users' ? 'user' : 'group'
    if (!window.confirm(
      `PERMANENTLY DELETE "${item.name || item.id}"? This cannot be undone and all retained account/group data will be removed.`
    )) return

    const key = `${tab}:${item.id}`
    setBusy(key)
    setError('')
    setNotice('')
    try {
      if (tab === 'users') await purgeRecycleBinUser(item.id)
      else await purgeRecycleBinGroup(item.id)
      setNotice(`"${item.name || item.id}" permanently deleted.`)
      await load(false)
    } catch (err) {
      setError(err.message || `Unable to permanently delete ${label}.`)
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-5">
      <section className="cp-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-2 flex items-center gap-2 text-cyan-400">
              <Trash2 size={20} />
              <span className="text-xs font-bold uppercase tracking-widest">Administration</span>
            </div>
            <h2 className="text-2xl font-bold text-white">Recycle Bin</h2>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">
              Deleted accounts and groups are retained for {data.retention_days} days.
              Restore them before expiry or permanently delete them.
            </p>
          </div>
          <button
            type="button"
            onClick={() => load()}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </section>

      {error && (
        <section className="cp-card flex flex-wrap items-center justify-between gap-3 border border-red-500/30 p-4">
          <p className="text-sm text-red-400">{error}</p>
          <button onClick={() => load()} className="text-sm text-cyan-400">Retry</button>
        </section>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setTab('users')}
          className={`flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium ${tab === 'users' ? 'bg-cyan-500 text-slate-950' : 'border border-slate-700 text-slate-300 hover:bg-slate-800'}`}
        >
          <Users size={16} /> Deleted Users ({data.users.length})
        </button>
        <button
          onClick={() => setTab('groups')}
          className={`flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium ${tab === 'groups' ? 'bg-cyan-500 text-slate-950' : 'border border-slate-700 text-slate-300 hover:bg-slate-800'}`}
        >
          <UsersRound size={16} /> Deleted Groups ({data.groups.length})
        </button>
      </div>

      <section className="cp-card overflow-hidden">
        <div className="border-b border-slate-800 p-5">
          <h3 className="font-semibold text-white">
            {tab === 'users' ? 'Deleted user accounts' : 'Deleted groups'}
          </h3>
        </div>

        {loading ? (
          <div className="space-y-3 p-5">
            {[1, 2, 3].map((item) => (
              <div key={item} className="h-16 animate-pulse rounded-lg bg-slate-800/70" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="flex min-h-48 flex-col items-center justify-center p-6 text-center">
            <Trash2 size={30} className="mb-3 text-slate-600" />
            <p className="font-medium text-slate-300">Recycle Bin is empty</p>
            <p className="mt-1 text-sm text-slate-500">
              Deleted {tab} will appear here for up to 60 days.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-800">
            {items.map((item) => {
              const key = `${tab}:${item.id}`
              return (
                <article key={item.id} className="flex flex-col justify-between gap-4 p-5 lg:flex-row lg:items-center">
                  <div className="min-w-0">
                    <h4 className="break-all font-semibold text-white">{item.name || item.id}</h4>
                    <p className="mt-1 break-all text-xs text-cyan-400">{item.id}</p>
                    {item.role && <p className="mt-1 text-xs text-slate-400">Role: {item.role}</p>}
                    <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-400">
                      <span className="flex items-center gap-1.5">
                        <CalendarDays size={13} /> Deleted: {formatDate(item.deleted_at)}
                      </span>
                      <span>Deleted by: {item.deleted_by || 'Unknown'}</span>
                      <span className="flex items-center gap-1.5">
                        <Clock3 size={13} />
                        {item.remaining_days} day(s) remaining
                      </span>
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-2">
                    <button
                      disabled={Boolean(busy)}
                      onClick={() => restore(item)}
                      className="flex items-center gap-2 rounded-lg border border-emerald-500/30 px-3 py-2 text-sm text-emerald-400 hover:bg-emerald-500/10 disabled:opacity-40"
                    >
                      <RotateCcw size={15} /> Restore
                    </button>
                    <button
                      disabled={Boolean(busy)}
                      onClick={() => purge(item)}
                      className="flex items-center gap-2 rounded-lg border border-red-500/30 px-3 py-2 text-sm text-red-400 hover:bg-red-500/10 disabled:opacity-40"
                    >
                      <Trash2 size={15} /> Delete permanently
                    </button>
                    {busy === key && <span className="self-center text-xs text-slate-500">Working...</span>}
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}

export default RecycleBin
