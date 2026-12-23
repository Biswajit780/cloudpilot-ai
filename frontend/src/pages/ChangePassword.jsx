import { useState } from 'react'
import { KeyRound, LockKeyhole, ShieldCheck } from 'lucide-react'
import { changeOwnPassword } from '../services/api'

function ChangePassword({ onComplete, forced = false }) {
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (newPassword.length < 12) {
      setError('New password must contain at least 12 characters.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('The new passwords do not match.')
      return
    }
    setBusy(true)
    try {
      await changeOwnPassword(currentPassword, newPassword)
      onComplete()
    } catch (err) {
      setError(err.message || 'Unable to change password.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#080f1d] px-4 py-10">
      <section className="w-full max-w-lg rounded-2xl border border-slate-800 bg-[#0b1424] p-7 sm:p-9">
        <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-xl bg-cyan-500/10 text-cyan-400"><ShieldCheck size={30} /></div>
        <h1 className="text-2xl font-bold text-white">{forced ? 'Change your temporary password' : 'Change password'}</h1>
        <p className="mt-2 text-sm text-slate-400">{forced ? 'For security, you must set a new password before accessing CloudPilot.' : 'Update your account password.'}</p>
        <form onSubmit={submit} className="mt-7 space-y-4">
          {[['current', 'Current password', currentPassword, setCurrentPassword], ['new', 'New password (minimum 12 characters)', newPassword, setNewPassword], ['confirm', 'Confirm new password', confirmPassword, setConfirmPassword]].map(([id, label, value, setter]) => <label key={id} className="block text-sm text-slate-300">{label}<div className="relative mt-2"><LockKeyhole size={17} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" /><input required minLength={id === 'current' ? 1 : 12} maxLength={256} type="password" autoComplete={id === 'current' ? 'current-password' : 'new-password'} value={value} onChange={(e) => setter(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 py-3 pl-10 pr-3 text-white" /></div></label>)}
          {error && <div role="alert" className="rounded-lg bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}
          <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-3 font-semibold text-slate-950 disabled:opacity-50"><KeyRound size={17} />{busy ? 'Updating...' : 'Update password'}</button>
        </form>
      </section>
    </main>
  )
}
export default ChangePassword
