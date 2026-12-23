import {
  lazy,
  Suspense,
  useEffect,
  useState,
  useCallback,
  useRef,
  useMemo,
} from 'react'

import {
  Activity,
  Server,
  Cpu,
  HardDrive,
  MemoryStick,
  RefreshCw,
  AlertTriangle,
  ShieldCheck,
  Container,
  Clock,
  Wifi,
  WifiOff,
  TrendingUp,
  Boxes,
  ArrowUpRight,
} from 'lucide-react'

import MetricCard from '../components/MetricCard'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import CloudPilotErrorState from '../components/CloudPilotErrorState'
import { getMetrics } from '../services/api'
import {
  getServers,
  getIncidents,
  getServerIncidents,
  getFleetCapacityIntelligence,
  getInfrastructureHealth,
  getInfrastructureSummary,
  getContainerSnapshots,
  getContainerIncidents,
} from '../services/api'

const ChartCard = lazy(
  () => import('../components/charts/ChartCard'),
)

function records(payload, key) {
  if (Array.isArray(payload)) return payload
  if (Array.isArray(payload?.[key])) return payload[key]
  return []
}

function formatTime(value) {
  if (!value) return 'Time unavailable'

  const date = new Date(value)

  return Number.isNaN(date.getTime())
    ? 'Time unavailable'
    : date.toLocaleString()
}

function StatusBadge({ status }) {
  const value = String(status || 'UNKNOWN').toUpperCase()

  const styles = {
    HEALTHY: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    ONLINE: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    ACTIVE: 'border-red-500/20 bg-red-500/10 text-red-400',
    CRITICAL: 'border-red-500/20 bg-red-500/10 text-red-400',
    WARNING: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    STALE: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    OFFLINE: 'border-red-500/20 bg-red-500/10 text-red-400',
    UNHEALTHY: 'border-red-500/20 bg-red-500/10 text-red-400',
    INSUFFICIENT_DATA: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
    UNKNOWN: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
  }

  return (
    <span className={`inline-flex rounded-full border px-2.5 py-1 text-[10px] font-bold tracking-wide ${
      styles[value] || styles.UNKNOWN
    }`}>
      {value.replaceAll('_', ' ')}
    </span>
  )
}

function OverviewCard({
  title,
  value,
  detail,
  icon: Icon,
  tone = 'cyan',
  status,
}) {
  const tones = {
    cyan: 'bg-cyan-500/10 text-cyan-400',
    blue: 'bg-blue-500/10 text-blue-400',
    red: 'bg-red-500/10 text-red-400',
    amber: 'bg-amber-500/10 text-amber-400',
    green: 'bg-emerald-500/10 text-emerald-400',
    purple: 'bg-purple-500/10 text-purple-400',
  }

  return (
    <article className="cp-card min-w-0 p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm text-slate-400">{title}</p>
          <p className="mt-3 text-3xl font-bold tracking-tight text-white">
            {value ?? '—'}
          </p>
        </div>

        <div className={`rounded-xl p-3 ${tones[tone] || tones.cyan}`}>
          <Icon size={21} />
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-500">{detail}</p>
        {status && <StatusBadge status={status} />}
      </div>
    </article>
  )
}

function SectionHeading({ title, description, icon: Icon }) {
  return (
    <div className="mb-4 flex items-center gap-3">
      <div className="rounded-lg bg-slate-800 p-2 text-cyan-400">
        <Icon size={18} />
      </div>
      <div>
        <h3 className="font-semibold text-white">{title}</h3>
        {description && (
          <p className="mt-0.5 text-xs text-slate-500">{description}</p>
        )}
      </div>
    </div>
  )
}

function Dashboard() {
  const [metrics, setMetrics] = useState(null)
  const [history, setHistory] = useState([])
  const [connection, setConnection] = useState('CONNECTING')
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const [overview, setOverview] = useState(null)
  const [overviewLoading, setOverviewLoading] = useState(true)
  const [overviewRefreshing, setOverviewRefreshing] = useState(false)
  const [overviewError, setOverviewError] = useState('')
  const [sourceFailures, setSourceFailures] = useState([])

  const inFlight = useRef(null)

  const fetchMetrics = useCallback(() => {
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
        setError(err.message || 'Unable to load live system metrics.')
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

  const refreshOverview = useCallback(async (manual = false) => {
    if (manual) setOverviewRefreshing(true)

    const names = [
      'Servers',
      'Incidents',
      'Server incidents',
      'Fleet capacity',
      'Infrastructure health',
      'Infrastructure summary',
      'Containers',
      'Container incidents',
    ]

    const results = await Promise.allSettled([
      getServers(),
      getIncidents(),
      getServerIncidents(),
      getFleetCapacityIntelligence(),
      getInfrastructureHealth(),
      getInfrastructureSummary(),
      getContainerSnapshots(),
      getContainerIncidents(),
    ])

    const value = (index) =>
      results[index].status === 'fulfilled'
        ? results[index].value
        : null

    const failures = results
      .map((result, index) =>
        result.status === 'rejected' ? names[index] : null,
      )
      .filter(Boolean)

    const nextOverview = {
      servers: value(0),
      incidents: value(1),
      serverIncidents: value(2),
      capacity: value(3),
      infrastructureHealth: value(4),
      infrastructureSummary: value(5),
      containers: value(6),
      containerIncidents: value(7),
    }

    setOverview(nextOverview)
    setSourceFailures(failures)
    setOverviewError(
      failures.length === names.length
        ? 'All dashboard data sources are currently unavailable.'
        : '',
    )

    setOverviewLoading(false)
    setOverviewRefreshing(false)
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
      if (cancelled || document.hidden) return

      await fetchMetrics()

      scheduleNextPoll()
    }

    const handleVisibilityChange = () => {
      clearTimeout(timeoutId)

      if (!document.hidden) {
        pollMetrics()
      }
    }

    document.addEventListener('visibilitychange', handleVisibilityChange)

    if (!document.hidden) {
      timeoutId = setTimeout(pollMetrics, 0)
    }

    return () => {
      cancelled = true
      clearTimeout(timeoutId)
      document.removeEventListener('visibilitychange', handleVisibilityChange)
    }
  }, [fetchMetrics])

  useEffect(() => {
    const initial = setTimeout(() => refreshOverview(), 0)

    const interval = setInterval(() => {
      if (!document.hidden) refreshOverview()
    }, 30000)

    const onVisibility = () => {
      if (!document.hidden) refreshOverview()
    }

    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      clearTimeout(initial)
      clearInterval(interval)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [refreshOverview])

  const system = metrics?.system_metrics
  const serverList = useMemo(
    () => records(overview?.servers, 'servers'),
    [overview],
  )

  const logIncidents = useMemo(
    () => records(overview?.incidents, 'incidents'),
    [overview],
  )

  const serverIncidents = useMemo(
    () => records(overview?.serverIncidents, 'incidents'),
    [overview],
  )

  const containers = useMemo(
    () => records(overview?.containers, 'containers'),
    [overview],
  )

  const containerIncidents = useMemo(
    () => records(overview?.containerIncidents, 'incidents'),
    [overview],
  )

  const onlineServers = serverList.filter(
    (server) => server.status === 'ONLINE',
  ).length

  const offlineServers = serverList.filter(
    (server) => server.status !== 'ONLINE',
  ).length

  const staleAgents = serverList.filter(
    (server) => server.agent_health === 'STALE',
  ).length

  const activeLogIncidents = logIncidents.filter(
    (item) => item.status === 'ACTIVE',
  )

  const activeServerIncidents = serverIncidents.filter(
    (item) => item.status === 'ACTIVE',
  )

  const activeContainerIncidents = containerIncidents.filter(
    (item) => item.status === 'ACTIVE',
  )

  const severitySummary = overview?.incidents?.severity_summary || {}

  const activeIncidentCount =
    activeLogIncidents.length +
    activeServerIncidents.length +
    activeContainerIncidents.length

  const capacitySummary = overview?.capacity?.summary || {}
  const infrastructureHealth = overview?.infrastructureHealth
  const infrastructureSummary = overview?.infrastructureSummary

  const recentActivity = useMemo(() => {
    const items = [
      ...logIncidents.map((item) => ({
        ...item,
        source: 'Incident',
        time: item.last_observed || item.updated_at || item.created_at,
      })),
      ...serverIncidents.map((item) => ({
        ...item,
        source: 'Server incident',
        time: item.last_observed || item.updated_at || item.created_at,
      })),
      ...containerIncidents.map((item) => ({
        ...item,
        source: 'Container incident',
        time: item.last_observed || item.updated_at || item.created_at,
      })),
    ]

    return items
      .filter((item) => item.time)
      .sort((a, b) => new Date(b.time) - new Date(a.time))
      .slice(0, 6)
  }, [logIncidents, serverIncidents, containerIncidents])

  const metricsAvailable = Boolean(system)
  const overviewAvailable = Boolean(overview)

  return (
    <div className="space-y-7">

      {/* Header */}

      <section className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-white">
              Operations Dashboard
            </h1>
            <StatusBadge status={connection === 'CONNECTED' ? 'ONLINE' : connection} />
          </div>

          <p className="mt-1 text-sm text-slate-400">
            Unified visibility across your infrastructure, incidents and capacity.
          </p>

          <p className="mt-2 text-xs text-slate-500">
            {lastUpdated
              ? `Live metrics updated ${lastUpdated.toLocaleTimeString()}`
              : 'Waiting for live metrics'}
            {' · '}Overview refreshes every 30 seconds
          </p>
        </div>

        <button
          onClick={() => {
            fetchMetrics()
            refreshOverview(true)
          }}
          disabled={overviewRefreshing}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2.5 text-sm text-slate-200 transition hover:border-cyan-500/40 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw
            size={15}
            className={overviewRefreshing ? 'animate-spin' : ''}
          />
          Refresh dashboard
        </button>
      </section>

      {overviewError && (
        <CloudPilotErrorState
          title="Dashboard data unavailable"
          message={overviewError}
          onRetry={() => refreshOverview(true)}
          retrying={overviewRefreshing}
        />
      )}

      {sourceFailures.length > 0 && !overviewError && (
        <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-4">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-400" />
            <div>
              <p className="text-sm font-semibold text-amber-300">
                Partial dashboard data
              </p>
              <p className="mt-1 text-xs text-amber-200/70">
                Some monitoring sources could not be reached:
                {' '}{sourceFailures.join(', ')}.
                Unavailable data is not counted as healthy.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Fleet overview */}

      <section>
        <SectionHeading
          title="Fleet overview"
          description="Current infrastructure availability and operational risk"
          icon={Boxes}
        />

        {overviewLoading ? (
          <CloudPilotSkeleton variant="cards" count={4} compact />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <OverviewCard
              title="Registered servers"
              value={overviewAvailable ? serverList.length : '—'}
              detail="Discovered infrastructure"
              icon={Server}
              tone="blue"
            />

            <OverviewCard
              title="Online servers"
              value={overviewAvailable && overview?.servers
                ? onlineServers
                : '—'}
              detail={`${offlineServers} offline or unavailable`}
              icon={Wifi}
              tone="green"
            />

            <OverviewCard
              title="Active incidents"
              value={overviewAvailable ? activeIncidentCount : '—'}
              detail={`${activeServerIncidents.length} server incidents`}
              icon={AlertTriangle}
              tone={activeIncidentCount > 0 ? 'red' : 'green'}
            />

            <OverviewCard
              title="Infrastructure health"
              value={infrastructureHealth?.score != null
                ? `${infrastructureHealth.score}%`
                : '—'}
              detail="Infrastructure health assessment"
              icon={ShieldCheck}
              tone="purple"
              status={infrastructureHealth?.status}
            />
          </div>
        )}
      </section>

      {/* Live host metrics */}

      <section>
        <SectionHeading
          title="Live system performance"
          description="Metrics from the currently connected monitoring agent"
          icon={Activity}
        />

        {error && (
          <CloudPilotErrorState
            title="Live metrics connection failed"
            message={`${error} Check whether your FastAPI server is running on port 8000.`}
            onRetry={fetchMetrics}
            compact
          />
        )}

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            title="CPU Usage"
            value={metricsAvailable ? system.cpu_usage.toFixed(1) : '--'}
            unit="%"
            description="Live CPU utilization"
            icon={Cpu}
            color="blue"
          />

          <MetricCard
            title="Memory Usage"
            value={metricsAvailable ? system.memory_usage.toFixed(1) : '--'}
            unit="%"
            description={metricsAvailable
              ? `${system.available_memory_mb.toFixed(0)} MB available`
              : 'Waiting for metrics'}
            icon={MemoryStick}
            color="purple"
          />

          <MetricCard
            title="Disk Usage"
            value={metricsAvailable ? system.disk_usage.toFixed(1) : '--'}
            unit="%"
            description="Root filesystem utilization"
            icon={HardDrive}
            color="green"
          />

          <MetricCard
            title="Agent connection"
            value={connection}
            description="Monitoring API connectivity"
            icon={connection === 'CONNECTED' ? Wifi : WifiOff}
            color={connection === 'CONNECTED' ? 'green' : 'blue'}
          />
        </div>
      </section>

      {/* Performance charts */}

      <section>
        <SectionHeading
          title="Performance trends"
          description="Recent CPU and memory utilization samples"
          icon={TrendingUp}
        />

        <Suspense
          fallback={<CloudPilotSkeleton variant="charts" count={2} />}
        >
          <div className="grid gap-5 xl:grid-cols-2">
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
          </div>
        </Suspense>
      </section>

      {/* Incidents and capacity */}

      <section className="grid gap-5 xl:grid-cols-2">

        <div className="cp-card p-5">
          <SectionHeading
            title="Incident intelligence"
            description="Current incident severity and operational workload"
            icon={AlertTriangle}
          />

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-red-500/20 bg-red-500/5 p-4">
              <p className="text-xs text-slate-400">Critical</p>
              <p className="mt-2 text-2xl font-bold text-red-400">
                {overviewAvailable && overview?.incidents
                  ? severitySummary.CRITICAL ?? 0
                  : '—'}
              </p>
            </div>

            <div className="rounded-xl border border-orange-500/20 bg-orange-500/5 p-4">
              <p className="text-xs text-slate-400">High</p>
              <p className="mt-2 text-2xl font-bold text-orange-400">
                {overviewAvailable && overview?.incidents
                  ? severitySummary.HIGH ?? 0
                  : '—'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Active server incidents</p>
              <p className="mt-2 text-2xl font-bold text-white">
                {overview?.serverIncidents
                  ? activeServerIncidents.length
                  : '—'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Active container incidents</p>
              <p className="mt-2 text-2xl font-bold text-white">
                {overview?.containerIncidents
                  ? activeContainerIncidents.length
                  : '—'}
              </p>
            </div>
          </div>

          <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-4">
            <span className="text-xs text-slate-500">
              Total active across available sources
            </span>
            <span className="text-lg font-bold text-white">
              {overviewAvailable ? activeIncidentCount : '—'}
            </span>
          </div>
        </div>

        <div className="cp-card p-5">
          <SectionHeading
            title="Fleet capacity"
            description="Resource headroom and investigation priorities"
            icon={TrendingUp}
          />

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Investigation queue</p>
              <p className="mt-2 text-2xl font-bold text-white">
                {overview?.capacity?.summary
                  ? capacitySummary.servers_requiring_investigation ?? 0
                  : '—'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Fleet health score</p>
              <p className="mt-2 text-2xl font-bold text-cyan-300">
                {capacitySummary.combined_fleet_health_score != null
                  ? `${capacitySummary.combined_fleet_health_score}/100`
                  : '—'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Fresh metrics</p>
              <p className="mt-2 text-2xl font-bold text-emerald-400">
                {capacitySummary.fresh_metrics ?? '—'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Stale metrics</p>
              <p className="mt-2 text-2xl font-bold text-amber-400">
                {capacitySummary.stale_metrics ?? '—'}
              </p>
            </div>
          </div>

          <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-4">
            <span className="text-xs text-slate-500">
              Fleet status
            </span>
            <StatusBadge status={capacitySummary.fleet_status} />
          </div>
        </div>
      </section>

      {/* Infrastructure and containers */}

      <section className="grid gap-5 xl:grid-cols-2">

        <div className="cp-card p-5">
          <SectionHeading
            title="Infrastructure intelligence"
            description="Inventory changes and configuration health"
            icon={Boxes}
          />

          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-400">Changes in last 24 hours</span>
              <span className="font-semibold text-white">
                {infrastructureSummary?.changes_last_24_hours ?? '—'}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-400">Discovered assets</span>
              <span className="font-semibold text-white">
                {infrastructureSummary?.total_components ??
                  infrastructureSummary?.total_assets ??
                  '—'}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-400">Configuration drift</span>
              <span className="font-semibold text-white">
                {infrastructureSummary?.total_drifted_components ?? '—'}
              </span>
            </div>

            <div className="border-t border-slate-800 pt-4">
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-500">Infrastructure status</span>
                <StatusBadge status={infrastructureHealth?.status} />
              </div>
            </div>
          </div>
        </div>

        <div className="cp-card p-5">
          <SectionHeading
            title="Container observability"
            description="Container inventory and active health issues"
            icon={Container}
          />

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Monitored containers</p>
              <p className="mt-2 text-2xl font-bold text-white">
                {overview?.containers ? containers.length : '—'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
              <p className="text-xs text-slate-400">Active container incidents</p>
              <p className="mt-2 text-2xl font-bold text-red-400">
                {overview?.containerIncidents
                  ? activeContainerIncidents.length
                  : '—'}
              </p>
            </div>
          </div>

          <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-4">
            <span className="text-xs text-slate-500">Telemetry status</span>
            <StatusBadge status={overview?.containers?.status} />
          </div>
        </div>
      </section>

      {/* Server fleet and recent activity */}

      <section className="grid gap-5 xl:grid-cols-2">

        <div className="cp-card p-5">
          <SectionHeading
            title="Server fleet status"
            description="Latest availability and agent heartbeat state"
            icon={Server}
          />

          {overviewLoading ? (
            <CloudPilotSkeleton variant="list" count={3} compact />
          ) : serverList.length ? (
            <div className="space-y-3">
              {serverList.slice(0, 6).map((server) => (
                <div
                  key={server.server_id}
                  className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3 last:border-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-200">
                      {server.hostname || server.server_id}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {server.environment || 'Unassigned'}
                      {' · '}
                      Agent {server.agent_health || 'UNKNOWN'}
                    </p>
                  </div>

                  <StatusBadge status={server.status} />
                </div>
              ))}

              {serverList.length > 6 && (
                <p className="pt-1 text-xs text-slate-500">
                  Showing 6 of {serverList.length} registered servers.
                </p>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-700 p-6 text-center">
              <Server size={24} className="mx-auto text-slate-500" />
              <p className="mt-2 text-sm text-slate-400">
                {overview?.servers
                  ? 'No servers have been registered yet.'
                  : 'Server inventory is unavailable.'}
              </p>
            </div>
          )}

          {overviewAvailable && (
            <div className="mt-4 flex flex-wrap gap-4 border-t border-slate-800 pt-4 text-xs">
              <span className="text-emerald-400">
                Online: {onlineServers}
              </span>
              <span className="text-red-400">
                Offline: {offlineServers}
              </span>
              <span className="text-amber-400">
                Stale agents: {staleAgents}
              </span>
            </div>
          )}
        </div>

        <div className="cp-card p-5">
          <SectionHeading
            title="Recent incident activity"
            description="Latest incident observations across monitoring sources"
            icon={Clock}
          />

          {overviewLoading ? (
            <CloudPilotSkeleton variant="list" count={3} compact />
          ) : recentActivity.length ? (
            <div className="space-y-4">
              {recentActivity.map((item, index) => (
                <div
                  key={`${item.incident_id || item.id || item.component || 'activity'}-${index}`}
                  className="flex items-start gap-3"
                >
                  <div className="mt-1 rounded-lg bg-slate-800 p-2 text-amber-400">
                    <AlertTriangle size={15} />
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="truncate text-sm font-medium text-slate-200">
                        {item.component || item.title || item.incident_id || 'Incident'}
                      </p>
                      <StatusBadge status={item.severity || item.status} />
                    </div>

                    <p className="mt-1 text-xs text-slate-500">
                      {item.source} · {formatTime(item.time)}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-700 p-6 text-center">
              <ShieldCheck size={24} className="mx-auto text-emerald-400" />
              <p className="mt-2 text-sm text-slate-400">
                {overviewAvailable
                  ? 'No recent incident activity with timestamps.'
                  : 'Incident activity is unavailable.'}
              </p>
            </div>
          )}
        </div>
      </section>

      {/* Footer */}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4 text-xs text-slate-500">
        <span>CloudPilot AI · Infrastructure Operations</span>
        <span className="flex items-center gap-2">
          <ArrowUpRight size={13} />
          {overviewRefreshing ? 'Updating operational data…' : 'Operational overview'}
        </span>
      </div>

    </div>
  )
}

export default Dashboard
