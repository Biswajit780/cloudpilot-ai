import { useCallback, useEffect, useState } from 'react'
import {
  Clock3,
  RefreshCw,
  ShieldCheck,
  Save,
  LockKeyhole,
  KeyRound,
  Copy,
  ShieldAlert,
  QrCode,
} from 'lucide-react'
import {
  getAdminSession,
  getSessionSettings,
  updateSessionSettings,
  getMfaStatus,
  startMfaEnrollment,
  confirmMfaEnrollment,
  getMfaEnforcement,
  updateMfaEnforcement,
} from '../services/api'

const durationOptions = [1, 2, 4, 8, 12, 24]

function formatExpiry(timestamp) {
  if (!timestamp) return 'Unavailable'
  const date = new Date(Number(timestamp) * 1000)
  if (Number.isNaN(date.getTime())) return 'Unavailable'
  return date.toLocaleString()
}

function errorMessage(error, fallback) {
  if (typeof error?.message === 'string' && error.message.trim()) {
    return error.message
  }
  if (error?.message && typeof error.message === 'object') {
    return JSON.stringify(error.message)
  }
  return fallback
}

export default function Security() {
  const [settings, setSettings] = useState(null)
  const [session, setSession] = useState(null)
  const [duration, setDuration] = useState(24)
  const [customDuration, setCustomDuration] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [mfaBusy, setMfaBusy] = useState(false)
  const [enforcementBusy, setEnforcementBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [mfaStatus, setMfaStatus] = useState(null)
  const [enrollment, setEnrollment] = useState(null)
  const [verificationCode, setVerificationCode] = useState('')
  const [recoveryCodes, setRecoveryCodes] = useState([])
  const [enforcement, setEnforcement] = useState(null)

  const isSuperAdmin = session?.role === 'SUPER_ADMIN'

  const load = useCallback(async () => {
    setError('')
    setNotice('')

    try {
      const [config, currentSession] = await Promise.all([
        getSessionSettings(),
        getAdminSession(),
      ])

      setSettings(config)
      setSession(currentSession)
      setDuration(config.duration_hours)
      setCustomDuration(!durationOptions.includes(config.duration_hours))

      try {
        const status = await getMfaStatus()
        setMfaStatus(status)
      } catch (mfaError) {
        setError(errorMessage(mfaError, 'Unable to load MFA status.'))
      }

      if (currentSession.role === 'SUPER_ADMIN') {
        try {
          const policy = await getMfaEnforcement()
          setEnforcement(policy.enabled)
        } catch (policyError) {
          setError(errorMessage(policyError, 'Unable to load MFA enforcement policy.'))
        }
      } else {
        setEnforcement(null)
      }
    } catch (err) {
      setError(errorMessage(err, 'Unable to load security settings.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = setTimeout(load, 0)
    return () => clearTimeout(timer)
  }, [load])

  async function saveSettings(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    try {
      const result = await updateSessionSettings(Number(duration))
      setSettings((current) => ({
        ...current,
        duration_hours: result.duration_hours,
      }))
      setNotice(result.message || 'Session policy updated.')
    } catch (err) {
      setError(errorMessage(err, 'Unable to update session settings.'))
    } finally {
      setSaving(false)
    }
  }

  async function beginEnrollment() {
    setMfaBusy(true)
    setError('')
    setNotice('')
    setRecoveryCodes([])

    try {
      const result = await startMfaEnrollment()
      setEnrollment(result)
      setVerificationCode('')
      setNotice(result.message || 'Scan the QR code with your authenticator app.')
    } catch (err) {
      setError(errorMessage(err, 'Unable to start MFA enrollment.'))
    } finally {
      setMfaBusy(false)
    }
  }

  async function finishEnrollment(event) {
    event.preventDefault()
    setMfaBusy(true)
    setError('')
    setNotice('')

    try {
      const result = await confirmMfaEnrollment(verificationCode.trim())
      setMfaStatus({
        enabled: true,
        recovery_codes_remaining: result.recovery_codes?.length ?? 0,
      })
      setRecoveryCodes(result.recovery_codes || [])
      setEnrollment(null)
      setVerificationCode('')
      setNotice(result.message || 'Multi-factor authentication enabled.')
    } catch (err) {
      setError(errorMessage(err, 'Unable to verify the authenticator code.'))
    } finally {
      setMfaBusy(false)
    }
  }

  async function changeEnforcement() {
    const nextValue = !enforcement
    const confirmed = window.confirm(
      nextValue
        ? 'Enable mandatory MFA for all active accounts? Every active account must already have MFA enrolled.'
        : 'Disable mandatory MFA enforcement for all accounts?'
    )

    if (!confirmed) return

    setEnforcementBusy(true)
    setError('')
    setNotice('')

    try {
      const result = await updateMfaEnforcement(nextValue)
      setEnforcement(result.enabled)
      setNotice(result.message || 'MFA enforcement policy updated.')
    } catch (err) {
      setError(errorMessage(err, 'Unable to update MFA enforcement.'))
    } finally {
      setEnforcementBusy(false)
    }
  }

  async function copyRecoveryCodes() {
    try {
      await navigator.clipboard.writeText(recoveryCodes.join('\n'))
      setNotice('Recovery codes copied. Store them somewhere secure.')
    } catch {
      setError('Clipboard access failed. Select and copy the recovery codes manually.')
    }
  }

  if (loading) {
    return <div className="cp-card p-6 text-slate-400">Loading security settings...</div>
  }

  return (
    <div className="space-y-6">
      <section className="cp-card space-y-3 p-5">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-cyan-500/10 p-3 text-cyan-400">
            <ShieldCheck size={24} />
          </div>
          <div>
            <h2 className="text-xl font-bold text-white">Security Settings</h2>
            <p className="text-sm text-slate-400">Administrator session and authentication policy</p>
          </div>
        </div>
        <p className="text-sm leading-6 text-slate-400">
          Configure administrator session duration and multi-factor authentication.
          Strong authentication helps protect administrator accounts.
        </p>
      </section>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-300">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-500/20 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      <section className="cp-card space-y-5 p-5">
        <div className="flex items-center gap-3">
          <KeyRound className="text-cyan-400" size={22} />
          <div>
            <h3 className="font-semibold text-white">Multi-Factor Authentication</h3>
            <p className="text-xs text-slate-500">Authenticator app and recovery codes</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-900/60 p-4">
          <div>
            <p className="text-sm text-slate-400">Personal MFA status</p>
            <p className={`mt-1 font-semibold ${mfaStatus?.enabled ? 'text-emerald-400' : 'text-amber-400'}`}>
              {mfaStatus?.enabled ? 'Enabled' : 'Not enabled'}
            </p>
            {mfaStatus?.enabled && (
              <p className="mt-1 text-xs text-slate-500">
                Recovery codes remaining: {mfaStatus.recovery_codes_remaining ?? 0}
              </p>
            )}
          </div>
          {!mfaStatus?.enabled && (
            <button
              type="button"
              onClick={beginEnrollment}
              disabled={mfaBusy}
              className="rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              {mfaBusy ? 'Starting...' : 'Set up authenticator'}
            </button>
          )}
        </div>

        {enrollment && (
          <div className="space-y-4 rounded-lg border border-cyan-500/20 bg-slate-900/50 p-4">
            <div className="flex items-center gap-2 text-white">
              <QrCode size={19} className="text-cyan-400" />
              <h4 className="font-semibold">Register your authenticator</h4>
            </div>

            <p className="text-sm leading-6 text-slate-400">
              Scan this QR code using an authenticator app. If scanning is unavailable,
              enter the manual secret into your app.
            </p>

            {enrollment.qr_code && (
              <div className="inline-flex rounded-xl bg-white p-3">
                <img
                  src={enrollment.qr_code}
                  alt="MFA enrollment QR code"
                  className="h-48 w-48"
                />
              </div>
            )}

            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Manual setup key
              </p>
              <code className="block break-all rounded-lg bg-slate-950 p-3 text-sm text-cyan-300">
                {enrollment.secret}
              </code>
              <p className="text-xs text-amber-400">
                Complete setup within {Math.ceil((enrollment.expires_in || 600) / 60)} minutes.
                Keep this secret private.
              </p>
            </div>

            <form onSubmit={finishEnrollment} className="space-y-3">
              <label htmlFor="mfa-enrollment-code" className="block text-sm text-slate-300">
                Enter the verification code from your authenticator
              </label>
              <input
                id="mfa-enrollment-code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={8}
                value={verificationCode}
                onChange={(event) => setVerificationCode(event.target.value.replace(/\s/g, ''))}
                placeholder="Authenticator code"
                className="w-full max-w-sm rounded-lg border border-slate-700 bg-slate-950 px-3 py-3 text-white"
                required
              />
              <div className="flex flex-wrap gap-3">
                <button
                  type="submit"
                  disabled={mfaBusy || !verificationCode.trim()}
                  className="rounded-lg bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  {mfaBusy ? 'Verifying...' : 'Verify and enable MFA'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setEnrollment(null)
                    setVerificationCode('')
                  }}
                  className="rounded-lg border border-slate-700 px-4 py-2.5 text-sm text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        )}

        {recoveryCodes.length > 0 && (
          <div className="space-y-3 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4">
            <div className="flex items-center gap-2 text-amber-300">
              <ShieldAlert size={20} />
              <h4 className="font-semibold">Save your recovery codes now</h4>
            </div>
            <p className="text-sm leading-6 text-slate-400">
              Each code can be used once if you lose access to your authenticator.
              These codes will not be shown again after leaving this page.
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {recoveryCodes.map((code) => (
                <code key={code} className="rounded bg-slate-950 p-3 text-center text-sm text-white">
                  {code}
                </code>
              ))}
            </div>
            <button
              type="button"
              onClick={copyRecoveryCodes}
              className="inline-flex items-center gap-2 rounded-lg border border-amber-500/30 px-4 py-2.5 text-sm text-amber-200 hover:bg-amber-500/10"
            >
              <Copy size={16} />
              Copy recovery codes
            </button>
          </div>
        )}

        {mfaStatus?.enabled && (
          <p className="text-xs leading-5 text-slate-500">
            MFA is active for this account. Keep your recovery codes in a secure location.
            Personal MFA cannot be disabled from this page.
          </p>
        )}
      </section>

      {isSuperAdmin && (
        <section className="cp-card space-y-4 p-5">
          <div className="flex items-center gap-3">
            <ShieldAlert className="text-cyan-400" size={22} />
            <div>
              <h3 className="font-semibold text-white">Global MFA Enforcement</h3>
              <p className="text-xs text-slate-500">Super Admin security policy</p>
            </div>
          </div>

          <div className="rounded-lg bg-slate-900/60 p-4">
            <p className="text-sm text-slate-400">Enforcement status</p>
            <p className={`mt-1 font-semibold ${enforcement ? 'text-emerald-400' : 'text-amber-400'}`}>
              {enforcement === null ? 'Unavailable' : enforcement ? 'Mandatory MFA enabled' : 'Optional MFA'}
            </p>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              When enabled, all active accounts must have MFA enrolled before the policy
              can be activated. New account creation is restricted while enforcement is active.
            </p>
          </div>

          {enforcement !== null && (
            <button
              type="button"
              onClick={changeEnforcement}
              disabled={enforcementBusy}
              className={`rounded-lg px-4 py-2.5 text-sm font-semibold disabled:opacity-50 ${
                enforcement
                  ? 'border border-red-500/30 text-red-300 hover:bg-red-500/10'
                  : 'bg-cyan-500 text-slate-950 hover:bg-cyan-400'
              }`}
            >
              {enforcementBusy
                ? 'Updating policy...'
                : enforcement
                  ? 'Disable mandatory MFA'
                  : 'Enable mandatory MFA'}
            </button>
          )}
        </section>
      )}

      <section className="cp-card space-y-5 p-5">
        <div className="flex items-center gap-3">
          <Clock3 className="text-cyan-400" size={22} />
          <div>
            <h3 className="font-semibold text-white">Automatic Logout</h3>
            <p className="text-xs text-slate-500">Global session duration · 1 to 24 hours</p>
          </div>
        </div>

        <form onSubmit={saveSettings} className="space-y-4">
          <label className="block text-sm text-slate-300" htmlFor="session-duration">
            Session duration
          </label>
          <select
            id="session-duration"
            value={customDuration ? 'custom' : String(duration)}
            onChange={(event) => {
              if (event.target.value === 'custom') {
                setCustomDuration(true)
              } else {
                setCustomDuration(false)
                setDuration(Number(event.target.value))
              }
            }}
            className="w-full max-w-sm rounded-lg border border-slate-700 bg-slate-900 px-3 py-3 text-white"
          >
            {durationOptions.map((hours) => (
              <option key={hours} value={hours}>
                {hours} {hours === 1 ? 'hour' : 'hours'}
              </option>
            ))}
            <option value="custom">Custom duration</option>
          </select>

          {customDuration && (
            <div>
              <label htmlFor="custom-duration" className="mb-2 block text-sm text-slate-300">
                Custom duration in hours
              </label>
              <input
                id="custom-duration"
                type="number"
                min="1"
                max="24"
                step="1"
                value={duration}
                onChange={(event) => setDuration(event.target.value)}
                className="w-full max-w-sm rounded-lg border border-slate-700 bg-slate-900 px-3 py-3 text-white"
              />
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={saving || Number(duration) < 1 || Number(duration) > 24 || !Number.isInteger(Number(duration))}
              className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Save size={16} />
              {saving ? 'Saving...' : 'Save session policy'}
            </button>
            <button
              type="button"
              onClick={load}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2.5 text-sm text-slate-300 hover:bg-slate-800"
            >
              <RefreshCw size={16} />
              Refresh
            </button>
          </div>
        </form>

        <div className="rounded-lg border border-slate-700/70 bg-slate-900/60 p-4 text-sm text-slate-400">
          Current global policy: <strong className="text-white">{settings?.duration_hours ?? 24} hours</strong>.
          The new policy takes effect on the next login. Existing sessions are not extended.
        </div>
      </section>

      <section className="cp-card space-y-4 p-5">
        <div className="flex items-center gap-3">
          <LockKeyhole className="text-cyan-400" size={21} />
          <h3 className="font-semibold text-white">Current Administrator Session</h3>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-lg bg-slate-900/60 p-4">
            <p className="text-xs text-slate-500">Signed in as</p>
            <p className="mt-1 font-semibold text-white">{session?.username || 'Administrator'}</p>
          </div>
          <div className="rounded-lg bg-slate-900/60 p-4">
            <p className="text-xs text-slate-500">Current session expires</p>
            <p className="mt-1 font-semibold text-white">{formatExpiry(session?.expires_at)}</p>
          </div>
        </div>
        <p className="text-xs leading-5 text-slate-500">
          The browser session cookie and signed JWT both expire according to
          the configured policy. Server-side JWT validation remains authoritative.
        </p>
      </section>
    </div>
  )
}
