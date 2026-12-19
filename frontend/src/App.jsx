import { lazy, Suspense, useState } from 'react'
import { Construction, LoaderCircle } from 'lucide-react'

import Sidebar from './components/Sidebar'
import Header from './components/Header'

// Lazy-loaded pages
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Incidents = lazy(() => import('./pages/Incidents'))
const LiveLogs = lazy(() => import('./components/logs/LiveLogs'))
const Servers = lazy(() => import('./pages/Servers'))
const Forecasting = lazy(() => import('./pages/Forecasting'))
const ServerDetails = lazy(() => import('./pages/ServerDetails'))
const NetworkPage = lazy(() => import('./pages/Network'))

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
  const [activePage, setActivePage] = useState('Dashboard')
  const [selectedServerId, setSelectedServerId] = useState(null)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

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
    if (activePage === 'Logs') return <LiveLogs />
    if (activePage === 'Network') return <NetworkPage />

    return <ComingSoon title={activePage} />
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
        />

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