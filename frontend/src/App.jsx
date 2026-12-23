import ScrollToTopButton from './components/ScrollToTopButton'
import { lazy, Suspense, useEffect, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import useSmoothScroll from './hooks/useSmoothScroll'
import { Construction, AlertTriangle } from 'lucide-react'
import CloudPilotLoader from './components/CloudPilotLoader'

import Sidebar from './components/Sidebar'
import Header from './components/Header'
import Login from './pages/Login'
import useBackendConnection from './hooks/useBackendConnection'
import { getAdminSession, logoutAdmin } from './services/api'

// Lazy-loaded pages
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Incidents = lazy(() => import('./pages/Incidents'))
const OperationsIntelligence = lazy(() => import('./pages/OperationsIntelligence'))
const OperationsCommandCenter = lazy(() => import('./pages/OperationsCommandCenter'))
const LiveLogs = lazy(() => import('./components/logs/LiveLogs'))
const Servers = lazy(() => import('./pages/Servers'))
const Forecasting = lazy(() => import('./pages/Forecasting'))
const ServerDetails = lazy(() => import('./pages/ServerDetails'))
const NetworkPage = lazy(() => import('./pages/Network'))
const Services = lazy(() => import('./pages/Services'))
const NotificationCenter = lazy(() => import('./pages/NotificationCenter'))
const Observability = lazy(() => import('./pages/Observability'))
const Infrastructure = lazy(() => import('./pages/Infrastructure'))
const InfrastructureRelationships = lazy(() => import('./pages/InfrastructureRelationships'))
const FleetCapacity = lazy(() => import('./pages/FleetCapacity'))
const Security = lazy(() => import('./pages/Security'))
const UserManagement = lazy(() => import('./pages/UserManagement'))
const GroupManagement = lazy(() => import('./pages/GroupManagement'))
const RecycleBin = lazy(() => import('./pages/RecycleBin'))
const GuestAccess = lazy(() => import('./pages/GuestAccess'))
const ChangePassword = lazy(() => import('./pages/ChangePassword'))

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
  return <CloudPilotLoader label="Preparing module..." />
}

function AuthTransitionOverlay({ type }) {
  const label = type === 'logout'
    ? 'Securing your session...'
    : 'Preparing your workspace...'

  return (
    <AnimatePresence>
      {type && (
        <motion.div
          key={type}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-0 z-[100] flex items-center justify-center bg-[#080f1d]/95 backdrop-blur-sm"
        >
          <CloudPilotLoader label={label} fullscreen />
        </motion.div>
      )}
    </AnimatePresence>
  )
}

function App() {
  useSmoothScroll()
  const prefersReducedMotion = useReducedMotion()
  const [authStatus, setAuthStatus] = useState('checking')
  const [admin, setAdmin] = useState(null)
  const [authError, setAuthError] = useState('')
  const [activePage, setActivePage] = useState('Dashboard')
  const [selectedServerId, setSelectedServerId] = useState(null)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [logoutError, setLogoutError] = useState('')
  const [authTransition, setAuthTransition] = useState('')
  const backendStatus = useBackendConnection(authStatus === 'authenticated')

  useEffect(() => {
    if (!authTransition) return undefined

    const timer = window.setTimeout(() => {
      setAuthTransition('')
    }, 850)

    return () => window.clearTimeout(timer)
  }, [authTransition])

  useEffect(() => {
    let active = true

    async function checkSession() {
      try {
        const result = await getAdminSession()

        if (active) {
          setAdmin(result)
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

  function handleLogin(identity) {
    setAuthTransition('login')
    setAdmin(identity)
    setAuthError('')
    setActivePage('Dashboard')
    setSelectedServerId(null)
    setMobileMenuOpen(false)
    setAuthStatus('authenticated')
  }

  async function handleLogout() {
    setLogoutError('')
    setAuthTransition('logout')

    try {
      await logoutAdmin()
      setAdmin(null)
      setActivePage('Dashboard')
      setSelectedServerId(null)
      setMobileMenuOpen(false)
      setAuthStatus('unauthenticated')
    } catch (error) {
      setAuthTransition('')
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
    if (activePage === 'Operations Intelligence') return <OperationsIntelligence />
    if (activePage === 'AI Operations Command Center') return <OperationsCommandCenter />
    if (activePage === 'Notification Center') {
      return <NotificationCenter onNavigate={navigateTo} />
    }
    if (activePage === 'Logs') return <LiveLogs />
    if (activePage === 'Network') return <NetworkPage />
    if (activePage === 'Services') return <Services />
    if (activePage === 'Observability') return <Observability admin={admin} />
    if (activePage === 'Infrastructure') return <Infrastructure />
    if (activePage === 'Infrastructure Relationships') return <InfrastructureRelationships />
    if (activePage === 'Fleet Capacity') return <FleetCapacity />
    if (activePage === 'Security') return <Security />
    if (activePage === 'User Management') return <UserManagement admin={admin} />
    if (activePage === 'Group Management') return <GroupManagement admin={admin} />
    if (activePage === 'Recycle Bin') return <RecycleBin admin={admin} />
    if (activePage === 'Guest Access') return <GuestAccess admin={admin} />

    return <ComingSoon title={activePage} />
  }

  if (authStatus === 'checking') {
    return (
      <CloudPilotLoader
        fullscreen
        label="Verifying your secure session..."
      />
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
    return (
      <>
        <Login onLogin={handleLogin} />
        <AuthTransitionOverlay type={authTransition} />
      </>
    )
  }

  if (admin?.force_password_change) {
    return (
      <Suspense fallback={<PageLoader />}>
        <ChangePassword
          forced
          onComplete={async () => {
            const refreshed = await getAdminSession()
            setAdmin(refreshed)
          }}
        />
      </Suspense>
    )
  }

  return (
    <div className="flex min-h-screen bg-[#080f1d]">
      <div className="hidden shrink-0 lg:block">
        <Sidebar
          activePage={activePage}
          onNavigate={navigateTo}
          collapsed={collapsed}
          onToggle={() => setCollapsed((current) => !current)}
          admin={admin}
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
              admin={admin}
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
          canViewNotifications={
            admin?.role === 'SUPER_ADMIN' ||
            admin?.permissions?.includes('notifications:read')
          }
          onNavigate={navigateTo}
        />

        {logoutError && (
          <div role="alert" className="mx-5 mt-4 rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-400 md:mx-8">
            {logoutError}
          </div>
        )}

        <div className="mx-auto max-w-[1600px] p-5 md:p-8">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={`${activePage}:${selectedServerId || ''}`}
              initial={
                prefersReducedMotion
                  ? { opacity: 0 }
                  : { opacity: 0, y: 8 }
              }
              animate={{ opacity: 1, y: 0 }}
              exit={{
                opacity: 0,
                y: prefersReducedMotion ? 0 : -4,
              }}
              transition={{
                duration: prefersReducedMotion ? 0.1 : 0.18,
                ease: 'easeOut',
              }}
            >
              <Suspense fallback={<PageLoader />}>
                {renderPage()}
              </Suspense>
            </motion.div>
          </AnimatePresence>
        </div>
      </main>
      <ScrollToTopButton />
      <AuthTransitionOverlay type={authTransition} />
    </div>
  )
}

export default App
