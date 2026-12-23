import { useCallback, useEffect, useState } from 'react'
import { UsersRound, Plus, RefreshCw, Trash2, Power, UserPlus, UserMinus, X, Save, Search } from 'lucide-react'
import {
  getRbacGroups, getRbacGroup, getRbacUsers, createRbacGroup,
  updateRbacGroup, setRbacGroupStatus, deleteRbacGroup,
  addRbacGroupMember, removeRbacGroupMember,
} from '../services/api'

const MODULES = [
  ['dashboard', 'Dashboard'], ['servers', 'Servers'], ['services', 'Services'],
  ['forecasting', 'Forecasting'], ['network', 'Network'], ['incidents', 'Incidents'],
  ['operations', 'Operations'], ['notifications', 'Notifications'], ['logs', 'Logs'],
  ['observability', 'Observability'], ['infrastructure', 'Infrastructure'],
  ['security', 'Security'],
]

function GroupManagement({ admin }) {
  const [groups, setGroups] = useState([])
  const [users, setUsers] = useState([])
  const [selected, setSelected] = useState(null)
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState({ name: '', description: '', permissions: [] })
  const [memberId, setMemberId] = useState('')
  const [memberSearch, setMemberSearch] = useState('')
  const selectedGroupKey = `cloudpilot-selected-group:${admin?.user_id || admin?.username || admin?.role || 'admin'}`
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const canManage = ['SUPER_ADMIN', 'OWNER'].includes(admin?.role)

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true)
    try {
      const [groupResult, userResult] = await Promise.all([getRbacGroups(), getRbacUsers()])
      const availableGroups = groupResult.groups || []
      setGroups(availableGroups)
      setUsers(userResult.users || [])

      const savedGroupId = window.localStorage.getItem(selectedGroupKey)
      const groupToRestore = availableGroups.find(
        (group) => group.group_id === savedGroupId
      ) || availableGroups[0]

      if (groupToRestore) {
        try {
          const detail = await getRbacGroup(groupToRestore.group_id)
          setSelected(detail)
          window.localStorage.setItem(selectedGroupKey, detail.group_id)
        } catch (detailError) {
          setSelected(null)
          setError(detailError.message || 'Unable to restore group details.')
        }
      } else {
        setSelected(null)
        window.localStorage.removeItem(selectedGroupKey)
      }

      setError((currentError) => currentError && !groupToRestore ? currentError : '')
    } catch (err) {
      setError(err.message || 'Unable to load groups.')
    } finally {
      setLoading(false)
    }
  }, [selectedGroupKey])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load(false)
    }, 0)
    return () => window.clearTimeout(timer)
  }, [load])

  async function openGroup(group) {
    setError('')
    try {
      const detail = await getRbacGroup(group.group_id)
      setSelected(detail)
      setMemberId('')
      setMemberSearch('')
      window.localStorage.setItem(selectedGroupKey, detail.group_id)
    } catch (err) {
      setError(err.message)
    }
  }

  function beginCreate() {
    setSelected(null)
    setForm({ name: '', description: '', permissions: [] })
    setFormOpen(true)
  }

  function beginEdit(group) {
    setSelected(group)
    setForm({ name: group.name, description: group.description || '', permissions: group.permissions || [] })
    setFormOpen(true)
  }

  function togglePermission(permission) {
    setForm((current) => ({
      ...current,
      permissions: current.permissions.includes(permission)
        ? current.permissions.filter((item) => item !== permission)
        : [...current.permissions, permission].sort(),
    }))
  }

  async function saveGroup(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (selected?.group_id) {
        await updateRbacGroup(selected.group_id, form)
        setNotice(`Updated group ${selected.name}.`)
      } else {
        await createRbacGroup(form)
        setNotice(`Created group ${form.name}.`)
      }
      setFormOpen(false)
      await load()
      if (selected?.group_id) await openGroup({ group_id: selected.group_id })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function toggleStatus(group) {
    const active = group.status !== 'ACTIVE'
    if (!window.confirm(`${active ? 'Activate' : 'Deactivate'} group ${group.name}?`)) return
    setBusy(true)
    try {
      await setRbacGroupStatus(group.group_id, active)
      setNotice(`Group ${group.name} ${active ? 'activated' : 'deactivated'}.`)
      await load()
      if (selected?.group_id === group.group_id) await openGroup(group)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function removeGroup(group) {
    if (!window.confirm(`Move group ${group.name} to the Recycle Bin? Its memberships and permissions will be retained for 60 days and restored if the group is recovered.`)) return
    setBusy(true)
    try {
      await deleteRbacGroup(group.group_id)
      setSelected(null)
      window.localStorage.removeItem(selectedGroupKey)
      setNotice(`Group ${group.name} moved to the Recycle Bin. Its memberships and permissions are retained for 60 days.`)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function addMember(event) {
    event.preventDefault()
    if (!selected || !memberId) return
    setBusy(true)
    try {
      await addRbacGroupMember(selected.group_id, memberId)
      setNotice(`Added ${memberId} to ${selected.name}.`)
      setMemberId('')
      setMemberSearch('')
      await openGroup(selected)
      await load(false)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function removeMember(userId) {
    if (!window.confirm(`Remove ${userId} from ${selected.name}? Direct permissions will remain unchanged.`)) return
    setBusy(true)
    try {
      await removeRbacGroupMember(selected.group_id, userId)
      setNotice(`Removed ${userId} from ${selected.name}.`)
      await openGroup(selected)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (!canManage) return <div className="cp-card p-6 text-slate-300">Group management is restricted to administrators.</div>

  const eligibleUsers = users.filter((user) => {
    const alreadyMember = selected?.members?.some(
      (member) => member.user_id === user.user_id
    )
    const searchText = `${user.user_id} ${user.display_name} ${user.role}`.toLowerCase()
    return user.status === 'ACTIVE' && !alreadyMember &&
      (!memberSearch.trim() || searchText.includes(memberSearch.trim().toLowerCase()))
  })

  const selectedMember = eligibleUsers.find((user) => user.user_id === memberId)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-cyan-400"><UsersRound size={22} /><span className="text-xs font-semibold tracking-widest">ROLE-BASED ACCESS</span></div>
          <h2 className="mt-2 text-2xl font-bold text-white">User Groups</h2>
          <p className="mt-1 text-sm text-slate-400">Manage teams and inherited module permissions.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={load} className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300"><RefreshCw size={16} /> Refresh</button>
          <button onClick={beginCreate} className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950"><Plus size={16} /> Create Group</button>
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">{notice}</div>}

      {formOpen && <section className="cp-card p-5">
        <div className="mb-4 flex items-center justify-between"><h3 className="font-semibold text-white">{selected?.group_id ? 'Edit group' : 'Create group'}</h3><button onClick={() => setFormOpen(false)}><X size={19} /></button></div>
        <form onSubmit={saveGroup} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-sm text-slate-300">Group name<input required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-white" /></label>
            <label className="text-sm text-slate-300">Description<input maxLength={500} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-white" /></label>
          </div>
          <div><h4 className="mb-3 text-sm font-semibold text-white">Group permissions</h4><div className="grid gap-2 sm:grid-cols-2">
            {MODULES.map(([module, label]) => <div key={module} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3"><p className="mb-2 text-sm text-slate-200">{label}</p><div className="flex gap-4">{['read', 'write'].map((action) => { const permission = `${module}:${action}`; return <label key={permission} className="flex items-center gap-2 text-xs text-slate-400"><input type="checkbox" checked={form.permissions.includes(permission)} onChange={() => togglePermission(permission)} />{action}</label> })}</div></div>)}
          </div></div>
          <div className="flex justify-end gap-2"><button type="button" onClick={() => setFormOpen(false)} className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300">Cancel</button><button disabled={busy} className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950"><Save size={16} /> Save group</button></div>
        </form>
      </section>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <section className="cp-card overflow-hidden">
          <div className="border-b border-slate-800 p-5"><h3 className="font-semibold text-white">Available groups</h3></div>
          {loading ? <p className="p-5 text-sm text-slate-400">Loading groups...</p> : groups.length === 0 ? <p className="p-5 text-sm text-slate-400">No groups created yet.</p> : <div className="divide-y divide-slate-800">
            {groups.map((group) => <div key={group.group_id} className={`p-4 ${selected?.group_id === group.group_id ? 'bg-cyan-500/5' : ''}`}>
              <button onClick={() => openGroup(group)} className="w-full text-left"><div className="flex items-center justify-between"><span className="font-semibold text-white">{group.name}</span><span className={`rounded-full px-2 py-1 text-[10px] ${group.status === 'ACTIVE' ? 'bg-emerald-500/10 text-emerald-400' : 'bg-red-500/10 text-red-400'}`}>{group.status}</span></div><p className="mt-1 text-xs text-slate-500">{group.group_id} · {group.member_count} members</p><p className="mt-2 text-xs text-slate-400">{group.description}</p></button>
              <div className="mt-3 flex gap-2"><button onClick={() => beginEdit(group)} className="rounded border border-slate-700 px-2 py-1 text-xs text-cyan-400">Edit</button><button onClick={() => toggleStatus(group)} className="rounded border border-slate-700 p-1.5 text-amber-400" title="Activate/deactivate"><Power size={14} /></button><button onClick={() => removeGroup(group)} className="rounded border border-slate-700 p-1.5 text-red-400" title="Delete group"><Trash2 size={14} /></button></div>
            </div>)}
          </div>}
        </section>

        <section className="cp-card p-5">
          {!selected ? <div className="flex min-h-64 flex-col items-center justify-center text-center text-slate-500"><UsersRound size={32} className="mb-3" /><p className="text-sm">Select a group to view its permissions and members.</p></div> : <>
            <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-lg font-semibold text-white">{selected.name}</h3><p className="text-xs text-slate-500">{selected.group_id}</p></div><span className="text-xs text-slate-400">{selected.status}</span></div>
            <div className="mt-5"><h4 className="mb-2 text-sm font-semibold text-slate-200">Inherited permissions</h4><div className="flex flex-wrap gap-2">{(selected.permissions || []).length ? selected.permissions.map((permission) => <span key={permission} className="rounded bg-slate-800 px-2 py-1 text-xs text-cyan-300">{permission}</span>) : <span className="text-xs text-slate-500">No permissions assigned.</span>}</div></div>
            <div className="mt-6 border-t border-slate-800 pt-5"><div className="mb-3 flex items-center justify-between"><h4 className="font-semibold text-white">Members ({selected.members?.length || 0})</h4></div>
              <form onSubmit={addMember} className="mb-4 space-y-2">
                <div className="flex gap-2">
                  <div className="relative min-w-0 flex-1">
                    <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
                    <input
                      type="search"
                      value={memberSearch}
                      onChange={(event) => {
                        setMemberSearch(event.target.value)
                        setMemberId('')
                      }}
                      placeholder="Search active users by name or ID..."
                      aria-label="Search active users to add to group"
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2 pl-9 pr-3 text-sm text-white placeholder:text-slate-500"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={!memberId || busy}
                    className="flex items-center gap-1 rounded-lg bg-cyan-500 px-3 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50"
                  >
                    <UserPlus size={15} /> Add
                  </button>
                </div>

                {memberId ? (
                  <div className="flex items-center justify-between rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2">
                    <span className="text-xs text-cyan-200">
                      Selected: {memberId}
                      {selectedMember ? ` · ${selectedMember.display_name}` : ''}
                    </span>
                    <button
                      type="button"
                      onClick={() => setMemberId('')}
                      className="text-xs text-slate-400 hover:text-white"
                    >
                      Clear
                    </button>
                  </div>
                ) : memberSearch.trim() ? (
                  <div className="max-h-48 overflow-y-auto rounded-lg border border-slate-700 bg-slate-950">
                    {eligibleUsers.length ? eligibleUsers.map((user) => (
                      <button
                        key={user.user_id}
                        type="button"
                        onClick={() => {
                          setMemberId(user.user_id)
                          setMemberSearch(`${user.display_name} · ${user.user_id}`)
                        }}
                        className="flex w-full items-center justify-between border-b border-slate-800 px-3 py-2 text-left last:border-b-0 hover:bg-slate-800"
                      >
                        <span>
                          <span className="block text-sm text-white">{user.display_name}</span>
                          <span className="block text-xs text-slate-500">{user.user_id}</span>
                        </span>
                        <span className="text-xs text-cyan-400">{user.role}</span>
                      </button>
                    )) : (
                      <p className="px-3 py-3 text-xs text-slate-500">
                        No matching active users available. Existing group members are excluded.
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    Search by display name, user ID, or role, then select a user.
                  </p>
                )}
              </form>
              <div className="space-y-2">{(selected.members || []).map((member) => <div key={member.user_id} className="flex items-center justify-between rounded-lg bg-slate-900/70 p-3"><div><p className="text-sm font-medium text-white">{member.display_name}</p><p className="text-xs text-slate-500">{member.user_id} · {member.role} · {member.status}</p></div><button onClick={() => removeMember(member.user_id)} className="rounded p-2 text-red-400 hover:bg-slate-800" title="Remove member"><UserMinus size={16} /></button></div>)}{!selected.members?.length && <p className="text-sm text-slate-500">No members in this group.</p>}</div>
            </div>
            <p className="mt-5 text-xs leading-relaxed text-slate-500">Disabling a group stops its inherited permissions. Removing a member does not remove that user's directly assigned permissions.</p>
          </>}
        </section>
      </div>
    </div>
  )
}

export default GroupManagement
