import CloudPilotErrorState from '../components/CloudPilotErrorState'
import CloudPilotEmptyState from '../components/CloudPilotEmptyState'
import { useCallback, useEffect, useMemo, useState } from 'react'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Database,
  RefreshCw,
  Server,
  ShieldCheck,
  Container,
  Network,
  Cpu,
  HardDrive,
  TrendingUp,
  Link2,
  ChevronRight,
} from 'lucide-react'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js'
import { Line } from 'react-chartjs-2'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'
import {
  getObservabilitySummary,
  getSecurityAuditEvents,
  getContainerSnapshots,
  getContainerHistory,
  getContainerIncidents,
  acknowledgeContainerIncident,
  reopenContainerIncident,
  getContainerForecasts,
  getContainerCorrelations,
} from '../services/api'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
  Filler,
)

function formatNumber(value, digits = 1) {
  const number = Number(value)
  return Number.isFinite(number) ? number.toFixed(digits) : '—'
}

function formatDate(value) {
  if (!value) return 'Not available'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function formatDuration(seconds) {
  if (!Number.isFinite(Number(seconds))) return '—'
  const value = Math.max(0, Number(seconds))
  const hours = Math.floor(value / 3600)
  const minutes = Math.floor((value % 3600) / 60)
  const remaining = Math.floor(value % 60)

  if (hours) return `${hours}h ${minutes}m`
  if (minutes) return `${minutes}m ${remaining}s`
  return `${remaining}s`
}

function formatBytes(value) {
  const bytes = Number(value)
  if (!Number.isFinite(bytes)) return '—'
  if (bytes < 1024) return `${bytes.toFixed(0)} B`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${(bytes / 1024 ** 3).toFixed(2)} GB`
}

function formatRate(value) {
  const rate = Number(value)
  if (!Number.isFinite(rate)) return '—'
  return `${formatBytes(rate)}/s`
}

function StatusBadge({ status }) {
  const normalized = String(status || 'UNKNOWN').toUpperCase()
  const healthy = ['HEALTHY', 'RUNNING', 'SUCCESS', 'ACCEPTED', 'RESOLVED'].includes(normalized)
  const warning = ['WARNING', 'STALE', 'MEDIUM', 'PENDING', 'HIGH'].includes(normalized)
  const danger = ['CRITICAL', 'DEGRADED', 'FAILED', 'ERROR', 'REJECTED', 'UNHEALTHY', 'STOPPED', 'ACTIVE'].includes(normalized)

  const styles = healthy
    ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400'
    : warning
      ? 'border-amber-500/20 bg-amber-500/10 text-amber-400'
      : danger
        ? 'border-rose-500/20 bg-rose-500/10 text-rose-400'
        : 'border-slate-500/20 bg-slate-500/10 text-slate-400'

  return (
    <span className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${styles}`}>
      {normalized}
    </span>
  )
}

function MetricCard({ title, value, subtitle, icon: Icon }) {
  return (
    <section className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{title}</p>
        <Icon size={19} className="text-cyan-400" />
      </div>
      <p className="mt-4 text-2xl font-bold text-white">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
    </section>
  )
}

function Section({ title, icon: Icon, children, action }) {
  return (
    <section className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-5">
      <div className="mb-5 flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 font-semibold text-white">
          <Icon size={19} className="text-cyan-400" />
          {title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function RequestHistory({ history = [] }) {
  const maxRequests = Math.max(
    1,
    ...history.map((bucket) => Number(bucket.requests) || 0),
  )

  return (
    <Section title="API request history · 60 minutes" icon={Activity}>
      {history.length ? (
        <>
          <div className="flex h-36 items-end gap-px" role="img" aria-label="Requests per minute over the last hour">
            {history.map((bucket, index) => {
              const requests = Number(bucket.requests) || 0
              const errors = (Number(bucket.errors_4xx) || 0)
                + (Number(bucket.errors_5xx) || 0)
              const height = requests
                ? Math.max(3, (requests / maxRequests) * 100)
                : 1
              const errorHeight = requests
                ? (errors / requests) * height
                : 0

              return (
                <div
                  key={`${bucket.timestamp}-${index}`}
                  className="group relative flex h-full flex-1 items-end"
                  title={`${formatDate(bucket.timestamp)} · ${requests} requests · ${errors} errors`}
                >
                  <div
                    className="relative w-full rounded-t-sm bg-cyan-500/70"
                    style={{ height: `${height}%`, minHeight: requests ? 3 : 1 }}
                  >
                    {errorHeight > 0 && (
                      <div
                        className="absolute bottom-0 w-full rounded-t-sm bg-rose-500"
                        style={{ height: `${(errorHeight / height) * 100}%` }}
                      />
                    )}
                  </div>
                </div>
              )
            })}
          </div>
          <div className="mt-3 flex flex-wrap justify-between gap-3 text-xs text-slate-500">
            <span>60 minutes ago</span>
            <span className="flex items-center gap-3">
              <span><span className="mr-1 inline-block h-2 w-2 rounded-sm bg-cyan-500" />Requests</span>
              <span><span className="mr-1 inline-block h-2 w-2 rounded-sm bg-rose-500" />Errors</span>
            </span>
            <span>Now</span>
          </div>
        </>
      ) : (
        <p className="text-sm text-slate-500">No request history available.</p>
      )}
    </Section>
  )
}

function EndpointDiagnostics({ endpoints = [] }) {
  const endpointPagination = useCloudPilotPagination(endpoints, 10)

  return (
    <Section title="API endpoint diagnostics" icon={Activity}>
      {endpoints.length ? (
        <>
          <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
              <tr>
                <th className="pb-3 pr-4">Method</th>
                <th className="pb-3 pr-4">Endpoint</th>
                <th className="pb-3 pr-4">Requests</th>
                <th className="pb-3 pr-4">4xx</th>
                <th className="pb-3 pr-4">5xx</th>
                <th className="pb-3 pr-4">Avg latency</th>
                <th className="pb-3">Max latency</th>
              </tr>
            </thead>
            <tbody>
              {endpointPagination.items.map((endpoint, index) => (
                <tr
                  key={`${endpoint.method}:${endpoint.path}:${index}`}
                  className="border-b border-slate-800/70 last:border-0"
                >
                  <td className="py-3 pr-4 font-mono text-cyan-300">
                    {endpoint.method}
                  </td>
                  <td className="max-w-sm break-all py-3 pr-4 text-slate-300">
                    {endpoint.path}
                  </td>
                  <td className="py-3 pr-4 text-white">{endpoint.requests}</td>
                  <td className="py-3 pr-4 text-amber-300">{endpoint.errors_4xx}</td>
                  <td className="py-3 pr-4 text-rose-300">{endpoint.errors_5xx}</td>
                  <td className="py-3 pr-4 text-slate-300">
                    {formatNumber(endpoint.average_latency_ms)} ms
                  </td>
                  <td className="py-3 text-slate-300">
                    {formatNumber(endpoint.max_latency_ms)} ms
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <CloudPilotPagination
            table={endpointPagination.table}
            totalItems={endpoints.length}
          />
        </>
      ) : (
        <p className="py-6 text-center text-sm text-slate-500">
          No endpoint request data has been recorded in the current window.
        </p>
      )}
    </Section>
  )
}

function ReadinessPanel({ readiness = {} }) {
  const components = readiness.components || {}

  return (
    <Section title="Operational readiness" icon={CheckCircle2}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-4xl font-bold text-white">
            {readiness.score ?? '—'}
            <span className="text-lg text-slate-500">/100</span>
          </p>
          <p className="mt-1 text-xs text-slate-500">Weighted operational indicator</p>
        </div>
        <StatusBadge status={readiness.status} />
      </div>
      <div className="mt-5 space-y-4">
        {Object.entries(components).map(([name, component]) => (
          <div key={name}>
            <div className="mb-1 flex justify-between text-sm">
              <span className="capitalize text-slate-300">{name} · {component.weight_percent}%</span>
              <span className="text-white">{component.score}/100</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-cyan-500"
                style={{ width: `${component.score}%` }}
              />
            </div>
          </div>
        ))}
      </div>
      <p className="mt-4 text-xs leading-relaxed text-slate-500">
        {readiness.method || 'Score based on API, backup, and container health.'}
      </p>
    </Section>
  )
}

function ContainerHistoryChart({ history }) {
  const labels = history.map((sample) => {
    const date = new Date(sample.timestamp)
    return Number.isNaN(date.getTime())
      ? sample.timestamp
      : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  })

  const data = {
    labels,
    datasets: [
      {
        label: 'CPU %',
        data: history.map((sample) => sample.cpu_percent),
        borderColor: '#22d3ee',
        backgroundColor: 'rgba(34, 211, 238, 0.08)',
        tension: 0.3,
        spanGaps: true,
      },
      {
        label: 'Memory %',
        data: history.map((sample) => sample.memory_percent),
        borderColor: '#a78bfa',
        backgroundColor: 'rgba(167, 139, 250, 0.08)',
        tension: 0.3,
        spanGaps: true,
      },
    ],
  }

  return (
    <div className="h-64">
      <Line
        data={data}
        options={{
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { labels: { color: '#cbd5e1' } },
          },
          scales: {
            x: {
              ticks: { color: '#64748b', maxTicksLimit: 8 },
              grid: { color: 'rgba(148,163,184,0.08)' },
            },
            y: {
              min: 0,
              max: 100,
              ticks: { color: '#64748b', callback: (value) => `${value}%` },
              grid: { color: 'rgba(148,163,184,0.08)' },
            },
          },
        }}
      />
    </div>
  )
}

function NetworkHistoryChart({ history }) {
  const labels = history.map((sample) => {
    const date = new Date(sample.timestamp)
    return Number.isNaN(date.getTime())
      ? sample.timestamp
      : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  })

  const data = {
    labels,
    datasets: [
      {
        label: 'RX bytes/s',
        data: history.map((sample) => sample.network_rx_bytes_per_sec),
        borderColor: '#34d399',
        tension: 0.3,
        spanGaps: true,
      },
      {
        label: 'TX bytes/s',
        data: history.map((sample) => sample.network_tx_bytes_per_sec),
        borderColor: '#fbbf24',
        tension: 0.3,
        spanGaps: true,
      },
    ],
  }

  return (
    <div className="h-56">
      <Line
        data={data}
        options={{
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: { legend: { labels: { color: '#cbd5e1' } } },
          scales: {
            x: {
              ticks: { color: '#64748b', maxTicksLimit: 8 },
              grid: { color: 'rgba(148,163,184,0.08)' },
            },
            y: {
              beginAtZero: true,
              ticks: {
                color: '#64748b',
                callback: (value) => formatBytes(value),
              },
              grid: { color: 'rgba(148,163,184,0.08)' },
            },
          },
        }}
      />
    </div>
  )
}

function ContainerCard({ container, selected, onSelect }) {
  const state = container.health === 'unhealthy'
    ? 'UNHEALTHY'
    : container.state || container.status || 'UNKNOWN'

  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-lg border p-4 text-left transition ${
        selected
          ? 'border-cyan-500/60 bg-cyan-500/5'
          : 'border-slate-800 bg-slate-900/50 hover:border-slate-600'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <Container size={17} className="shrink-0 text-cyan-400" />
          <p className="truncate font-medium text-white">
            {container.container_name || container.name || container.container_id}
          </p>
        </div>
        <StatusBadge status={state} />
      </div>
      <p className="mt-2 break-all text-xs text-slate-500">
        {container.image || container.container_id}
      </p>
      <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
        <p className="text-slate-400">
          CPU <span className="block text-base font-semibold text-white">{formatNumber(container.cpu_percent)}%</span>
        </p>
        <p className="text-slate-400">
          Memory <span className="block text-base font-semibold text-white">{formatNumber(container.memory_percent)}%</span>
        </p>
        <p className="text-slate-400">
          Restarts <span className="block text-base font-semibold text-white">{container.restart_count ?? '—'}</span>
        </p>
        <p className="text-slate-400">
          RX <span className="block font-semibold text-emerald-300">{formatRate(container.network_rx_bytes_per_sec)}</span>
        </p>
        <p className="text-slate-400">
          TX <span className="block font-semibold text-amber-300">{formatRate(container.network_tx_bytes_per_sec)}</span>
        </p>
        <p className="text-slate-400">
          PIDs <span className="block font-semibold text-white">{container.pids ?? '—'}</span>
        </p>
      </div>
      <div className="mt-3 flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-500">
        <span>Server: {container.server_id || '—'}</span>
        <span className="flex items-center gap-1 text-cyan-400">Details <ChevronRight size={14} /></span>
      </div>
    </button>
  )
}

function ForecastCard({ forecast }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium text-white">{forecast.container_name || forecast.container_id}</p>
        <StatusBadge status={forecast.forecast_status} />
      </div>
      <p className="mt-1 break-all text-xs text-slate-500">
        Current ID: {forecast.container_id} · {forecast.sample_count} samples
        · {forecast.instance_count} instance{forecast.instance_count === 1 ? '' : 's'}
      </p>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <div>
          <p className="text-xs text-slate-400">CPU to 90%</p>
          <p className="mt-1 text-lg font-semibold text-white">
            {forecast.cpu_hours_to_90 == null
              ? 'No estimate'
              : `${formatNumber(forecast.cpu_hours_to_90, 2)}h`}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-400">Memory to 90%</p>
          <p className="mt-1 text-lg font-semibold text-white">
            {forecast.memory_hours_to_90 == null
              ? 'No estimate'
              : `${formatNumber(forecast.memory_hours_to_90, 2)}h`}
          </p>
        </div>
      </div>
    </div>
  )
}

export default function Observability({ admin }) {
  const isSuperAdmin = admin?.role === 'SUPER_ADMIN'
  const [summary, setSummary] = useState(null)
  const [audit, setAudit] = useState([])
  const [auditFilters, setAuditFilters] = useState({
    event_type: '',
    outcome: '',
    severity: '',
    actor: '',
  })
  const [containers, setContainers] = useState([])
  const [containerStatus, setContainerStatus] = useState('UNKNOWN')
  const [collectedAt, setCollectedAt] = useState(null)
  const [selectedKey, setSelectedKey] = useState('')
  const [history, setHistory] = useState([])
  const [incidents, setIncidents] = useState([])
  const [forecasts, setForecasts] = useState([])
  const [correlations, setCorrelations] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [containerError, setContainerError] = useState('')
  const [historyHours, setHistoryHours] = useState('24')
  const [incidentActionId, setIncidentActionId] = useState('')
  const [incidentActionError, setIncidentActionError] = useState('')

  const containerPagination = useCloudPilotPagination(containers, 10)
  const forecastPagination = useCloudPilotPagination(forecasts, 10)
  const incidentPagination = useCloudPilotPagination(incidents, 10)
  const correlationPagination = useCloudPilotPagination(correlations, 10)
  const auditPagination = useCloudPilotPagination(audit, 10)

  const selectedContainer = useMemo(
    () => containers.find(
      (item) => `${item.server_id}:${item.container_id}` === selectedKey,
    ) || null,
    [containers, selectedKey],
  )

  const refresh = useCallback(async (initial = false) => {
    if (initial) setLoading(true)
    else setRefreshing(true)

    const results = await Promise.allSettled([
      getObservabilitySummary(),
      isSuperAdmin ? getSecurityAuditEvents(50) : Promise.resolve(null),
      getContainerSnapshots(),
      getContainerIncidents(),
      getContainerForecasts(null, 24),
      getContainerCorrelations(15),
    ])

    if (results[0].status === 'fulfilled') {
      setSummary(results[0].value)
      setError('')
    } else {
      setError(results[0].reason?.message || 'Unable to load observability summary.')
    }

    if (isSuperAdmin && results[1].status === 'fulfilled') {
      setAudit(Array.isArray(results[1].value?.events) ? results[1].value.events : [])
    } else {
      setAudit([])
    }

    if (results[2].status === 'fulfilled') {
      const payload = results[2].value || {}
      const items = Array.isArray(payload.containers) ? payload.containers : []
      setContainers(items)
      setContainerStatus(payload.status || 'UNKNOWN')
      setCollectedAt(payload.collected_at || null)
      setSelectedKey((current) => {
        if (items.some((item) => `${item.server_id}:${item.container_id}` === current)) {
          return current
        }
        return items.length
          ? `${items[0].server_id}:${items[0].container_id}`
          : ''
      })
      setContainerError('')
    } else {
      setContainerError(results[2].reason?.message || 'Unable to load container snapshots.')
    }

    if (results[3].status === 'fulfilled') {
      setIncidents(Array.isArray(results[3].value?.incidents) ? results[3].value.incidents : [])
    }

    if (results[4].status === 'fulfilled') {
      setForecasts(Array.isArray(results[4].value?.forecasts) ? results[4].value.forecasts : [])
    }

    if (results[5].status === 'fulfilled') {
      setCorrelations(Array.isArray(results[5].value?.correlations) ? results[5].value.correlations : [])
    }

    setLoading(false)
    setRefreshing(false)
  }, [isSuperAdmin])

  const handleIncidentAction = async (incident) => {
    setIncidentActionError('')
    let acknowledgedBy = ''

    if (!incident.acknowledged) {
      acknowledgedBy = window.prompt('Operator name for incident acknowledgement:')
      if (acknowledgedBy === null) return
      acknowledgedBy = acknowledgedBy.trim()
      if (!acknowledgedBy) {
        setIncidentActionError('Enter an operator name to acknowledge the incident.')
        return
      }
    }

    setIncidentActionId(incident.incident_id)
    try {
      if (incident.acknowledged) {
        await reopenContainerIncident(incident.incident_id)
      } else {
        await acknowledgeContainerIncident(incident.incident_id, acknowledgedBy)
      }
      await refresh(false)
    } catch (err) {
      setIncidentActionError(err.message || 'Unable to update the container incident.')
    } finally {
      setIncidentActionId('')
    }
  }

  useEffect(() => {
    const initialTimer = window.setTimeout(() => refresh(true), 0)
    const timer = window.setInterval(() => refresh(false), 15000)

    return () => {
      window.clearTimeout(initialTimer)
      window.clearInterval(timer)
    }
  }, [refresh])

  useEffect(() => {
    if (!selectedContainer) {
      return undefined
    }

    let cancelled = false

    getContainerHistory(
      selectedContainer.container_id,
      selectedContainer.server_id,
      Number(historyHours),
    )
      .then((result) => {
        if (!cancelled) {
          setHistory(Array.isArray(result?.metrics) ? result.metrics : [])
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setHistory([])
          setContainerError(err.message || 'Unable to load container history.')
        }
      })

    return () => {
      cancelled = true
    }
  }, [selectedContainer, historyHours])

  useEffect(() => {
    if (!isSuperAdmin) return undefined

    let cancelled = false
    const timer = window.setTimeout(async () => {
      try {
        const result = await getSecurityAuditEvents(50, auditFilters)
        if (!cancelled) {
          setAudit(Array.isArray(result?.events) ? result.events : [])
        }
      } catch {
        if (!cancelled) setAudit([])
      }
    }, 250)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [auditFilters, isSuperAdmin])

  if (loading) {
    return <CloudPilotSkeleton variant="cards" count={4} />
  }

  const api = summary?.api || {}
  const backup = summary?.backup || {}
  const readiness = summary?.readiness || {}
  const deployment = summary?.deployment || {}
  const activeIncidents = incidents.filter((incident) => incident.status === 'ACTIVE')
  const totalRx = containers.reduce(
    (sum, item) => sum + (Number(item.network_rx_bytes_per_sec) || 0),
    0,
  )
  const totalTx = containers.reduce(
    (sum, item) => sum + (Number(item.network_tx_bytes_per_sec) || 0),
    0,
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Production Observability</h1>
          <p className="mt-1 text-sm text-slate-400">
            API reliability, backups, container telemetry, forecasting and incident intelligence.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={deployment.status || 'UNKNOWN'} />
          <button
            onClick={() => refresh(false)}
            disabled={refreshing}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw size={15} className={refreshing ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <CloudPilotErrorState
          title="Observability data unavailable"
          message={error}
          onRetry={() => refresh(false)}
          retrying={refreshing}
        />
      )}

      <ReadinessPanel readiness={readiness} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Requests"
          value={formatNumber(api.requests, 0)}
          subtitle="Recorded in current window"
          icon={Activity}
        />
        <MetricCard
          title="Average latency"
          value={`${formatNumber(api.average_latency_ms)} ms`}
          subtitle={`P95: ${formatNumber(api.p95_latency_ms)} ms`}
          icon={Clock3}
        />
        <MetricCard
          title="Server error rate"
          value={`${formatNumber(api.server_error_rate_percent)}%`}
          subtitle={`${formatNumber(api.errors_5xx, 0)} server errors`}
          icon={AlertTriangle}
        />
        <MetricCard
          title="Client error rate"
          value={`${formatNumber(api.client_error_rate_percent)}%`}
          subtitle={`${formatNumber(api.errors_4xx, 0)} client errors`}
          icon={ShieldCheck}
        />
      </div>

      <RequestHistory history={api.history || []} />
      <EndpointDiagnostics endpoints={api.endpoint_breakdown || []} />

      <div className="mb-4 grid gap-3 rounded-xl border border-slate-800 bg-[#0b1424] p-4 sm:grid-cols-2 xl:grid-cols-4">
        <div>
          <p className="text-xs text-slate-500">Authentication responses</p>
          <p className="mt-1 text-lg font-semibold text-slate-200">
            {formatNumber(api.auth_errors, 0)}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Not found responses</p>
          <p className="mt-1 text-lg font-semibold text-slate-200">
            {formatNumber(api.not_found_errors, 0)}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Rate limited</p>
          <p className="mt-1 text-lg font-semibold text-slate-200">
            {formatNumber(api.rate_limited_errors, 0)}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Unexpected client errors</p>
          <p className="mt-1 text-lg font-semibold text-amber-300">
            {formatNumber(api.unexpected_client_errors, 0)}
            <span className="ml-2 text-xs text-slate-500">
              ({formatNumber(api.unexpected_client_error_rate_percent)}%)
            </span>
          </p>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Section title="Backup health" icon={Database}>
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-slate-400">Backup status</span>
            <StatusBadge status={backup.status} />
          </div>
          <div className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between gap-3">
              <span className="text-slate-400">Available backups</span>
              <span className="text-white">{backup.backup_count ?? '—'}</span>
            </div>
            <div className="flex justify-between gap-3">
              <span className="text-slate-400">Retention target</span>
              <span className="text-white">{backup.retention_target ?? '—'}</span>
            </div>
            <div className="flex justify-between gap-3">
              <span className="text-slate-400">Next backup</span>
              <span className="text-white">
                {backup.backup_due ? 'Due now' : formatDuration(backup.seconds_until_next_backup)}
              </span>
            </div>
            <div>
              <p className="text-slate-400">Latest backup</p>
              <p className="mt-1 break-all text-white">{backup.latest_backup || 'Not available'}</p>
            </div>
            <div>
              <p className="text-slate-400">Created</p>
              <p className="mt-1 text-white">{formatDate(backup.latest_backup_at)}</p>
            </div>
            <div>
              <p className="text-slate-400">Last attempt</p>
              <p className="mt-1 text-white">{formatDate(backup.last_attempt_at)}</p>
            </div>
            {backup.last_error && (
              <p className="break-words text-amber-400">Last error: {backup.last_error}</p>
            )}
          </div>
        </Section>

        <Section title="Container fleet network" icon={Network}>
          <div className="grid grid-cols-2 gap-4">
            <div className="rounded-lg bg-slate-900/70 p-4">
              <p className="text-xs text-slate-400">Aggregate RX</p>
              <p className="mt-2 text-xl font-bold text-emerald-300">{formatRate(totalRx)}</p>
            </div>
            <div className="rounded-lg bg-slate-900/70 p-4">
              <p className="text-xs text-slate-400">Aggregate TX</p>
              <p className="mt-2 text-xl font-bold text-amber-300">{formatRate(totalTx)}</p>
            </div>
          </div>
          <div className="mt-4 flex items-center justify-between text-sm">
            <span className="text-slate-400">Detected containers</span>
            <span className="font-semibold text-white">{containers.length}</span>
          </div>
          <div className="mt-2 flex items-center justify-between text-sm">
            <span className="text-slate-400">Active container incidents</span>
            <span className="font-semibold text-white">{activeIncidents.length}</span>
          </div>
          <div className="mt-3 flex items-center justify-between">
            <span className="text-xs text-slate-500">Collector status</span>
            <StatusBadge status={containerStatus} />
          </div>
          {collectedAt && (
            <p className="mt-3 text-xs text-slate-500">
              Last persisted sample: {formatDate(collectedAt)}
            </p>
          )}
        </Section>
      </div>

      <Section
        title="Docker container monitoring"
        icon={Server}
        action={<span className="text-xs text-slate-500">Auto-refresh · 15 seconds</span>}
      >
        {containerError && (
          <p role="alert" className="mb-3 text-sm text-amber-300">{containerError}</p>
        )}
        {containers.length ? (
          <>
            <div className="grid gap-3 xl:grid-cols-2">
            {containerPagination.items.map((container) => {
              const key = `${container.server_id}:${container.container_id}`
              return (
                <ContainerCard
                  key={key}
                  container={container}
                  selected={selectedKey === key}
                  onSelect={() => setSelectedKey(key)}
                />
              )
            })}
            </div>
            <CloudPilotPagination
              table={containerPagination.table}
              totalItems={containers.length}
            />
          </>
        ) : (
          <CloudPilotEmptyState
            variant="first-run"
            title="No container telemetry yet"
            description="No persisted container telemetry was found. Check that the host collector is running and the server agent is online."
            compact
            onAction={() => refresh(false)}
            actionLabel="Refresh telemetry"
          />
        )}
      </Section>

      {selectedContainer && (
        <>
          <Section
            title={`Container diagnostics · ${selectedContainer.container_name || selectedContainer.container_id}`}
            icon={Container}
            action={(
              <select
                value={historyHours}
                onChange={(event) => setHistoryHours(event.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200"
                aria-label="History time range"
              >
                <option value="1">Last hour</option>
                <option value="6">Last 6 hours</option>
                <option value="24">Last 24 hours</option>
                <option value="72">Last 3 days</option>
                <option value="168">Last 7 days</option>
              </select>
            )}
          >
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                title="CPU utilization"
                value={`${formatNumber(selectedContainer.cpu_percent)}%`}
                subtitle="Latest persisted sample"
                icon={Cpu}
              />
              <MetricCard
                title="Memory utilization"
                value={`${formatNumber(selectedContainer.memory_percent)}%`}
                subtitle={`${formatBytes(selectedContainer.memory_usage_bytes)} used`}
                icon={HardDrive}
              />
              <MetricCard
                title="Network RX"
                value={formatRate(selectedContainer.network_rx_bytes_per_sec)}
                subtitle="Inbound throughput"
                icon={Network}
              />
              <MetricCard
                title="Network TX"
                value={formatRate(selectedContainer.network_tx_bytes_per_sec)}
                subtitle="Outbound throughput"
                icon={Activity}
              />
            </div>
            <div className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
              <div className="rounded-lg bg-slate-900/60 p-3">
                <p className="text-xs text-slate-500">Container ID</p>
                <p className="mt-1 break-all text-slate-200">{selectedContainer.container_id}</p>
              </div>
              <div className="rounded-lg bg-slate-900/60 p-3">
                <p className="text-xs text-slate-500">Server ID</p>
                <p className="mt-1 break-all text-slate-200">{selectedContainer.server_id}</p>
              </div>
              <div className="rounded-lg bg-slate-900/60 p-3">
                <p className="text-xs text-slate-500">Image</p>
                <p className="mt-1 break-all text-slate-200">{selectedContainer.image || '—'}</p>
              </div>
              <div className="rounded-lg bg-slate-900/60 p-3">
                <p className="text-xs text-slate-500">Restarts / PIDs</p>
                <p className="mt-1 text-slate-200">
                  {selectedContainer.restart_count ?? '—'} / {selectedContainer.pids ?? '—'}
                </p>
              </div>
            </div>
          </Section>

          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="CPU and memory history" icon={Activity}>
              {history.length ? (
                <ContainerHistoryChart history={history} />
              ) : (
                <p className="py-8 text-center text-sm text-slate-500">
                  No historical samples in this time range yet.
                </p>
              )}
            </Section>
            <Section title="Container network throughput history" icon={Network}>
              {history.length ? (
                <NetworkHistoryChart history={history} />
              ) : (
                <p className="py-8 text-center text-sm text-slate-500">
                  Network history will appear as new samples are collected.
                </p>
              )}
            </Section>
          </div>
          <p className="text-xs text-slate-500">
            History samples: {history.length}. Network rates are calculated from changes in cumulative Docker RX/TX counters.
          </p>
        </>
      )}

      <Section title="Container resource forecasting" icon={TrendingUp}>
        <p className="mb-4 text-xs text-slate-500">
          Linear trend estimates based on persisted samples. Estimates are directional, not guarantees.
        </p>
        {forecasts.length ? (
          <>
            <div className="grid gap-3 xl:grid-cols-2">
            {forecastPagination.items.map((forecast) => (
              <ForecastCard
                key={`${forecast.server_id}:${forecast.container_name}`}
                forecast={forecast}
              />
            ))}
            </div>
            <CloudPilotPagination
              table={forecastPagination.table}
              totalItems={forecasts.length}
            />
          </>
        ) : (
          <p className="py-5 text-center text-sm text-slate-500">
            Forecasts will appear when container history is available.
          </p>
        )}
      </Section>

      <Section title="Container incidents" icon={AlertTriangle}>
        {incidentActionError && (
          <p role="alert" className="mb-3 text-sm text-rose-300">
            {incidentActionError}
          </p>
        )}
        {incidents.length ? (
          <>
            <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
                <tr>
                  <th className="pb-3 pr-4">Container / component</th>
                  <th className="pb-3 pr-4">Severity</th>
                  <th className="pb-3 pr-4">Status</th>
                  <th className="pb-3 pr-4">Events</th>
                  <th className="pb-3 pr-4">Last observed</th>
                  <th className="pb-3 pr-4">Message</th>
                  <th className="pb-3">Action</th>
                </tr>
              </thead>
              <tbody>
                {incidentPagination.items.map((incident) => (
                  <tr key={incident.incident_id} className="border-b border-slate-800/70 last:border-0">
                    <td className="py-3 pr-4">
                      <p className="font-medium text-white">{incident.container_name}</p>
                      <p className="text-xs text-slate-500">{incident.component}</p>
                    </td>
                    <td className="py-3 pr-4"><StatusBadge status={incident.severity} /></td>
                    <td className="py-3 pr-4"><StatusBadge status={incident.status} /></td>
                    <td className="py-3 pr-4 text-slate-300">{incident.event_count}</td>
                    <td className="py-3 pr-4 text-slate-400">{formatDate(incident.last_observed)}</td>
                    <td className="max-w-sm py-3 pr-4 text-slate-300">
                      {incident.message}
                      {incident.acknowledged && (
                        <p className="mt-1 text-xs text-emerald-400">
                          Acknowledged by {incident.acknowledged_by || 'operator'}
                        </p>
                      )}
                    </td>
                    <td className="py-3">
                      {incident.status === 'ACTIVE' ? (
                        <button
                          type="button"
                          onClick={() => handleIncidentAction(incident)}
                          disabled={incidentActionId === incident.incident_id}
                          className="rounded-md border border-cyan-500/30 px-3 py-1.5 text-xs font-medium text-cyan-300 hover:bg-cyan-500/10 disabled:cursor-wait disabled:opacity-50"
                        >
                          {incidentActionId === incident.incident_id
                            ? 'Working…'
                            : incident.acknowledged ? 'Reopen' : 'Acknowledge'}
                        </button>
                      ) : (
                        <span className="text-xs text-slate-500">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
            <CloudPilotPagination
              table={incidentPagination.table}
              totalItems={incidents.length}
            />
          </>
        ) : (
          <div className="py-6 text-center text-sm text-slate-500">
            <CheckCircle2 className="mx-auto mb-2" size={22} />
            No container incidents recorded.
          </div>
        )}
      </Section>

      <Section title="Container and server incident correlations" icon={Link2}>
        <p className="mb-4 text-xs text-slate-500">
          Incidents on the same server within a 15-minute window. Temporal correlation does not prove causation.
        </p>
        {correlations.length ? (
          <>
            <div className="space-y-3">
            {correlationPagination.items.map((correlation) => (
              <div
                key={`${correlation.container_incident_id}:${correlation.server_incident_id}`}
                className="rounded-lg border border-slate-800 bg-slate-900/50 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-white">
                    {correlation.container_name} ↔ {correlation.server_component}
                  </p>
                  <StatusBadge status={correlation.relationship} />
                </div>
                <div className="mt-3 grid gap-3 text-sm md:grid-cols-2">
                  <div>
                    <p className="text-xs text-slate-500">Container incident</p>
                    <p className="mt-1 text-slate-300">{correlation.container_message}</p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Server incident</p>
                    <p className="mt-1 text-slate-300">{correlation.server_message}</p>
                  </div>
                </div>
                <p className="mt-3 text-xs text-slate-500">
                  Time difference: {correlation.time_difference_minutes} minutes · Server: {correlation.server_id}
                </p>
                <p className="mt-2 text-xs text-amber-300">{correlation.explanation}</p>
              </div>
            ))}
            </div>
            <CloudPilotPagination
              table={correlationPagination.table}
              totalItems={correlations.length}
            />
          </>
        ) : (
          <p className="py-6 text-center text-sm text-slate-500">
            No active container/server incident correlations in the selected window.
          </p>
        )}
      </Section>

      {isSuperAdmin && (
      <Section title="Security audit events" icon={ShieldCheck}>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <select
            aria-label="Filter audit event type"
            value={auditFilters.event_type}
            onChange={(event) => setAuditFilters((current) => ({
              ...current, event_type: event.target.value,
            }))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-300"
          >
            <option value="">All event types</option>
            <option value="LOGIN_SUCCEEDED">LOGIN_SUCCEEDED</option>
            <option value="LOGIN_FAILED">LOGIN_FAILED</option>
            <option value="LOGIN_RATE_LIMITED">LOGIN_RATE_LIMITED</option>
            <option value="LOGOUT">LOGOUT</option>
          </select>
          <select
            aria-label="Filter audit outcome"
            value={auditFilters.outcome}
            onChange={(event) => setAuditFilters((current) => ({
              ...current, outcome: event.target.value,
            }))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-300"
          >
            <option value="">All outcomes</option>
            <option value="SUCCESS">SUCCESS</option>
            <option value="FAILED">FAILED</option>
            <option value="BLOCKED">BLOCKED</option>
          </select>
          <select
            aria-label="Filter audit severity"
            value={auditFilters.severity}
            onChange={(event) => setAuditFilters((current) => ({
              ...current, severity: event.target.value,
            }))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-300"
          >
            <option value="">All severities</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="HIGH">HIGH</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
          <input
            type="search"
            aria-label="Filter audit actor"
            placeholder="Filter by actor..."
            value={auditFilters.actor}
            onChange={(event) => setAuditFilters((current) => ({
              ...current, actor: event.target.value,
            }))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-300 placeholder:text-slate-500"
          />
        </div>
        {audit.length ? (
          <>
            <div className="overflow-x-auto">
            <table className="w-full min-w-[650px] text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
                <tr>
                  <th className="pb-3 pr-4">Time</th>
                  <th className="pb-3 pr-4">Event</th>
                  <th className="pb-3 pr-4">Outcome</th>
                  <th className="pb-3 pr-4">Severity</th>
                  <th className="pb-3">Actor</th>
                </tr>
              </thead>
              <tbody>
                {auditPagination.items.map((event, index) => (
                  <tr key={event.event_id || `${event.created_at}-${index}`} className="border-b border-slate-800/70 last:border-0">
                    <td className="py-3 pr-4 text-slate-400">{formatDate(event.created_at)}</td>
                    <td className="py-3 pr-4 text-white">{event.event_type || '—'}</td>
                    <td className="py-3 pr-4"><StatusBadge status={event.outcome} /></td>
                    <td className="py-3 pr-4"><StatusBadge status={event.severity} /></td>
                    <td className="py-3 text-slate-400">{event.actor || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
            <CloudPilotPagination
              table={auditPagination.table}
              totalItems={audit.length}
            />
          </>
        ) : (
          <div className="py-6 text-center text-sm text-slate-500">
            <CheckCircle2 className="mx-auto mb-2" size={22} />
            No audit events available.
          </div>
        )}
      </Section>
      )}
    </div>
  )
}
