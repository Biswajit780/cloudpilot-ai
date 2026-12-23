import CloudPilotErrorState from '../components/CloudPilotErrorState'
import CloudPilotEmptyState from '../components/CloudPilotEmptyState'
import { useCallback, useEffect, useMemo, useState } from 'react'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import {
  Activity,
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Clock,
  Command,
  RefreshCw,
  Server,
  ShieldAlert,
  Wifi,
  Workflow,
} from 'lucide-react'

import {
  getServers,
  getServerIncidents,
  getIncidents,
  getServices,
  getServiceIncidents,
  getContainerSnapshots,
  getContainerIncidents,
  getForecastAlerts,
  getInfrastructureHealth,
  getInfrastructureSummary,
  getInfrastructureChanges,
  getOperationsIntelligenceV4,
} from '../services/api'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'

const ACTIVE = new Set(['ACTIVE', 'OPEN', 'INVESTIGATION REQUIRED', 'WARNING', 'CRITICAL', 'HIGH'])
const BAD = new Set(['OFFLINE', 'DOWN', 'FAILED', 'UNHEALTHY', 'DEGRADED', 'STOPPED', 'EXITED'])
const GOOD = new Set(['ONLINE', 'UP', 'HEALTHY', 'RUNNING', 'ACTIVE'])

function records(payload, ...keys) {
  if (Array.isArray(payload)) return payload
  for (const key of keys) {
    if (Array.isArray(payload?.[key])) return payload[key]
  }
  return []
}

function statusOf(item) {
  return String(
    item?.status || item?.last_status || item?.health_status || item?.state || 'UNKNOWN'
  ).toUpperCase()
}

function containerStatus(item) {
  const state = String(item?.state || '').toLowerCase()
  const health = String(item?.health || '').toLowerCase()

  if (health === 'unhealthy') return 'UNHEALTHY'
  if (['exited', 'dead', 'created', 'stopped'].includes(state)) {
    return state.toUpperCase()
  }
  if (state === 'running' && health === 'healthy') return 'HEALTHY'
  if (state === 'running') return 'RUNNING'
  return 'UNKNOWN'
}

function severityOf(item) {
  return String(item?.severity || item?.priority || 'MEDIUM').toUpperCase()
}

function dateValue(item) {
  return item?.created_at || item?.timestamp || item?.recorded_at ||
    item?.last_observed || item?.updated_at || item?.first_observed || null
}

function formatDate(value) {
  if (!value) return 'Time unavailable'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Time unavailable' : date.toLocaleString()
}

function StatCard({ title, value, detail, icon: Icon, tone = 'blue' }) {
  const tones = {
    blue: 'text-sky-400 bg-sky-500/10',
    green: 'text-emerald-400 bg-emerald-500/10',
    red: 'text-rose-400 bg-rose-500/10',
    amber: 'text-amber-400 bg-amber-500/10',
    violet: 'text-violet-400 bg-violet-500/10',
  }

  return (
    <div className="cp-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm text-slate-400">{title}</p>
          <p className="mt-3 text-3xl font-bold text-white">{value}</p>
          <p className="mt-1 text-xs text-slate-500">{detail}</p>
        </div>
        <div className={`rounded-xl p-3 ${tones[tone] || tones.blue}`}>
          <Icon size={21} />
        </div>
      </div>
    </div>
  )
}

function Badge({ value }) {
  const normalized = String(value || 'UNKNOWN').toUpperCase()
  const style = BAD.has(normalized)
    ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
    : GOOD.has(normalized)
      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
      : 'border-slate-600 bg-slate-800 text-slate-300'

  return (
    <span className={`rounded-full border px-2.5 py-1 text-[10px] font-bold ${style}`}>
      {normalized}
    </span>
  )
}

function Section({ title, subtitle, icon: Icon, children, action }) {
  return (
    <section className="cp-card min-w-0 p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-slate-800 p-2 text-cyan-400">
            <Icon size={18} />
          </div>
          <div>
            <h3 className="font-semibold text-white">{title}</h3>
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}

function Empty({ children = 'No records available.' }) {
  return (
    <CloudPilotEmptyState
      title="No matching records"
      description={children}
      compact
    />
  )
}

function OperationsCommandCenter() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const refresh = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)

    const results = await Promise.allSettled([
      getServers(),
      getServerIncidents(),
      getIncidents(),
      getServices(),
      getServiceIncidents(),
      getContainerSnapshots(),
      getContainerIncidents(),
      getForecastAlerts(),
      getInfrastructureHealth(),
      getInfrastructureSummary(),
      getInfrastructureChanges(20),
      getOperationsIntelligenceV4(),
    ])

    const value = (index, fallback = {}) =>
      results[index].status === 'fulfilled' ? results[index].value : fallback

    const failures = results
      .map((result, index) => result.status === 'rejected' ? index : null)
      .filter((index) => index !== null)

    setData({
      servers: value(0),
      serverIncidents: value(1),
      logIncidents: value(2),
      services: value(3),
      serviceIncidents: value(4),
      containers: value(5),
      containerIncidents: value(6),
      forecasts: value(7),
      infrastructureHealth: value(8),
      infrastructureSummary: value(9),
      infrastructureChanges: value(10),
      operations: value(11),
      failures,
    })

    setError(failures.length === results.length
      ? 'All monitoring sources are currently unavailable.'
      : '')
    setLastUpdated(new Date())
    setLoading(false)
    setRefreshing(false)
  }, [])

  useEffect(() => {
    const initial = setTimeout(() => refresh(), 0)
    const timer = setInterval(() => {
      if (!document.hidden) refresh()
    }, 30000)

    const onVisibility = () => {
      if (!document.hidden) refresh()
    }
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      clearTimeout(initial)
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [refresh])

  const servers = useMemo(
    () => records(data?.servers, 'servers'),
    [data]
  )
  const services = useMemo(
    () => records(data?.services, 'services'),
    [data]
  )
  const containers = useMemo(
    () => records(data?.containers, 'containers'),
    [data]
  )

  const serverIncidents = records(data?.serverIncidents, 'incidents')
  const logIncidents = records(data?.logIncidents, 'incidents')
  const serviceIncidents = records(data?.serviceIncidents, 'incidents')
  const containerIncidents = records(data?.containerIncidents, 'incidents')
  const forecasts = records(data?.forecasts, 'alerts', 'forecasts')
  const changes = records(data?.infrastructureChanges, 'changes')

  const activeIncidents = useMemo(() => {
    const all = [
      ...serverIncidents.map((item) => ({ ...item, source: item.source || 'SERVER' })),
      ...logIncidents.map((item) => ({ ...item, source: item.source || 'LOG' })),
      ...serviceIncidents.map((item) => ({ ...item, source: item.source || 'SERVICE' })),
      ...containerIncidents.map((item) => ({ ...item, source: item.source || 'CONTAINER' })),
    ]

    return all.filter((item) => ACTIVE.has(String(item.status || '').toUpperCase()))
      .sort((a, b) => {
        const rank = { CRITICAL: 0, HIGH: 1, WARNING: 2, MEDIUM: 3, LOW: 4 }
        return (rank[severityOf(a)] ?? 5) - (rank[severityOf(b)] ?? 5)
      })
  }, [serverIncidents, logIncidents, serviceIncidents, containerIncidents])

  const onlineServers = servers.filter((item) => statusOf(item) === 'ONLINE').length
  const offlineServers = servers.filter((item) => BAD.has(statusOf(item))).length

  const upServices = services.filter((item) => statusOf(item) === 'UP').length
  const downServices = services.filter((item) =>
    ['DOWN', 'FAILED', 'UNHEALTHY'].includes(statusOf(item))
  ).length

  const runningContainers = containers.filter((item) =>
    ['RUNNING', 'HEALTHY'].includes(containerStatus(item))
  ).length
  const unhealthyContainers = containers.filter((item) =>
    ['UNHEALTHY', 'EXITED', 'DEAD', 'CREATED', 'STOPPED'].includes(containerStatus(item))
  ).length

  const activeForecasts = forecasts.filter((item) =>
    statusOf(item) === 'ACTIVE'
  ).length

  const health = useMemo(() => {
    const assets = [
      ...servers.map((item) => statusOf(item)),
      ...services.map((item) => statusOf(item)),
      ...containers.map((item) => containerStatus(item)),
    ]
    const known = assets.filter((status) => GOOD.has(status) || BAD.has(status))
    if (!known.length) return null
    const healthy = known.filter((status) => GOOD.has(status)).length
    return Math.round((healthy / known.length) * 100)
  }, [servers, services, containers])

  const healthTone = health === null ? 'UNKNOWN'
    : health >= 90 ? 'HEALTHY'
      : health >= 70 ? 'DEGRADED' : 'CRITICAL'

  const timeline = useMemo(() => {
    const fromOperations = records(data?.operations?.lifecycle, 'timeline')
    const fallback = [
      ...activeIncidents.map((item) => ({
        ...item,
        event_type: item.source || 'INCIDENT',
      })),
      ...changes.map((item) => ({
        ...item,
        event_type: item.event_type || 'INFRASTRUCTURE CHANGE',
      })),
    ]
    return (fromOperations.length ? fromOperations : fallback)
      .slice()
      .sort((a, b) => new Date(dateValue(b) || 0) - new Date(dateValue(a) || 0))
  }, [data, activeIncidents, changes])

  const activeIncidentPagination = useCloudPilotPagination(activeIncidents, 10)
  const timelinePagination = useCloudPilotPagination(timeline, 10)

  const infrastructureHealth = data?.infrastructureHealth || {}
  const infraScore = infrastructureHealth.health_score ??
    infrastructureHealth.score ?? infrastructureHealth.overall_score

  if (loading && !data) {
    return <CloudPilotSkeleton variant="list" count={7} />
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Command className="text-cyan-400" size={22} />
            <h2 className="text-xl font-bold text-white">AI Operations Command Center</h2>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Unified operational visibility across servers, services, containers and infrastructure.
          </p>
          <p className="mt-2 text-xs text-slate-500">
            {lastUpdated ? `Last updated ${lastUpdated.toLocaleTimeString()}` : 'Waiting for telemetry'}
            {' · '}Auto-refresh every 30 seconds
          </p>
        </div>
        <button
          onClick={() => refresh(true)}
          disabled={refreshing}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw size={15} className={refreshing ? 'animate-spin' : ''} />
          Refresh now
        </button>
      </header>

      {error && (
        <CloudPilotErrorState
          title="Monitoring sources unavailable"
          message={error}
          onRetry={() => refresh(true)}
          retrying={refreshing}
        />
      )}

      {data?.failures?.length > 0 && (
        <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-xs text-amber-200">
          Partial telemetry: {data.failures.length} of 12 data sources could not be loaded.
          Missing data is not counted as healthy.
        </div>
      )}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Known asset status score"
          value={health === null ? 'UNKNOWN' : `${health}/100`}
          detail={healthTone === 'UNKNOWN' ? 'Insufficient status data' : healthTone}
          icon={Activity}
          tone={healthTone === 'HEALTHY' ? 'green' : healthTone === 'UNKNOWN' ? 'amber' : 'red'}
        />
        <StatCard
          title="Servers online"
          value={`${onlineServers}/${servers.length}`}
          detail={`${offlineServers} offline or unhealthy`}
          icon={Server}
          tone={offlineServers ? 'red' : 'green'}
        />
        <StatCard
          title="Active incidents"
          value={activeIncidents.length}
          detail="Across available monitoring sources"
          icon={AlertTriangle}
          tone={activeIncidents.length ? 'red' : 'green'}
        />
        <StatCard
          title="Active forecast alerts"
          value={activeForecasts}
          detail="Predictive warnings and risk indicators"
          icon={ShieldAlert}
          tone={activeForecasts ? 'amber' : 'green'}
        />
      </section>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Services UP" value={`${upServices}/${services.length}`}
          detail={`${downServices} down or unhealthy`} icon={Wifi}
          tone={downServices ? 'red' : 'green'} />
        <StatCard title="Containers running" value={`${runningContainers}/${containers.length}`}
          detail={`${unhealthyContainers} unhealthy, stopped, or exited`} icon={Boxes}
          tone={unhealthyContainers ? 'red' : 'green'} />
        <StatCard title="Infrastructure health" value={infraScore ?? 'UNKNOWN'}
          detail="Reported by infrastructure health API" icon={Workflow}
          tone={infraScore === undefined ? 'amber' : 'violet'} />
        <StatCard title="Infrastructure changes" value={changes.length}
          detail="Recent recorded changes" icon={Clock} tone="blue" />
      </section>

      <div className="grid gap-5 xl:grid-cols-2">
        <Section title="Incident command" subtitle="Highest-severity active incidents first"
          icon={AlertTriangle}>
          {activeIncidents.length ? (
            <>
              <div className="space-y-3">
              {activeIncidentPagination.items.map((item, index) => (
                <div key={item.incident_id || item.id || `${item.source}-${index}`}
                  className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-white">
                      {item.component || item.title || item.message || 'Incident'}
                    </p>
                    <Badge value={severityOf(item)} />
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                    {item.message || item.description || 'No incident description supplied.'}
                  </p>
                  <div className="mt-2 flex flex-wrap justify-between gap-2 text-[11px] text-slate-500">
                    <span>{item.hostname || item.server_name || item.server_id || 'Resource not mapped'}</span>
                    <span>{item.source || 'INCIDENT'} · {formatDate(dateValue(item))}</span>
                  </div>
                </div>
              ))}
              </div>
              <CloudPilotPagination
                table={activeIncidentPagination.table}
                totalItems={activeIncidents.length}
              />
            </>
          ) : <Empty>No active incidents reported by available sources.</Empty>}
        </Section>

        <Section title="Environment health" subtitle="Current monitored asset status"
          icon={Activity}>
          <div className="space-y-4">
            {[
              { label: 'Servers', good: onlineServers, bad: offlineServers, total: servers.length },
              { label: 'Services', good: upServices, bad: downServices, total: services.length },
              { label: 'Containers', good: runningContainers, bad: unhealthyContainers, total: containers.length },
            ].map((row) => (
              <div key={row.label}>
                <div className="mb-2 flex justify-between text-sm">
                  <span className="text-slate-300">{row.label}</span>
                  <span className="text-slate-400">{row.good} healthy / {row.total} known</span>
                </div>
                <div className="flex h-2 overflow-hidden rounded-full bg-slate-800">
                  {row.total > 0 && (
                    <>
                      <div className="bg-emerald-500" style={{ width: `${row.good / row.total * 100}%` }} />
                      <div className="bg-rose-500" style={{ width: `${row.bad / row.total * 100}%` }} />
                    </>
                  )}
                </div>
              </div>
            ))}
            <p className="border-t border-slate-800 pt-3 text-xs leading-relaxed text-slate-500">
              Health score uses only assets with recognized healthy or unhealthy states.
              Unknown telemetry is excluded rather than treated as healthy.
            </p>
          </div>
        </Section>

        <Section title="Predictive risk" subtitle="Forecast alerts from the forecasting engine"
          icon={ShieldAlert}>
          {forecasts.length ? (
            <div className="space-y-2">
              {forecasts.slice(0, 7).map((item, index) => (
                <div key={item.alert_id || item.id || index}
                  className="flex items-start justify-between gap-3 rounded-lg bg-slate-900 p-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-200">
                      {item.component || item.metric || item.title || 'Forecast warning'}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {item.hostname || item.server_id || item.message || 'Forecast indicator'}
                    </p>
                  </div>
                  <Badge value={severityOf(item)} />
                </div>
              ))}
            </div>
          ) : <Empty>No forecast alerts returned.</Empty>}
          <p className="mt-3 text-[11px] text-slate-500">
            Forecast warnings indicate projected risk; they are not calibrated probabilities of an incident.
          </p>
        </Section>

        <Section title="Infrastructure intelligence" subtitle="Current component health and recent changes"
          icon={Workflow}>
          <div className="mb-4 grid grid-cols-2 gap-3">
            <div className="rounded-lg bg-slate-900 p-3">
              <p className="text-xs text-slate-500">Health score</p>
              <p className="mt-1 text-2xl font-bold text-white">{infraScore ?? '—'}</p>
            </div>
            <div className="rounded-lg bg-slate-900 p-3">
              <p className="text-xs text-slate-500">Recent changes</p>
              <p className="mt-1 text-2xl font-bold text-white">{changes.length}</p>
            </div>
          </div>
          {changes.length ? (
            <div className="space-y-2">
              {changes.slice(0, 5).map((item, index) => (
                <div key={item.event_id || item.id || index}
                  className="flex items-start justify-between gap-3 border-b border-slate-800 pb-2">
                  <div>
                    <p className="text-xs font-medium text-slate-200">
                      {item.component_name || item.component_type || item.event_type || 'Infrastructure change'}
                    </p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      {item.description || item.change_type || item.server_id || ''}
                    </p>
                  </div>
                  <span className="shrink-0 text-[10px] text-slate-500">
                    {formatDate(dateValue(item))}
                  </span>
                </div>
              ))}
            </div>
          ) : <Empty>No recent infrastructure changes.</Empty>}
        </Section>
      </div>

      <Section title="Unified activity feed" subtitle="Recent lifecycle events and infrastructure changes"
        icon={Clock}>
        {timeline.length ? (
          <>
            <div className="space-y-3">
            {timelinePagination.items.map((item, index) => {
              const label = item.event_type || item.event || item.source || 'ACTIVITY'
              const title = item.message || item.description || item.component ||
                item.title || label
              return (
                <div key={item.event_id || item.id || `${label}-${index}`}
                  className="flex gap-3 border-b border-slate-800 pb-3 last:border-0">
                  <div className="mt-1 rounded-full bg-cyan-500/10 p-2 text-cyan-400">
                    <Activity size={14} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-slate-200">{title}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      {label} · {item.hostname || item.server_id || item.resource_name || 'Resource not mapped'}
                    </p>
                  </div>
                  <span className="shrink-0 text-[10px] text-slate-500">
                    {formatDate(dateValue(item))}
                  </span>
                </div>
              )
            })}
            </div>
            <CloudPilotPagination
              table={timelinePagination.table}
              totalItems={timeline.length}
            />
          </>
        ) : <Empty>No recent activity events available.</Empty>}
      </Section>

      <div className="rounded-xl border border-slate-700/70 bg-slate-900/50 p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <CheckCircle2 size={16} className="text-cyan-400" />
          Command Center data integrity
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          This page aggregates existing CloudPilot monitoring APIs. It does not execute remediation.
          Health is based on recognized asset statuses; missing or unknown telemetry is not classified
          as healthy. Incident correlation and forecast indicators provide investigation context,
          not proof of causation or guaranteed future incidents.
        </p>
      </div>
    </div>
  )
}

export default OperationsCommandCenter
