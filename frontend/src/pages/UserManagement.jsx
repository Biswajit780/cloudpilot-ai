import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Users, UserPlus, RefreshCw, Shield, KeyRound, Ban, CheckCircle2,
  RotateCcw, Eye, X, Save, Trash2,
} from 'lucide-react'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'
import {
  getRbacUsers, createRbacUser, updateRbacUser, setRbacUserStatus,
  resetRbacUserPassword, revokeRbacUserSessions, getRbacUserAuditEvents,
  deleteRbacUser,
} from '../services/api'

const MODULES = [
  ['dashboard', 'Dashboard'],
  ['servers', 'Servers & Fleet Capacity'],
  ['services', 'Services'],
  ['forecasting', 'Forecasting'],
  ['network', 'Network'],
  ['incidents', 'Incidents'],
  ['operations', 'Operations Intelligence'],
  ['notifications', 'Notifications'],
  ['logs', 'Logs'],
  ['observability', 'Observability'],
  ['infrastructure', 'Infrastructure'],
  ['security', 'Security'],
]

const ACTIONS = ['read', 'write']
const emptyPermissions = () => []

function PermissionPicker({ value, onChange }) {
  const selected = new Set(value || [])
  function toggle(permission) {
    const next = new Set(selected)
    if (next.has(permission)) next.delete(permission)
    else next.add(permission)
    onChange([...next].sort())
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {MODULES.map(([module, label]) => (
        <div key={module} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
          <p className="mb-2 text-sm font-medium text-slate-200">{label}</p>
          <div className="flex gap-4">
            {ACTIONS.map((action) => {
              const permission = `${module}:${action}`
              return (
                <label key={permission} className="flex items-center gap-2 text-xs text-slate-400">
                  <input type="checkbox" checked={selected.has(permission)} onChange={() => toggle(permission)} />
                  {action}
                </label>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}

function UserManagement({ admin }) {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showCreate, setShowCreate] = useState(false)
  const [editing, setEditing] = useState(null)
  const [audit, setAudit] = useState(null)
  const [form, setForm] = useState({
    display_name: '', password: '', role: 'USER', permissions: emptyPermissions(),
  })

  const isSuperAdmin = admin?.role === 'SUPER_ADMIN'
  const canManage = isSuperAdmin || admin?.role === 'OWNER'
  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true)
    try {
      const result = await getRbacUsers()
      setUsers(result.users || [])
      setError('')
    } catch (err) {
      setError(err.message || 'Unable to load user accounts.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load(false)
    }, 0)
    return () => window.clearTimeout(timer)
  }, [load])


  const activeCount = useMemo(() => users.filter((user) => user.status === 'ACTIVE').length, [users])
  const userPagination = useCloudPilotPagination(users, 10)

  function beginCreate() {
    setForm({ display_name: '', password: '', role: 'USER', permissions: [] })
    setEditing(null)
    setShowCreate(true)
    setError('')
    setNotice('')
  }

  function beginEdit(user) {
    setEditing(user)
    setForm({
      display_name: user.display_name,
      password: '',
      role: user.role,
      permissions: user.permissions || [],
    })
    setShowCreate(true)
    setError('')
    setNotice('')
  }

  async function submitUser(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (editing) {
        await updateRbacUser(editing.user_id, {
          display_name: form.display_name,
          permissions: form.permissions,
        })
        setNotice(`Updated ${editing.user_id}.`)
      } else {
        const result = await createRbacUser({
          display_name: form.display_name,
          password: form.password,
          role: form.role,
          permissions: form.permissions,
        })
        setNotice(`Created account ${result.user_id || result.user?.user_id || 'successfully'}. Save the generated user ID shown in the user list.`)
      }
      setShowCreate(false)
      await load()
    } catch (err) {
      setError(err.message || 'Unable to save user.')
    } finally {
      setBusy(false)
    }
  }

  async function toggleStatus(user) {
    const active = user.status !== 'ACTIVE'
    if (!window.confirm(`${active ? 'Activate' : 'Deactivate'} ${user.user_id}?`)) return
    setBusy(true)
    setError('')
    try {
      await setRbacUserStatus(user.user_id, active)
      setNotice(`${user.user_id} ${active ? 'activated' : 'deactivated'}.`)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function resetPassword(user) {
    const password = window.prompt(`Enter a new password for ${user.user_id} (minimum 12 characters):`)
    if (password === null) return
    if (password.length < 12) {
      setError('Password must contain at least 12 characters.')
      return
    }
    setBusy(true)
    try {
      await resetRbacUserPassword(user.user_id, password)
      setNotice(`Password reset for ${user.user_id}.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function revokeSessions(user) {
    if (!window.confirm(`Revoke all active sessions for ${user.user_id}?`)) return
    setBusy(true)
    try {
      await revokeRbacUserSessions(user.user_id)
      setNotice(`Sessions revoked for ${user.user_id}.`)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function removeUser(user) {
    if (!window.confirm(
      `Move ${user.user_id} to the Recycle Bin? The account will lose access immediately and can be restored by the Super Admin within 60 days.`
    )) return

    setBusy(true)
    setError('')
    try {
      await deleteRbacUser(user.user_id)
      setNotice(`${user.user_id} moved to the Recycle Bin.`)
      await load()
    } catch (err) {
      setError(err.message || 'Unable to delete user.')
    } finally {
      setBusy(false)
    }
  }

  async function viewAudit(user) {
    setAudit({ user, loading: true, data: null })
    try {
      const data = await getRbacUserAuditEvents(user.user_id)
      setAudit({ user, loading: false, data })
    } catch (err) {
      setAudit({ user, loading: false, error: err.message })
    }
  }

  if (!canManage) {
    return <div className="cp-card p-6 text-slate-300">You do not have permission to manage users.</div>
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-cyan-400"><Users size={22} /><span className="text-xs font-semibold tracking-widest">ACCESS CONTROL</span></div>
          <h2 className="mt-2 text-2xl font-bold text-white">User Management</h2>
          <p className="mt-1 text-sm text-slate-400">Manage accounts, delegated access and user sessions.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={load} className="cp-button-secondary flex items-center gap-2"><RefreshCw size={16} /> Refresh</button>
          <button onClick={beginCreate} className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"><UserPlus size={16} /> Create User</button>
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">{notice}</div>}

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="cp-card p-5"><p className="text-sm text-slate-400">Managed accounts</p><p className="mt-2 text-3xl font-bold text-white">{users.length}</p></div>
        <div className="cp-card p-5"><p className="text-sm text-slate-400">Active accounts</p><p className="mt-2 text-3xl font-bold text-emerald-400">{activeCount}</p></div>
        <div className="cp-card p-5"><p className="text-sm text-slate-400">Your access level</p><p className="mt-2 text-xl font-bold text-cyan-400">{admin?.role?.replace('_', ' ')}</p></div>
      </div>

      {showCreate && (
        <section className="cp-card space-y-5 p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-white">{editing ? `Edit ${editing.user_id}` : 'Create account'}</h3>
            <button onClick={() => setShowCreate(false)} aria-label="Close form" className="text-slate-400 hover:text-white"><X size={20} /></button>
          </div>
          <form onSubmit={submitUser} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-sm text-slate-300">Display name
                <input required maxLength={100} value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-white" />
              </label>
              {!editing && <label className="text-sm text-slate-300">Temporary password (minimum 12 characters)
                <input required minLength={12} maxLength={256} type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-white" />
              </label>}
              {!editing && isSuperAdmin && <label className="text-sm text-slate-300">Account role
                <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-white">
                  <option value="USER">Regular User</option><option value="OWNER">Owner</option>
                </select>
              </label>}
            </div>
            <div><h4 className="mb-3 text-sm font-semibold text-white">Direct module permissions</h4><PermissionPicker value={form.permissions} onChange={(permissions) => setForm({ ...form, permissions })} /></div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300">Cancel</button>
              <button disabled={busy} className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50"><Save size={16} /> {busy ? 'Saving...' : 'Save account'}</button>
            </div>
          </form>
        </section>
      )}

      <section className="cp-card overflow-hidden">
        <div className="border-b border-slate-800 p-5"><h3 className="font-semibold text-white">Managed users</h3></div>
        {loading ? <p className="p-6 text-sm text-slate-400">Loading accounts...</p> : users.length === 0 ? <p className="p-6 text-sm text-slate-400">No managed users yet. Create the first account to begin.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1150px] text-left text-sm">
              <thead className="bg-slate-900/70 text-xs uppercase text-slate-500"><tr><th className="p-4">User</th><th className="p-4">Role</th><th className="p-4">Status</th><th className="p-4">Direct Permissions</th><th className="p-4">Groups</th><th className="p-4">Inherited Permissions</th><th className="p-4">Actions</th></tr></thead>
              <tbody className="divide-y divide-slate-800">
                {userPagination.items.map((user) => (
                  <tr key={user.user_id} className="text-slate-300">
                    <td className="p-4"><p className="font-semibold text-white">{user.display_name}</p><p className="text-xs text-cyan-400">{user.user_id}</p><p className="text-xs text-slate-500">{user.last_login ? `Last login: ${user.last_login}` : 'Never logged in'}</p></td>
                    <td className="p-4">{user.role}</td>
                    <td className="p-4"><span className={`rounded-full px-2 py-1 text-xs ${user.status === 'ACTIVE' ? 'bg-emerald-500/10 text-emerald-400' : 'bg-red-500/10 text-red-400'}`}>{user.status}</span></td>
                    <td className="max-w-[220px] p-4">
                      <div className="flex flex-wrap gap-1">
                        {(user.permissions || []).length === 0 && <span className="text-xs text-slate-500">None</span>}
                        {(user.permissions || []).slice(0, 5).map((p) => <span key={p} className="rounded bg-slate-800 px-2 py-1 text-[10px]">{p}</span>)}
                        {(user.permissions || []).length > 5 && <span className="text-xs text-slate-500">+{user.permissions.length - 5} more</span>}
                      </div>
                    </td>
                    <td className="max-w-[190px] p-4">
                      <div className="flex flex-wrap gap-1">
                        {(user.groups || []).length === 0 && <span className="text-xs text-slate-500">No groups</span>}
                        {(user.groups || []).map((group) => (
                          <span key={group.group_id} title={group.status} className={`rounded px-2 py-1 text-[10px] ${group.status === 'ACTIVE' ? 'bg-cyan-500/10 text-cyan-300' : 'bg-slate-800 text-slate-500'}`}>
                            {group.name}{group.status !== 'ACTIVE' ? ' · Disabled' : ''}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="max-w-[250px] p-4">
                      <div className="flex flex-wrap gap-1">
                        {(user.inherited_permissions || []).length === 0 && <span className="text-xs text-slate-500">None</span>}
                        {(user.inherited_permissions || []).slice(0, 5).map((p) => <span key={p} className="rounded bg-violet-500/10 px-2 py-1 text-[10px] text-violet-300">{p}</span>)}
                        {(user.inherited_permissions || []).length > 5 && <span className="text-xs text-slate-500">+{user.inherited_permissions.length - 5} more</span>}
                      </div>
                    </td>
                    <td className="p-4"><div className="flex flex-wrap gap-2">
                      <button title="Edit user" onClick={() => beginEdit(user)} className="rounded p-2 text-cyan-400 hover:bg-slate-800"><Shield size={16} /></button>
                      <button title="Activate/deactivate" onClick={() => toggleStatus(user)} className="rounded p-2 text-amber-400 hover:bg-slate-800">{user.status === 'ACTIVE' ? <Ban size={16} /> : <CheckCircle2 size={16} />}</button>
                      <button title="Reset password" onClick={() => resetPassword(user)} className="rounded p-2 text-violet-400 hover:bg-slate-800"><KeyRound size={16} /></button>
                      <button title="Revoke sessions" onClick={() => revokeSessions(user)} className="rounded p-2 text-orange-400 hover:bg-slate-800"><RotateCcw size={16} /></button>
                      <button title="View audit events" onClick={() => viewAudit(user)} className="rounded p-2 text-slate-300 hover:bg-slate-800"><Eye size={16} /></button>
                      {canManage && user.role === "USER" && <button title="Move to Recycle Bin" disabled={busy} onClick={() => removeUser(user)} className="rounded p-2 text-red-400 hover:bg-slate-800 disabled:opacity-40"><Trash2 size={16} /></button>}
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!loading && users.length > 0 && (
          <CloudPilotPagination
            table={userPagination.table}
            totalItems={users.length}
            className="px-5"
          />
        )}
        <div className="px-5 pb-4">
        </div>
      </section>

      {audit && <section className="cp-card p-5">
        <div className="mb-3 flex items-center justify-between"><h3 className="font-semibold text-white">Audit events · {audit.user.user_id}</h3><button onClick={() => setAudit(null)} className="text-slate-400"><X size={18} /></button></div>
        {audit.loading ? <p className="text-sm text-slate-400">Loading audit events...</p> : audit.error ? <p className="text-sm text-red-400">{audit.error}</p> : <pre className="max-h-80 overflow-auto whitespace-pre-wrap text-xs text-slate-300">{JSON.stringify(audit.data, null, 2)}</pre>}
      </section>}
    </div>
  )
}

export default UserManagement
