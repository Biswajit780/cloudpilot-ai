import {
  lazy,
  Suspense,
  useEffect,
  useState,
  useCallback,
  useRef,
} from 'react'

import {
  Activity,
  Server,
  Cpu,
  HardDrive,
  MemoryStick,
  RefreshCw,
} from 'lucide-react'

import MetricCard from '../components/MetricCard'
import { getMetrics } from '../services/api'

const ChartCard = lazy(
  () => import('../components/charts/ChartCard'),
)

function Dashboard() {
  const [metrics, setMetrics] = useState(null)
  const [history, setHistory] = useState([])
  const [connection, setConnection] = useState('CONNECTING')
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const inFlight = useRef(null)

  const fetchMetrics = useCallback(() => {
  // Reuse an active request instead of starting another.
    if (inFlight.current) {
      return inFlight.current
    }

    const request = (async () => {
      try {
        const response = await getMetrics()

        setMetrics(response)
        setConnection('CONNECTED')
        setError('')
        setLastUpdated(new Date())

        setHistory((previous) => [
          ...previous,
          {
            timestamp: response.system_metrics.timestamp,
            cpu: response.system_metrics.cpu_usage,
            memory: response.system_metrics.memory_usage,
          },
        ].slice(-20))
      } catch (err) {
        setConnection('DISCONNECTED')
        setError(err.message)
      }
    })()

    inFlight.current = request

    request.finally(() => {
      if (inFlight.current === request) {
        inFlight.current = null
      }
    })

    return request
  }, [])

  useEffect(() => {
    let timeoutId
    let cancelled = false

    const scheduleNextPoll = () => {
      clearTimeout(timeoutId)

      if (!cancelled && !document.hidden) {
        timeoutId = setTimeout(pollMetrics, 5000)
      }
    }

    const pollMetrics = async () => {
      if (cancelled || document.hidden) {
        return
      }

      await fetchMetrics()

      scheduleNextPoll()
    }

    const handleVisibilityChange = () => {
      clearTimeout(timeoutId)

      if (!document.hidden) {
        pollMetrics()
      }
    }

    document.addEventListener(
      'visibilitychange',
      handleVisibilityChange,
    )

    if (!document.hidden) {
      timeoutId = setTimeout(pollMetrics, 0)
    }

    return () => {
      cancelled = true
      clearTimeout(timeoutId)

      document.removeEventListener(
        'visibilitychange',
        handleVisibilityChange,
      )
    }
  }, [fetchMetrics])

  const system = metrics?.system_metrics

  const serverStatus = metrics?.status || 'UNKNOWN'

  const connectionColor =
    connection === 'CONNECTED'
      ? 'text-green-400'
      : connection === 'DISCONNECTED'
        ? 'text-red-400'
        : 'text-amber-400'

  return (
    <div className="space-y-7">

      {/* Dashboard heading */}

      <section className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">
            Infrastructure Overview
          </h2>

          <p className="mt-1 text-sm text-slate-400">
            Live monitoring of your Ubuntu development server.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <span className={`flex items-center gap-2 text-xs font-semibold ${connectionColor}`}>
            <span className={`h-2 w-2 rounded-full ${
              connection === 'CONNECTED'
                ? 'bg-green-500'
                : connection === 'DISCONNECTED'
                  ? 'bg-red-500'
                  : 'bg-amber-500'
            }`} />
            API {connection}
          </span>

          <button
            onClick={fetchMetrics}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>
      </section>

      {/* API error */}

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
          Backend connection failed: {error}
          <p className="mt-1 text-xs text-red-400">
            Check whether your FastAPI server is running on port 8000.
          </p>
        </div>
      )}

      {/* Metrics */}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <MetricCard
          title="Registered Servers"
          value={connection === 'CONNECTED' ? '1' : '0'}
          description="Current local development server"
          icon={Server}
          color="blue"
        />

        <MetricCard
          title="CPU Usage"
          value={system ? system.cpu_usage.toFixed(1) : '--'}
          unit="%"
          description="Live CPU utilization"
          icon={Cpu}
          color="cyan"
        />

        <MetricCard
          title="Memory Usage"
          value={system ? system.memory_usage.toFixed(1) : '--'}
          unit="%"
          description={
            system
              ? `${system.available_memory_mb.toFixed(0)} MB available`
              : 'Waiting for backend'
          }
          icon={MemoryStick}
          color="purple"
        />

        <MetricCard
          title="Disk Usage"
          value={system ? system.disk_usage.toFixed(1) : '--'}
          unit="%"
          description="Root filesystem utilization"
          icon={HardDrive}
          color="green"
        />

      </section>

      {/* System status */}

      <section className="cp-card flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="font-semibold text-white">System Health</h3>
          <p className="mt-1 text-xs text-slate-500">
            Status reported by the FastAPI monitoring agent
          </p>
        </div>

        <span className={`text-sm font-bold ${
          serverStatus === 'HEALTHY'
            ? 'text-green-400'
            : serverStatus === 'WARNING'
              ? 'text-amber-400'
              : 'text-slate-400'
        }`}>
          {serverStatus}
        </span>
      </section>

      {/* Charts */}

      {/* Charts */}

      <Suspense
        fallback={
          <div className="cp-card flex min-h-64 items-center justify-center text-slate-400">
            Loading charts...
          </div>
        }
      >
        <section className="grid gap-5 xl:grid-cols-2">

          <ChartCard
            title="CPU Utilization"
            subtitle="Live CPU usage history · Last 20 samples"
            data={history.map((item) => ({
              timestamp: item.timestamp,
              value: item.cpu,
            }))}
            color="#3b82f6"
          />

          <ChartCard
            title="Memory Utilization"
            subtitle="Live memory usage history · Last 20 samples"
            data={history.map((item) => ({
              timestamp: item.timestamp,
              value: item.memory,
            }))}
            color="#06b6d4"
          />

        </section>
      </Suspense>

      {/* Server inventory */}

      <section className="cp-card">
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h3 className="font-semibold text-white">Server Inventory</h3>
            <p className="mt-1 text-xs text-slate-500">
              Registered infrastructure
            </p>
          </div>

          <Activity size={20} className="text-blue-400" />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-left text-sm">
            <thead>
              <tr className="border-b border-slate-700 text-xs uppercase text-slate-500">
                <th className="px-3 py-3">Server</th>
                <th className="px-3 py-3">CPU</th>
                <th className="px-3 py-3">Memory</th>
                <th className="px-3 py-3">Disk</th>
                <th className="px-3 py-3">Status</th>
              </tr>
            </thead>

            <tbody>
              <tr>
                <td className="px-3 py-4 font-medium text-slate-200">
                  Ubuntu-Development
                </td>

                <td className="px-3 py-4 text-slate-300">
                  {system ? `${system.cpu_usage.toFixed(1)}%` : '--'}
                </td>

                <td className="px-3 py-4 text-slate-300">
                  {system ? `${system.memory_usage.toFixed(1)}%` : '--'}
                </td>

                <td className="px-3 py-4 text-slate-300">
                  {system ? `${system.disk_usage.toFixed(1)}%` : '--'}
                </td>

                <td className="px-3 py-4">
                  <span className={`text-xs font-semibold ${
                    serverStatus === 'HEALTHY'
                      ? 'text-green-400'
                      : serverStatus === 'WARNING'
                        ? 'text-amber-400'
                        : 'text-slate-400'
                  }`}>
                    {connection === 'CONNECTED' ? serverStatus : connection}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div className="text-right text-xs text-slate-500">
        {lastUpdated
          ? `Last updated: ${lastUpdated.toLocaleTimeString()}`
          : 'Waiting for first metrics response'}
      </div>

    </div>
  )
}

export default Dashboard