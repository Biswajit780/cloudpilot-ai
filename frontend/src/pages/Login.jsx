import { useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import CloudPilotLoader from '../components/CloudPilotLoader'
import {
  Activity,
  ArrowLeft,
  Eye,
  EyeOff,
  LockKeyhole,
  LogIn,
  ShieldCheck,
} from 'lucide-react'
import { loginAdmin, loginGuest, verifyMfaLogin } from '../services/api'

function Login({ onLogin }) {
  const [loginMode, setLoginMode] = useState('admin')
  const [accessKey, setAccessKey] = useState('')
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [challengeToken, setChallengeToken] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const reducedMotion = useReducedMotion()

  const mfaPending = Boolean(challengeToken)

  function readableError(err) {
    if (typeof err.message === 'string') return err.message
    if (err.status === 429) return 'Too many login attempts. Please try again later.'
    if (err.status === 401) return 'Invalid credentials or verification code.'
    return 'Unable to complete sign-in. Please try again.'
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setLoading(true)

    try {
      if (mfaPending) {
        const result = await verifyMfaLogin(
          challengeToken,
          verificationCode.trim(),
        )
        setChallengeToken('')
        setVerificationCode('')
        onLogin(result)
        return
      }

      const result = loginMode === 'guest'
        ? await loginGuest(accessKey.trim())
        : await loginAdmin(identifier.trim(), password)

      if (result.mfa_required) {
        setChallengeToken(result.challenge_token)
        setVerificationCode('')
        return
      }

      onLogin(result)
    } catch (err) {
      setError(readableError(err))
    } finally {
      setLoading(false)
    }
  }

  function returnToPasswordLogin() {
    setChallengeToken('')
    setVerificationCode('')
    setError('')
  }

  function changeLoginMode(mode) {
    setLoginMode(mode)
    setError('')
    setChallengeToken('')
    setVerificationCode('')
  }

  return (
    <motion.main
      initial={{ opacity: 0, y: reducedMotion ? 0 : 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: reducedMotion ? 0.1 : 0.45, ease: 'easeOut' }}
      className="flex min-h-screen items-center justify-center bg-[#080f1d] px-4 py-10"
    >
      <motion.section
        initial={{ opacity: 0, scale: reducedMotion ? 1 : 0.97 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ delay: reducedMotion ? 0 : 0.1, duration: 0.35 }}
        className="w-full max-w-md"
      >
        <div className="mb-8 text-center">
          <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan-400/20 bg-cyan-400/10 text-cyan-400">
            <Activity size={34} />
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-white">
            CloudPilot <span className="text-cyan-400">AI</span>
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Intelligent Cloud Monitoring & Incident Response
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-[#0b1424] p-7 shadow-2xl shadow-black/30 sm:p-9">
          {mfaPending ? (
            <>
              <div className="mb-7 text-center">
                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-xl border border-cyan-400/20 bg-cyan-400/10 text-cyan-400">
                  <ShieldCheck size={28} />
                </div>
                <h2 className="text-xl font-semibold text-white">
                  Two-factor verification
                </h2>
                <p className="mt-2 text-sm leading-6 text-slate-400">
                  Enter the six-digit code from your authenticator app,
                  or enter one of your recovery codes.
                </p>
              </div>

              <form onSubmit={handleSubmit} className="space-y-5">
                <div>
                  <label htmlFor="mfa-code" className="mb-2 block text-sm text-slate-300">
                    Authenticator or recovery code
                  </label>
                  <input
                    id="mfa-code"
                    type="text"
                    inputMode="text"
                    autoComplete="one-time-code"
                    autoFocus
                    required
                    maxLength={32}
                    value={verificationCode}
                    onChange={(event) => setVerificationCode(event.target.value)}
                    placeholder="Enter verification code"
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-center text-lg tracking-widest text-white outline-none focus:border-cyan-500"
                  />
                </div>

                {error && (
                  <div role="alert" className="rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-400">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading || !verificationCode.trim()}
                  className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-3 text-sm font-semibold text-[#07111f] transition hover:bg-cyan-400 disabled:opacity-50"
                >
                  <ShieldCheck size={18} />
                  Verify and sign in
                </button>

                <button
                  type="button"
                  onClick={returnToPasswordLogin}
                  disabled={loading}
                  className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 px-4 py-3 text-sm text-slate-300 transition hover:bg-slate-800 disabled:opacity-50"
                >
                  <ArrowLeft size={16} />
                  Back to sign in
                </button>
              </form>
            </>
          ) : (
            <>
              <div className="mb-7">
                <h2 className="text-xl font-semibold text-white">
                  {loginMode === 'guest' ? 'Guest Sign In' : 'Sign In'}
                </h2>
                <p className="mt-2 text-sm text-slate-400">
                  {loginMode === 'guest'
                    ? 'Enter the temporary access key provided by your administrator.'
                    : 'Use your CloudPilot user ID or Super Admin username.'}
                </p>
              </div>

              <form onSubmit={handleSubmit} className="space-y-5">
                <div className="grid grid-cols-2 rounded-lg bg-slate-900 p-1">
                  <button
                    type="button"
                    onClick={() => changeLoginMode('admin')}
                    className={`rounded-md px-3 py-2 text-sm ${loginMode === 'admin' ? 'bg-cyan-500 text-[#07111f]' : 'text-slate-400'}`}
                  >
                    Admin / User
                  </button>
                  <button
                    type="button"
                    onClick={() => changeLoginMode('guest')}
                    className={`rounded-md px-3 py-2 text-sm ${loginMode === 'guest' ? 'bg-cyan-500 text-[#07111f]' : 'text-slate-400'}`}
                  >
                    Guest Access
                  </button>
                </div>

                {loginMode === 'guest' ? (
                  <div>
                    <label htmlFor="accessKey" className="mb-2 block text-sm text-slate-300">
                      Guest Access Key
                    </label>
                    <input
                      id="accessKey"
                      type="password"
                      autoComplete="off"
                      required
                      maxLength={200}
                      value={accessKey}
                      onChange={(event) => setAccessKey(event.target.value)}
                      placeholder="Enter temporary access key"
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white outline-none focus:border-cyan-500"
                    />
                  </div>
                ) : (
                  <>
                    <div>
                      <label htmlFor="identifier" className="mb-2 block text-sm text-slate-300">
                        User ID / Admin Username
                      </label>
                      <input
                        id="identifier"
                        type="text"
                        autoComplete="username"
                        required
                        maxLength={100}
                        value={identifier}
                        onChange={(event) => setIdentifier(event.target.value)}
                        placeholder="e.g. CP-000001"
                        className="w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white outline-none focus:border-cyan-500"
                      />
                    </div>
                    <div>
                      <label htmlFor="password" className="mb-2 block text-sm text-slate-300">
                        Password
                      </label>
                      <div className="relative">
                        <input
                          id="password"
                          type={showPassword ? 'text' : 'password'}
                          autoComplete="current-password"
                          required
                          maxLength={256}
                          value={password}
                          onChange={(event) => setPassword(event.target.value)}
                          placeholder="Enter password"
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 p-3 pr-12 text-sm text-white outline-none focus:border-cyan-500"
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword((value) => !value)}
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400"
                          aria-label={showPassword ? 'Hide password' : 'Show password'}
                        >
                          {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                        </button>
                      </div>
                    </div>
                  </>
                )}

                {error && (
                  <div role="alert" className="rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-400">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading || (loginMode === 'guest'
                    ? !accessKey.trim()
                    : (!identifier.trim() || !password))}
                  className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-3 text-sm font-semibold text-[#07111f] transition hover:bg-cyan-400 disabled:opacity-50"
                >
                  {loading
                    ? 'Signing in...'
                    : <><LogIn size={18} /> {loginMode === 'guest' ? 'Enter as Guest' : 'Sign In'}</>}
                </button>
              </form>
            </>
          )}

          <div className="mt-7 border-t border-slate-800 pt-5 text-center">
            <p className="text-xs text-slate-500">
              <LockKeyhole size={12} className="mr-1 inline" />
              Secure role-based access
            </p>
          </div>
        </div>

        <p className="mt-6 text-center text-xs text-slate-600">
          CloudPilot AI · Secure Monitoring Platform
        </p>
      </motion.section>

      <AnimatePresence>
        {loading && (
          <motion.div
            key="login-loader"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-[#080f1d]/95 backdrop-blur-sm"
          >
            <CloudPilotLoader
              fullscreen
              label={mfaPending ? 'Verifying your identity...' : 'Authenticating your account...'}
            />
          </motion.div>
        )}
      </AnimatePresence>
    </motion.main>
  )
}

export default Login
