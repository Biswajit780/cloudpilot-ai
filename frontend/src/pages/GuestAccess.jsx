import { useCallback, useEffect, useState } from 'react'
import {
  KeyRound, Plus, RefreshCw, Save, X, Copy, ShieldCheck,
  Clock, Ban, Pencil, CheckCircle2,
} from 'lucide-react'
import {
  getGuests, createGuest, updateGuest,
  revokeGuest, regenerateGuestKey,
} from '../services/api'

const MODULES = [
  ['dashboard', 'Dashboard'],
  ['servers', 'Servers'],
  ['services', 'Services'],
  ['forecasting', 'Forecasting'],
  ['network', 'Network'],
  ['incidents', 'Incidents'],
  ['operations', 'Operations'],
  ['notifications', 'Notifications'],
  ['logs', 'Logs'],
  ['observability', 'Observability'],
  ['infrastructure', 'Infrastructure'],
  ['security', 'Security'],
]

function dateInput(value) {
  if (!value) return ''
  const date = new Date(value)
  const offset = date.getTimezoneOffset()
  return new Date(date.getTime() - offset * 60000)
    .toISOString().slice(0, 16)
}

function defaultForm() {
  const start = new Date(Date.now() + 60000)
  const expiry = new Date(Date.now() + 24 * 60 * 60 * 1000)

  return {
    display_name: '',
    description: '',
    starts_at: dateInput(start),
    expires_at: dateInput(expiry),
    permissions: [],
  }
}

function GuestAccess({ admin }) {
  const [guests, setGuests] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(defaultForm)
  const [generatedKey, setGeneratedKey] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await getGuests()
      setGuests(result.guests || [])
    } catch (err) {
      setError(err.message || 'Unable to load guest accounts.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0)
    return () => window.clearTimeout(timer)
  }, [load])

  function beginCreate() {
    setEditing(null)
    setForm(defaultForm())
    setFormOpen(true)
    setGeneratedKey('')
    setError('')
  }

  function beginEdit(guest) {
    setEditing(guest)
    setForm({
      display_name: guest.display_name,
      description: guest.description || '',
      starts_at: dateInput(guest.starts_at),
      expires_at: dateInput(guest.expires_at),
      permissions: guest.permissions || [],
    })
    setFormOpen(true)
    setGeneratedKey('')
    setError('')
  }

  function togglePermission(permission) {
    setForm(current => ({
      ...current,
      permissions: current.permissions.includes(permission)
        ? current.permissions.filter(item => item !== permission)
        : [...current.permissions, permission].sort(),
    }))
  }

  async function saveGuest(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')

    try {
      const payload = {
        ...form,
        starts_at: new Date(form.starts_at).toISOString(),
        expires_at: new Date(form.expires_at).toISOString(),
      }

      if (editing) {
        await updateGuest(editing.guest_id, payload)
        setNotice(`Updated guest access for ${form.display_name}.`)
      } else {
        const result = await createGuest(payload)
        setGeneratedKey(result.access_key || '')
        setNotice('Guest access created. Copy the key now.')
      }

      setFormOpen(false)
      await load()
    } catch (err) {
      setError(err.message || 'Unable to save guest access.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRevoke(guest) {
    if (!window.confirm(`Revoke access for ${guest.display_name}? Existing sessions will be invalidated.`)) return

    setBusy(true)
    setError('')
    try {
      await revokeGuest(guest.guest_id)
      setNotice(`Revoked access for ${guest.display_name}.`)
      await load()
    } catch (err) {
      setError(err.message || 'Unable to revoke guest.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRegenerate(guest) {
    if (!window.confirm(`Regenerate the access key for ${guest.display_name}? The old key will stop working.`)) return

    setBusy(true)
    setError('')
    setGeneratedKey('')
    try {
      const result = await regenerateGuestKey(guest.guest_id)
      setGeneratedKey(result.access_key || '')
      setNotice('New access key generated. Copy it now.')
      await load()
    } catch (err) {
      setError(err.message || 'Unable to regenerate access key.')
    } finally {
      setBusy(false)
    }
  }

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(generatedKey)
      setNotice('Access key copied.')
    } catch {
      setError('Clipboard access failed. Select and copy the key manually.')
    }
  }

  if (admin?.role !== 'SUPER_ADMIN') {
    return (
      <div className="cp-card p-6 text-red-400">
        You do not have permission to manage guest access.
      </div>
    )
  }

  const statusStyle = {
    ACTIVE: 'text-emerald-400 bg-emerald-500/10',
    SCHEDULED: 'text-blue-400 bg-blue-500/10',
    EXPIRED: 'text-amber-400 bg-amber-500/10',
    REVOKED: 'text-red-400 bg-red-500/10',
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Guest Access</h1>
          <p className="mt-1 text-sm text-slate-400">
            Create temporary, permission-limited access for external users.
          </p>
        </div>

        <div className="flex gap-2">
          <button
            onClick={() => void load()}
            disabled={loading || busy}
            className="cp-button-secondary flex items-center gap-2"
          >
            <RefreshCw size={16} /> Refresh
          </button>
          <button
            onClick={beginCreate}
            className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
          >
            <Plus size={17} /> Create Guest
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {notice && (
        <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      {generatedKey && (
        <section className="rounded-xl border border-cyan-500/30 bg-cyan-500/5 p-5">
          <div className="flex items-center gap-2 text-cyan-300">
            <KeyRound size={19} />
            <h2 className="font-semibold">Guest Access Key</h2>
          </div>
          <p className="mt-2 text-xs text-slate-400">
            This key is shown only once. Copy and securely share it with the guest.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <input
              readOnly
              value={generatedKey}
              className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white"
            />
            <button
              onClick={() => void copyKey()}
              className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950"
            >
              <Copy size={16} /> Copy
            </button>
            <button
              onClick={() => setGeneratedKey('')}
              className="rounded-lg border border-slate-700 px-3 py-2 text-slate-300"
              aria-label="Close access key"
            >
              <X size={17} />
            </button>
          </div>
        </section>
      )}

      {formOpen && (
        <form onSubmit={saveGuest} className="cp-card space-y-5 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white">
              {editing ? 'Edit Guest Access' : 'Create Guest Access'}
            </h2>
            <button type="button" onClick={() => setFormOpen(false)} className="text-slate-400 hover:text-white">
              <X size={19} />
            </button>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-sm text-slate-300">
              Guest name
              <input
                required
                maxLength={100}
                value={form.display_name}
                onChange={e => setForm({ ...form, display_name: e.target.value })}
                className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </label>

            <label className="text-sm text-slate-300">
              Description
              <input
                maxLength={500}
                value={form.description}
                onChange={e => setForm({ ...form, description: e.target.value })}
                className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </label>

            <label className="text-sm text-slate-300">
              Access starts
              <input
                type="datetime-local"
                required
                value={form.starts_at}
                onChange={e => setForm({ ...form, starts_at: e.target.value })}
                className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </label>

            <label className="text-sm text-slate-300">
              Access expires
              <input
                type="datetime-local"
                required
                min={form.starts_at}
                value={form.expires_at}
                onChange={e => setForm({ ...form, expires_at: e.target.value })}
                className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              />
            </label>
          </div>

          <div>
            <h3 className="mb-3 text-sm font-semibold text-white">Module permissions</h3>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {MODULES.map(([module, label]) => (
                <div key={module} className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
                  <p className="mb-2 text-sm font-medium text-slate-200">{label}</p>
                  {['read', 'write'].map(action => {
                    const permission = `${module}:${action}`
                    return (
                      <label key={action} className="mr-4 inline-flex items-center gap-2 text-xs text-slate-400">
                        <input
                          type="checkbox"
                          checked={form.permissions.includes(permission)}
                          onChange={() => togglePermission(permission)}
                          className="accent-cyan-500"
                        />
                        {action === 'read' ? 'Read' : 'Write'}
                      </label>
                    )
                  })}
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
            >
              Cancel
            </button>
            <button
              disabled={busy}
              className="flex items-center gap-2 rounded-lg bg-cyan-500 px-5 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50"
            >
              <Save size={16} /> {busy ? 'Saving...' : editing ? 'Save Changes' : 'Create Guest'}
            </button>
          </div>
        </form>
      )}

      <section className="cp-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <h2 className="font-semibold text-white">Guest Accounts</h2>
          <span className="text-xs text-slate-500">{guests.length} total</span>
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-slate-400">Loading guest accounts...</div>
        ) : guests.length === 0 ? (
          <div className="p-10 text-center">
            <ShieldCheck className="mx-auto mb-3 text-slate-500" size={30} />
            <p className="font-medium text-white">No guest accounts yet</p>
            <p className="mt-1 text-sm text-slate-400">Create a temporary account to provide controlled access.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Guest</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Access window</th>
                  <th className="px-5 py-3">Permissions</th>
                  <th className="px-5 py-3">Last login</th>
                  <th className="px-5 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {guests.map(guest => {
                  const status = guest.effective_status || guest.status
                  return (
                    <tr key={guest.guest_id} className="hover:bg-slate-800/30">
                      <td className="px-5 py-4">
                        <p className="font-medium text-white">{guest.display_name}</p>
                        <p className="mt-1 text-xs text-slate-500">{guest.description}</p>
                      </td>
                      <td className="px-5 py-4">
                        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${statusStyle[status] || 'text-slate-400 bg-slate-800'}`}>
                          {status}
                        </span>
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-400">
                        <p><Clock size={12} className="mr-1 inline" />{new Date(guest.starts_at).toLocaleString()}</p>
                        <p className="mt-1">Until {new Date(guest.expires_at).toLocaleString()}</p>
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-400">
                        {(guest.permissions || []).length
                          ? guest.permissions.join(', ')
                          : 'No permissions'}
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-400">
                        {guest.last_login ? new Date(guest.last_login).toLocaleString() : 'Never'}
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-2">
                          <button
                            title="Edit guest"
                            onClick={() => beginEdit(guest)}
                            className="rounded-lg border border-slate-700 p-2 text-slate-300 hover:text-cyan-300"
                          >
                            <Pencil size={15} />
                          </button>
                          {status === 'ACTIVE' && (
                            <>
                              <button
                                title="Regenerate key"
                                onClick={() => void handleRegenerate(guest)}
                                disabled={busy}
                                className="rounded-lg border border-slate-700 p-2 text-slate-300 hover:text-cyan-300"
                              >
                                <KeyRound size={15} />
                              </button>
                              <button
                                title="Revoke access"
                                onClick={() => void handleRevoke(guest)}
                                disabled={busy}
                                className="rounded-lg border border-red-500/20 p-2 text-red-400 hover:bg-red-500/10"
                              >
                                <Ban size={15} />
                              </button>
                            </>
                          )}
                          {status === 'REVOKED' && (
                            <span title="Access revoked" className="text-red-400">
                              <Ban size={16} />
                            </span>
                          )}
                          {status === 'EXPIRED' && (
                            <span title="Access expired" className="text-amber-400">
                              <CheckCircle2 size={16} />
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}

export default GuestAccess
