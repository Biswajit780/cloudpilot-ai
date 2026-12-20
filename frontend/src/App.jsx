import { lazy, Suspense, useEffect, useState } from 'react'
import { Construction, LoaderCircle, AlertTriangle } from 'lucide-react'

import Sidebar from './components/Sidebar'
import Header from './components/Header'
import Login from './pages/Login'
import useBackendConnection from './hooks/useBackendConnection'
import { getAdminSession, logoutAdmin } from './services/api'

// Lazy-loaded pages
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Incidents = lazy(() => import('./pages/Incidents'))
const LiveLogs = lazy(() => import('./components/logs/LiveLogs'))
const Servers = lazy(() => import('./pages/Servers'))
const Forecasting = lazy(() => import('./pages/Forecasting'))
const ServerDetails = lazy(() => import('./pages/ServerDetails'))
const NetworkPage = lazy(() => import('./pages/Network'))
const Services = lazy(() => import('./pages/Services'))
const NotificationCenter = lazy(() => import('./pages/NotificationCenter'))

function ComingSoon({ title }) {
  return (
    <section className="cp-card flex min-h-80 flex-col items-center justify-center text-center">
      <div className="mb-5 rounded-xl bg-blue-500/10 p-4 text-blue-400">
        <Construction size={32} />
      </div>

      <h2 className="text-xl font-bold text-white">{title}</h2>

      <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-400">
        This module is part of the CloudPilot AI roadmap. We will implement
        it step by step and connect it to real infrastructure.
      </p>

      <span className="mt-5 rounded-full border border-cyan-500/20 bg-cyan-500/10 px-4 py-2 text-xs font-semibold text-cyan-400">
        UNDER DEVELOPMENT
      </span>
    </section>
  )
}

function PageLoader() {
  return (
    <div className="cp-card flex min-h-64 items-center justify-center text-slate-400">
      <LoaderCircle className="mr-3 animate-spin" size={22} />
      Loading module...
    </div>
  )
}

function App() {
  const [authStatus, setAuthStatus] = useState('checking')
  const [admin, setAdmin] = useState(null)
  const [authError, setAuthError] = useState('')
  const [activePage, setActivePage] = useState('Dashboard')
  const [selectedServerId, setSelectedServerId] = useState(null)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [logoutError, setLogoutError] = useState('')
  const backendStatus = useBackendConnection(authStatus === 'authenticated')

  useEffect(() => {
    let active = true

    async function checkSession() {
      try {
        const result = await getAdminSession()

        if (active) {
          setAdmin({ username: result.username })
          setAuthStatus('authenticated')
        }
      } catch (error) {
        if (active) {
          if (error.status === 401) {
            setAuthStatus('unauthenticated')
          } else {
            setAuthError(error.message || 'Unable to verify administrator session.')
            setAuthStatus('error')
          }
        }
      }
    }

    checkSession()

    return () => {
      active = false
    }
  }, [])

  function handleLogin(username) {
    setAdmin({ username })
    setAuthError('')
    setAuthStatus('authenticated')
  }

  async function handleLogout() {
    setLogoutError('')

    try {
      await logoutAdmin()
      setAdmin(null)
      setActivePage('Dashboard')
      setSelectedServerId(null)
      setMobileMenuOpen(false)
      setAuthStatus('unauthenticated')
    } catch (error) {
      setLogoutError(error.message || 'Unable to log out. Please try again.')
    }
  }

  function navigateTo(page) {
    setActivePage(page)
    setMobileMenuOpen(false)
  }

  function viewServer(serverId) {
    setSelectedServerId(serverId)
    setActivePage('Server Details')
    setMobileMenuOpen(false)
  }

  function renderPage() {
    if (activePage === 'Server Details' && selectedServerId) {
      return (
        <ServerDetails
          serverId={selectedServerId}
          onBack={() => navigateTo('Servers')}
        />
      )
    }
    if (activePage === 'Servers') {
      return <Servers onViewServer={viewServer} />
    }
    if (activePage === 'Forecasting') return <Forecasting />
    if (activePage === 'Dashboard') return <Dashboard />
    if (activePage === 'Incidents') return <Incidents />
    if (activePage === 'Notification Center') {
      return <NotificationCenter onNavigate={navigateTo} />
    }
    if (activePage === 'Logs') return <LiveLogs />
    if (activePage === 'Network') return <NetworkPage />
    if (activePage === 'Services') return <Services />

    return <ComingSoon title={activePage} />
  }

  if (authStatus === 'checking') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#080f1d] text-slate-400">
        <LoaderCircle className="mr-3 animate-spin text-cyan-400" size={24} />
        Verifying administrator session...
      </div>
    )
  }

  if (authStatus === 'error') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#080f1d] px-4">
        <div className="max-w-md rounded-2xl border border-red-500/20 bg-[#0b1424] p-8 text-center">
          <AlertTriangle className="mx-auto mb-4 text-red-400" size={32} />
          <h2 className="text-lg font-semibold text-white">
            Authentication service unavailable
          </h2>
          <p className="mt-3 text-sm text-slate-400">{authError}</p>
          <button
            onClick={() => window.location.reload()}
            className="mt-6 rounded-lg bg-cyan-500 px-5 py-2 text-sm font-semibold text-[#07111f] hover:bg-cyan-400"
          >
            Retry
          </button>
        </div>
      </div>
    )
  }

  if (authStatus === 'unauthenticated') {
    return <Login onLogin={handleLogin} />
  }

  return (
    <div className="flex min-h-screen bg-[#080f1d]">
      <div className="hidden shrink-0 lg:block">
        <Sidebar
          activePage={activePage}
          onNavigate={navigateTo}
          collapsed={collapsed}
          onToggle={() => setCollapsed((current) => !current)}
        />
      </div>

      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            className="absolute inset-0 bg-black/70"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation"
          />

          <div className="relative z-10 h-full w-72">
            <Sidebar
              activePage={activePage}
              onNavigate={navigateTo}
              collapsed={false}
              onToggle={() => setMobileMenuOpen(false)}
            />
          </div>
        </div>
      )}

      <main className="min-w-0 flex-1">
        <Header
          title={activePage}
          onMobileMenu={() => setMobileMenuOpen(true)}
          onLogout={handleLogout}
          username={admin?.username}
          backendStatus={backendStatus}
          onNavigate={navigateTo}
        />

        {logoutError && (
          <div role="alert" className="mx-5 mt-4 rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-400 md:mx-8">
            {logoutError}
          </div>
        )}

        <div className="mx-auto max-w-[1600px] p-5 md:p-8">
          <Suspense fallback={<PageLoader />}>
            {renderPage()}
          </Suspense>
        </div>
      </main>
    </div>
  )
}

export default App
