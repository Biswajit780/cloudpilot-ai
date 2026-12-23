import CloudPilotErrorState from '../components/CloudPilotErrorState'
import { useCallback, useEffect, useMemo, useState } from 'react'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import {
  Activity,
  AlertTriangle,
  Cpu,
  HardDrive,
  MemoryStick,
  RefreshCw,
  Server,
  Gauge,
} from 'lucide-react'
import { getFleetCapacityIntelligence } from '../services/api'

const RESOURCE_META = {
  cpu: { label: 'CPU', icon: Cpu },
  memory: { label: 'Memory', icon: MemoryStick },
  disk: { label: 'Disk', icon: HardDrive },
}

function percent(value) {
  return value === null || value === undefined ? '—' : `${Number(value).toFixed(1)}%`
}

function MetricBar({ label, value }) {
  const known = value !== null && value !== undefined
  const amount = known ? Math.max(0, Math.min(100, Number(value))) : 0
  const color = amount >= 90 ? 'bg-red-500' : amount >= 80 ? 'bg-amber-400' : 'bg-cyan-500'

  return (
    <div>
      <div className="mb-1 flex justify-between text-xs">
        <span className="text-slate-400">{label}</span>
        <span className="font-semibold text-white">{percent(value)}</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-800">
        {known && <div className={`h-full rounded-full ${color}`} style={{ width: `${amount}%` }} />}
      </div>
    </div>
  )
}

function StatusBadge({ status }) {
  const styles = {
    HEALTHY: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    DEGRADED: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    PARTIAL: 'border-amber-500/20 bg-amber-500/10 text-amber-300',
    CRITICAL: 'border-red-500/20 bg-red-500/10 text-red-400',
    UNKNOWN: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
    WARNING: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    ONLINE: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    OFFLINE: 'border-red-500/20 bg-red-500/10 text-red-400',
    STALE: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    FRESH: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    NO_METRICS: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
    UNRELIABLE_TREND: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    HIGH: 'border-red-500/20 bg-red-500/10 text-red-400',
    FORECAST: 'border-cyan-500/20 bg-cyan-500/10 text-cyan-300',
    MEDIUM: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
    LOW: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
  }
  return (
    <span className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${styles[status] || styles.UNKNOWN}`}>
      {status || 'UNKNOWN'}
    </span>
  )
}

function ForecastLabel({ forecast }) {
  if (!forecast || forecast.status === 'INSUFFICIENT_DATA') {
    return (
      <div>
        <span className="text-xs text-slate-500">Insufficient data</span>
        {forecast?.trend_direction && (
          <span className="mt-1 block text-xs text-slate-500">
            Trend: {forecast.trend_direction}
          </span>
        )}
      </div>
    )
  }

  const quality = (
    <span className="mt-1 block text-xs text-slate-500">
      Trend quality: {forecast.confidence || 'UNKNOWN'}
      {forecast.r_squared !== undefined && forecast.r_squared !== null
        ? ` · R² ${Number(forecast.r_squared).toFixed(2)}`
        : ''}
      {forecast.trend_direction ? ` · ${forecast.trend_direction}` : ''}
    </span>
  )

  let label

  if (forecast.status === 'AT_OR_ABOVE_CRITICAL') {
    label = <span className="text-xs font-semibold text-red-400">At critical threshold</span>
  } else if (forecast.status === 'NO_UPWARD_TREND') {
    label = <span className="text-xs text-emerald-400">No upward trend detected</span>
  } else if (forecast.status === 'UNRELIABLE_TREND') {
    label = <span className="text-xs text-amber-300">Trend fit too weak — ETA suppressed</span>
  } else if (forecast.hours_to_critical !== null && forecast.hours_to_critical !== undefined) {
    label = (
      <span className="text-xs text-amber-300">
        Estimated critical threshold in {forecast.hours_to_critical.toFixed(1)} hours
      </span>
    )
  } else {
    label = <span className="text-xs text-slate-500">{forecast.status}</span>
  }

  return <div>{label}{quality}</div>
}


function ResourceHistoryChart({ history }) {
  const width = 900
  const height = 280
  const padding = { top: 18, right: 24, bottom: 38, left: 42 }
  const plotWidth = width - padding.left - padding.right
  const plotHeight = height - padding.top - padding.bottom

  const series = [
    { key: 'cpu', label: 'CPU', color: '#38bdf8' },
    { key: 'memory', label: 'Memory', color: '#a78bfa' },
    { key: 'disk', label: 'Disk', color: '#34d399' },
  ]

  const x = index => padding.left + (
    history.length <= 1 ? plotWidth / 2 : index / (history.length - 1) * plotWidth
  )
  const y = value => padding.top + plotHeight - (
    Math.max(0, Math.min(100, Number(value))) / 100 * plotHeight
  )

  return (
    <div className="w-full overflow-hidden">
      <div className="mb-3 flex flex-wrap gap-4">
        {series.map(item => (
          <span key={item.key} className="flex items-center gap-2 text-xs text-slate-300">
            <span className="h-1 w-5 rounded" style={{ background: item.color }} />
            {item.label}
          </span>
        ))}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="CPU, memory and disk resource history"
        className="w-full"
      >
        {[0, 20, 40, 60, 80, 100].map(value => (
          <g key={value}>
            <line
              x1={padding.left}
              x2={width - padding.right}
              y1={y(value)}
              y2={y(value)}
              stroke="rgba(148,163,184,0.18)"
              strokeDasharray="4 4"
            />
            <text x={padding.left - 9} y={y(value) + 4} textAnchor="end"
              fill="#94a3b8" fontSize="11">{value}</text>
          </g>
        ))}

        {series.map(item => {
          const points = history
            .map((row, index) => ({
              index,
              value: row[item.key],
            }))
            .filter(point =>
              point.value !== null &&
              point.value !== undefined &&
              Number.isFinite(Number(point.value))
            )

          if (!points.length) return null

          const coordinates = points
            .map(point => `${x(point.index)},${y(point.value)}`)
            .join(' ')

          return (
            <g key={item.key}>
              <polyline
                points={coordinates}
                fill="none"
                stroke={item.color}
                strokeWidth="2.5"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
              {points.map(point => (
                <circle
                  key={`${item.key}-${point.index}`}
                  cx={x(point.index)}
                  cy={y(point.value)}
                  r="3.5"
                  fill={item.color}
                >
                  <title>
                    {item.label}: {Number(point.value).toFixed(1)}%
                    {' · '}
                    {new Date(history[point.index].timestamp).toLocaleString()}
                  </title>
                </circle>
              ))}
            </g>
          )
        })}

        {[0, Math.floor((history.length - 1) / 2), history.length - 1]
          .filter((value, index, array) => array.indexOf(value) === index)
          .map(index => (
            <text
              key={index}
              x={x(index)}
              y={height - 10}
              textAnchor="middle"
              fill="#94a3b8"
              fontSize="11"
            >
              {new Date(history[index].timestamp).toLocaleTimeString()}
            </text>
          ))}
      </svg>
    </div>
  )
}

function ServerCapacityCard({ server }) {
  return (
    <article className="cp-card space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-semibold text-white">{server.hostname}</h3>
          <p className="mt-1 text-xs text-slate-500">
            {server.server_id} · {server.sample_count} historical samples
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge status={server.current_health || 'UNKNOWN'} />
          <StatusBadge status={server.agent_health || 'UNKNOWN'} />
          <StatusBadge status={server.metric_freshness || 'NO_METRICS'} />
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Historical resource health: {server.historical_resource_health || server.health || 'UNKNOWN'}
          {' · '}Investigation priority: {server.investigation_priority || 'LOW'}
          {' '}({server.investigation_priority_score ?? 0}/100)
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        {Object.entries(RESOURCE_META).map(([key, meta]) => {
          const Icon = meta.icon
          const resource = server.resources[key]
          return (
            <div key={key} className="rounded-lg border border-slate-800 bg-slate-900/40 p-3">
              <div className="mb-3 flex items-center gap-2 text-sm text-slate-300">
                <Icon size={16} />
                {meta.label}
              </div>
              <MetricBar label="Latest usage" value={resource.current} />
              <div className="mt-3 flex justify-between text-xs text-slate-500">
                <span>Average {percent(resource.average)}</span>
                <span>Peak {percent(resource.maximum)}</span>
              </div>
              <div className="mt-3 border-t border-slate-800 pt-3">
                <ForecastLabel forecast={resource.forecast} />
              </div>
            </div>
          )
        })}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 text-xs text-slate-500">
        <span>
          Metric age: {server.metric_age_seconds === null || server.metric_age_seconds === undefined
            ? 'Unavailable'
            : `${Math.round(server.metric_age_seconds / 60)} min`}
        </span>
        <span>
          Historical warnings: {server.historical_warning_samples ?? 0}
          {' · '}
          Critical: {server.historical_critical_samples ?? 0}
        </span>
        <span>History span: {(server.history_span_seconds / 3600).toFixed(1)} hours</span>
        {server.underutilization_candidate && (
          <span className="text-cyan-300">Underutilization review candidate</span>
        )}
      </div>
    </article>
  )
}

export default function FleetCapacity() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [selectedServer, setSelectedServer] = useState('')

  const load = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)
    try {
      const result = await getFleetCapacityIntelligence()
      setData(result)
      setError('')
      setSelectedServer(current =>
        current || result.servers?.[0]?.server_id || '',
      )
    } catch (err) {
      setError(err.message || 'Unable to load fleet capacity intelligence.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    const initial = setTimeout(() => load(), 0)
    const interval = setInterval(() => load(), 30000)
    return () => {
      clearTimeout(initial)
      clearInterval(interval)
    }
  }, [load])

  const selected = useMemo(
    () => data?.servers?.find(item => item.server_id === selectedServer),
    [data, selectedServer],
  )


  if (loading) {
    return <CloudPilotSkeleton variant="cards" count={4} />
  }

  if (error && !data) {
    return (
      <div className="space-y-4">
        <CloudPilotErrorState
          title="Fleet capacity data unavailable"
          message={error}
          onRetry={() => load(true)}
          retrying={refreshing}
        />
      </div>
    )
  }

  const summary = data?.summary || {}
  const averages = summary.current_resource_averages || {}
  const historicalAverages = summary.resource_averages || {}

  const cards = [
    { label: 'Registered servers', value: summary.server_count ?? 0, icon: Server },
    { label: 'Online agents', value: summary.online_agents ?? 0, icon: Activity },
    { label: 'Offline / Stale agents', value: (summary.offline_agents || 0) + (summary.stale_agents || 0), icon: AlertTriangle },
    { label: 'Investigation queue', value: summary.servers_requiring_investigation ?? 0, icon: AlertTriangle },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Server Fleet Health & Capacity</h1>
          <p className="mt-1 text-sm text-slate-400">
            Resource utilization, capacity pressure and evidence-based forecasts.
          </p>
        </div>
        <button
          onClick={() => load(true)}
          disabled={refreshing}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
        >
          <RefreshCw size={15} className={refreshing ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <CloudPilotErrorState
          title="Fleet capacity refresh failed"
          message={error}
          onRetry={() => load(true)}
          retrying={refreshing}
          compact
        />
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(card => {
          const Icon = card.icon
          return (
            <div key={card.label} className="cp-card p-5">
              <div className="flex items-center justify-between">
                <span className="text-sm text-slate-400">{card.label}</span>
                <Icon size={19} className="text-cyan-400" />
              </div>
              <p className="mt-3 text-3xl font-bold text-white">{card.value}</p>
            </div>
          )
        })}
      </div>

      <section className="cp-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-white">Fleet resource overview</h2>
            <p className="mt-1 text-xs text-slate-500">
              Current averages use fresh metrics only. Historical averages may include stale samples.
            </p>
          </div>
          <div className="flex items-center gap-2 text-sm text-slate-300">
            <Gauge size={17} className="text-cyan-400" />
            Current resource score: {summary.current_resource_health_score ?? '—'}/100{' · '}Combined: {summary.combined_fleet_health_score ?? '—'}/100
            <span className="ml-2">
              <StatusBadge status={summary.fleet_status || 'UNKNOWN'} />
            </span>
          </div>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {Object.entries(RESOURCE_META).map(([key, meta]) => {
            const Icon = meta.icon
            return (
              <div key={key} className="rounded-lg border border-slate-800 p-4">
                <div className="mb-3 flex items-center gap-2 text-sm text-slate-300">
                  <Icon size={16} /> Fleet average {meta.label}
                </div>
                <p className="text-2xl font-bold text-white">{percent(averages[key])}</p>
                <MetricBar label="Fresh sample average" value={averages[key]} />
                <p className="mt-2 text-xs text-slate-500">
                  Historical average: {percent(historicalAverages[key])}
                </p>
              </div>
            )
          })}
        </div>
        <div className="flex flex-wrap gap-3 text-xs text-slate-400">
          <span>Fresh metrics: {summary.fresh_metrics ?? 0}</span>
          <span>Stale metrics: {summary.stale_metrics ?? 0}</span>
          <span>Without metrics: {summary.servers_without_metrics ?? 0}</span>
          <span>Availability score: {summary.availability_score ?? '—'}/100</span>
        </div>
        <p className="text-xs text-slate-500">
          Combined health weights resource utilization at 70% and known agent availability at 30%.
          Unknown agent states are excluded. This is not an SLA score.
        </p>
      </section>

      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-white">Server capacity status</h2>
          <p className="text-sm text-slate-400">Warning threshold: 80% · Critical threshold: 90%</p>
        </div>
        {data?.servers?.length ? (
          data.servers.map(server => <ServerCapacityCard key={server.server_id} server={server} />)
        ) : (
          <div className="cp-card p-6 text-sm text-slate-400">No registered servers found.</div>
        )}
      </section>

      <section className="cp-card space-y-4 p-5">
        <div>
          <h2 className="font-semibold text-white">Resource history & trend</h2>
          <p className="mt-1 text-xs text-slate-500">Recorded metric samples for an individual server.</p>
        </div>
        <select
          value={selectedServer}
          onChange={event => setSelectedServer(event.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        >
          {(data?.servers || []).map(server => (
            <option key={server.server_id} value={server.server_id}>{server.hostname}</option>
          ))}
        </select>
        {selected?.history?.length > 1 ? (
          <ResourceHistoryChart history={selected.history} />
        ) : (
          <p className="rounded-lg border border-slate-800 p-5 text-sm text-slate-500">
            Not enough historical samples to display a trend chart.
          </p>
        )}
      </section>

      <section className="cp-card space-y-4 p-5">
        <div>
          <h2 className="font-semibold text-white">Server investigation priority</h2>
          <p className="mt-1 text-xs text-slate-500">
            Prioritized using agent availability, metric freshness and recorded resource pressure.
            Stale historical measurements are not treated as current health.
          </p>
        </div>
        {data?.investigation_queue?.length ? (
          data.investigation_queue.map(item => (
            <div key={item.server_id} className="rounded-lg border border-slate-800 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium text-white">{item.hostname}</p>
                <div className="flex flex-wrap gap-2">
                  <StatusBadge status={item.priority} />
                  <StatusBadge status={item.agent_health} />
                  <StatusBadge status={item.metric_freshness} />
                </div>
              </div>
              <p className="mt-2 text-xs text-slate-400">
                Priority {item.priority_score}/100 · Current health: {item.current_health}
                {' · '}Metric age: {item.metric_age_seconds == null
                  ? 'Unavailable'
                  : `${Math.round(item.metric_age_seconds / 60)} min`}
              </p>
              {item.reasons?.length > 0 && (
                <ul className="mt-2 list-inside list-disc text-xs text-slate-400">
                  {item.reasons.map(reason => <li key={reason}>{reason}</li>)}
                </ul>
              )}
            </div>
          ))
        ) : (
          <p className="text-sm text-slate-500">No servers currently require investigation.</p>
        )}
      </section>

      <section className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="cp-card space-y-3 p-5">
          <h2 className="font-semibold text-white">Current capacity risk investigation</h2>
          {data?.capacity_risks?.length ? data.capacity_risks.map(item => (
            <div key={item.server_id} className="rounded-lg border border-slate-800 p-3">
              <p className="font-medium text-white">{item.hostname}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {item.pressure.map(risk => (
                  <span key={risk.resource} className="text-xs text-amber-300">
                    {risk.resource}: {risk.value}% · {risk.severity}
                  </span>
                ))}
              </div>
            </div>
          )) : <p className="text-sm text-slate-500">No current resource threshold breaches detected.</p>}
        </div>

        <div className="cp-card space-y-3 p-5">
          <h2 className="font-semibold text-white">Underutilization review candidates</h2>
          {data?.underutilization_candidates?.length ? data.underutilization_candidates.map(item => (
            <div key={item.server_id} className="rounded-lg border border-slate-800 p-3">
              <p className="font-medium text-white">{item.hostname}</p>
              <p className="mt-1 text-xs text-slate-400">
                Average CPU {item.average_cpu}% · Memory {item.average_memory}% · Disk {item.average_disk}%
              </p>
              <p className="mt-2 text-xs text-cyan-300">{item.recommendation}</p>
            </div>
          )) : <p className="text-sm text-slate-500">No sustained underutilization candidates with sufficient history.</p>}
        </div>
      </section>


      <section className="cp-card space-y-4 p-5">
        <div>
          <h2 className="text-lg font-semibold text-white">Fleet demand forecast · v4</h2>
          <p className="mt-1 text-xs text-slate-500">
            Directional 24-hour and 7-day estimates using fresh metrics and reliable upward trends only.
          </p>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          {Object.entries(RESOURCE_META).map(([key, meta]) => {
            const demand = data?.capacity_v4?.fleet_demand?.[key] || {}
            const Icon = meta.icon
            return (
              <div key={key} className="rounded-lg border border-slate-800 p-4">
                <div className="flex items-center gap-2 text-sm text-slate-300">
                  <Icon size={16} /> {meta.label} demand
                </div>
                <p className="mt-3 text-xl font-bold text-white">
                  {percent(demand.current_average)}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Current fresh average
                </p>
                <div className="mt-3 space-y-2 text-sm">
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-400">24-hour estimate</span>
                    <span className="text-white">{percent(demand.projected_average_24h)}</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-400">7-day estimate</span>
                    <span className="text-white">{percent(demand.projected_average_7d)}</span>
                  </div>
                </div>
                <p className="mt-3 text-xs text-slate-500">
                  {demand.contributing_servers || 0} contributing servers · {demand.trend_quality || 'INSUFFICIENT DATA'}
                </p>
              </div>
            )
          })}
        </div>
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <div className="cp-card space-y-3 p-5">
          <div>
            <h2 className="font-semibold text-white">Capacity exhaustion warnings</h2>
            <p className="mt-1 text-xs text-slate-500">
              Current pressure is separated from forecast-derived warnings.
            </p>
          </div>
          {(data?.capacity_v4?.exhaustion_warnings || []).length ? (
            data.capacity_v4.exhaustion_warnings.map((item, index) => (
              <div key={`${item.server_id}-${item.resource}-${index}`} className="rounded-lg border border-slate-800 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-white">{item.hostname} · {item.resource}</p>
                  <StatusBadge status={item.severity} />
                </div>
                <p className="mt-2 text-sm text-slate-300">{item.reason}</p>
                <p className="mt-2 text-xs text-slate-500">
                  Current {percent(item.current)} · {item.evidence}
                  {item.hours_to_critical != null
                    ? ` · Estimated critical threshold in ${item.hours_to_critical.toFixed(1)} hours`
                    : ''}
                </p>
                {item.r_squared != null && (
                  <p className="mt-1 text-xs text-slate-500">
                    Trend fit R² {Number(item.r_squared).toFixed(2)} · {item.confidence} confidence
                  </p>
                )}
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">No current or reliable near-term exhaustion warnings.</p>
          )}
        </div>

        <div className="cp-card space-y-3 p-5">
          <div>
            <h2 className="font-semibold text-white">Fleet capacity risk ranking</h2>
            <p className="mt-1 text-xs text-slate-500">
              Combines current resource pressure, reliable forecasts and telemetry freshness.
            </p>
          </div>
          {(data?.capacity_v4?.prioritized_risks || []).length ? (
            data.capacity_v4.prioritized_risks.map(item => (
              <div key={item.server_id} className="rounded-lg border border-slate-800 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-white">{item.hostname}</p>
                  <StatusBadge status={item.risk_level} />
                </div>
                <p className="mt-2 text-xs text-slate-400">
                  Risk score {item.risk_score}/100 · {item.current_health} · {item.metric_freshness}
                </p>
                {item.reasons.map((reason, index) => (
                  <p key={index} className="mt-1 text-xs text-slate-500">{reason}</p>
                ))}
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">No fleet capacity risks currently require prioritization.</p>
          )}
        </div>
      </section>

      <section className="cp-card space-y-3 p-5">
        <div>
          <h2 className="font-semibold text-white">Current capacity growth intelligence</h2>
          <p className="mt-1 text-xs text-slate-500">
            Fresh measurements only. Projections require a rising trend with R² of at least 0.50.
          </p>
        </div>
        {(data?.capacity_v4?.growth_trends || []).length ? (
          data.capacity_v4.growth_trends.map(item => {
            const reliable = item.trend_direction === 'RISING'
              && item.r_squared != null
              && item.r_squared >= 0.50
              && item.trend_per_hour != null
              && item.trend_per_hour > 0

            const explanation = reliable
              ? 'Reliable upward trend — projection available'
              : item.trend_direction === 'RISING'
                ? 'Rising trend detected, but regression confidence is too low'
                : item.trend_direction === 'FALLING'
                  ? 'Resource usage is falling — no upward projection'
                  : item.trend_direction === 'STABLE'
                    ? 'Resource usage is stable — no upward projection'
                    : 'Insufficient history for a reliable trend'

            return (
              <div key={`${item.server_id}-${item.resource}`} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 p-3">
                <div>
                  <p className="font-medium text-white">{item.hostname} · {item.resource}</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Current {percent(item.current)}
                    {item.trend_per_hour != null
                      ? ` · Trend ${item.trend_per_hour}% per hour`
                      : ''}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">{explanation}</p>
                </div>
                <div className="text-right text-xs text-slate-400">
                  <p>24h: {reliable ? percent(item.projected_24h) : 'Unavailable'}</p>
                  <p>7d: {reliable ? percent(item.projected_7d) : 'Unavailable'}</p>
                  <p>R² {item.r_squared ?? '—'} · {item.confidence}</p>
                </div>
              </div>
            )
          })
        ) : (
          <p className="text-sm text-slate-500">
            No fresh resource measurements are currently available for growth analysis.
          </p>
        )}
      </section>

      {(data?.capacity_v4?.historical_growth_trends || []).length > 0 && (
        <section className="cp-card space-y-3 p-5">
          <div>
            <h2 className="font-semibold text-white">Historical growth evidence</h2>
            <p className="mt-1 text-xs text-slate-500">
              These trends come from stale server measurements. They are retained for investigation only and do not contribute to current forecasts or capacity risk.
            </p>
          </div>
          {data.capacity_v4.historical_growth_trends.map(item => (
            <div key={`${item.server_id}-${item.resource}`} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 p-3">
              <div>
                <p className="font-medium text-white">{item.hostname} · {item.resource}</p>
                <p className="mt-1 text-xs text-amber-400">
                  HISTORICAL · {item.trend_direction} · {item.metric_freshness}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Last recorded value {percent(item.current)}
                  {item.trend_per_hour != null
                    ? ` · Historical trend ${item.trend_per_hour}% per hour`
                    : ''}
                </p>
              </div>
              <div className="text-right text-xs text-slate-400">
                <p>Not used for current projections</p>
                <p>R² {item.r_squared ?? '—'} · {item.confidence}</p>
              </div>
            </div>
          ))}
        </section>
      )}

      <section className="cp-card space-y-3 p-5">
        <div>
          <h2 className="font-semibold text-white">Capacity recommendations</h2>
          <p className="mt-1 text-xs text-slate-500">
            Recommendations are review actions; CloudPilot does not automatically resize or scale infrastructure.
          </p>
        </div>
        {(data?.capacity_v4?.recommendations || []).length ? (
          data.capacity_v4.recommendations.map((item, index) => (
            <div key={`${item.server_id}-${item.resource || 'telemetry'}-${index}`} className="rounded-lg border border-slate-800 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium text-white">
                  {item.hostname}{item.resource ? ` · ${item.resource}` : ''}
                </p>
                <StatusBadge status={item.priority} />
              </div>
              <p className="mt-2 text-sm text-slate-300">{item.action}</p>
              <p className="mt-1 text-xs text-slate-500">{item.reason}</p>
              <p className="mt-1 text-xs text-slate-500">Evidence: {item.evidence}</p>
            </div>
          ))
        ) : (
          <p className="text-sm text-slate-500">No additional capacity recommendations at this time.</p>
        )}
      </section>


      <section className="cp-card space-y-4 p-5">
        <div>
          <h2 className="text-lg font-semibold text-white">Fleet capacity planning · v5</h2>
          <p className="mt-1 text-xs text-slate-500">
            Fresh-data projections across 24 hours, 7 days and 30 days.
            Long-range estimates are directional, not guarantees.
          </p>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          {Object.entries(RESOURCE_META).map(([key, meta]) => {
            const item = data?.capacity_v5?.fleet_forecasts?.[key] || {}
            const Icon = meta.icon
            return (
              <div key={key} className="rounded-lg border border-slate-800 p-4">
                <div className="flex items-center gap-2 text-sm text-slate-300">
                  <Icon size={16} /> {meta.label}
                </div>
                <p className="mt-3 text-xl font-bold text-white">
                  {percent(item.current_average)}
                </p>
                <p className="mt-1 text-xs text-slate-500">Current fresh average</p>
                <div className="mt-3 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-400">24 hours</span>
                    <span className="text-white">{percent(item.projected_average_24h)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">7 days</span>
                    <span className="text-white">{percent(item.projected_average_7d)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">30 days</span>
                    <span className="text-white">{percent(item.projected_average_30d)}</span>
                  </div>
                </div>
                <p className="mt-3 text-xs text-slate-500">
                  {item.contributing_servers || 0} reliable contributing servers
                </p>
              </div>
            )
          })}
        </div>
      </section>

      <section className="cp-card space-y-3 p-5">
        <div>
          <h2 className="font-semibold text-white">Capacity headroom intelligence</h2>
          <p className="mt-1 text-xs text-slate-500">
            Remaining utilisation percentage points before warning, critical and full utilisation.
            This is not spare hardware capacity in cores or GB.
          </p>
        </div>
        {(data?.capacity_v5?.headroom || []).length ? (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {data.capacity_v5.headroom.map(item => (
              <div key={`${item.server_id}-${item.resource}`} className="rounded-lg border border-slate-800 p-3">
                <p className="font-medium text-white">{item.hostname} · {item.resource}</p>
                <p className="mt-2 text-sm text-slate-300">
                  Current utilisation: {percent(item.current)}
                </p>
                <div className="mt-2 space-y-1 text-xs text-slate-400">
                  <p>To warning: {item.remaining_to_warning.toFixed(1)} percentage points</p>
                  <p>To critical: {item.remaining_to_critical.toFixed(1)} percentage points</p>
                  <p>To full: {item.remaining_to_full.toFixed(1)} percentage points</p>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">No fresh measurements available for headroom calculations.</p>
        )}
      </section>

      <section className="cp-card space-y-3 p-5">
        <div>
          <h2 className="font-semibold text-white">Server-level 30-day planning forecasts</h2>
          <p className="mt-1 text-xs text-slate-500">
            Only fresh metrics with sufficient samples and R² ≥ 0.50 receive projections.
          </p>
        </div>
        {(data?.capacity_v5?.server_forecasts || []).length ? (
          data.capacity_v5.server_forecasts.map(item => (
            <div key={`${item.server_id}-${item.resource}`} className="rounded-lg border border-slate-800 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium text-white">{item.hostname} · {item.resource}</p>
                <StatusBadge status={item.reliable ? item.confidence : 'UNRELIABLE_TREND'} />
              </div>
              <p className="mt-2 text-xs text-slate-400">
                Current {percent(item.current)} · {item.trend_direction || 'UNKNOWN'}
                {item.trend_per_hour != null ? ` · ${item.trend_per_hour}% per hour` : ''}
              </p>
              <div className="mt-2 grid grid-cols-3 gap-2 text-xs">
                <p className="text-slate-400">24h: <span className="text-white">{percent(item.projections['24h'])}</span></p>
                <p className="text-slate-400">7d: <span className="text-white">{percent(item.projections['7d'])}</span></p>
                <p className="text-slate-400">30d: <span className="text-white">{percent(item.projections['30d'])}</span></p>
              </div>
              <p className="mt-2 text-xs text-slate-500">
                {item.reliable ? 'Projection available' : 'Projection suppressed'} ·
                {' '}R² {item.r_squared ?? '—'} · {item.sample_count} samples
              </p>
            </div>
          ))
        ) : (
          <p className="text-sm text-slate-500">No fresh server forecasts are currently available.</p>
        )}
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <div className="cp-card space-y-3 p-5">
          <h2 className="font-semibold text-white">Capacity planning recommendations · v5</h2>
          {(data?.capacity_v5?.recommendations || []).length ? (
            data.capacity_v5.recommendations.map((item, index) => (
              <div key={`${item.server_id}-${item.resource || 'general'}-${index}`} className="rounded-lg border border-slate-800 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-white">
                    {item.hostname}{item.resource ? ` · ${item.resource}` : ''}
                  </p>
                  <StatusBadge status={item.priority} />
                </div>
                <p className="mt-2 text-sm text-slate-300">{item.action}</p>
                <p className="mt-1 text-xs text-slate-500">{item.reason}</p>
                <p className="mt-1 text-xs text-slate-500">Evidence: {item.evidence}</p>
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">No additional planning recommendations.</p>
          )}
        </div>

        <div className="cp-card space-y-3 p-5">
          <h2 className="font-semibold text-white">Forecast accuracy tracking</h2>
          {(() => {
            const accuracy = data?.capacity_v5?.forecast_accuracy || {}
            return (
              <>
                <StatusBadge status={accuracy.status || 'UNKNOWN'} />
                <p className="text-sm text-slate-300">
                  {accuracy.pending_forecasts || 0} forecasts awaiting target observations.
                </p>
                {(accuracy.evaluated_forecasts || []).length ? (
                  accuracy.evaluated_forecasts.map(item => (
                    <div key={item.horizon_hours} className="rounded-lg border border-slate-800 p-3">
                      <p className="text-sm text-white">
                        {item.horizon_hours} hours · {item.evaluated_count} evaluations
                      </p>
                      <p className="mt-1 text-xs text-slate-400">
                        Mean absolute error: {item.mean_absolute_error_percentage_points} percentage points
                      </p>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-slate-500">
                    Accuracy will appear after forecasts mature and matching metric observations are collected.
                  </p>
                )}
                <p className="text-xs text-slate-500">{accuracy.limitations}</p>
              </>
            )
          })()}
        </div>
      </section>

      <section className="cp-card space-y-2 p-5">
        <h2 className="font-semibold text-white">v5 methodology and cost-data availability</h2>
        <p className="text-xs text-slate-400">{data?.capacity_v5?.methodology?.projection}</p>
        <p className="text-xs text-slate-400">{data?.capacity_v5?.methodology?.headroom}</p>
        <p className="text-xs text-slate-400">{data?.capacity_v5?.methodology?.scaling}</p>
        <p className="text-xs text-amber-300">{data?.capacity_v5?.methodology?.cost}</p>
        {(data?.capacity_v5?.methodology?.limitations || []).map(item => (
          <p key={item} className="text-xs text-slate-500">• {item}</p>
        ))}
      </section>

      <section className="cp-card space-y-3 p-5">
        <h2 className="font-semibold text-white">Forecast methodology & limitations</h2>
        <p className="text-xs text-slate-500">
          V4: {data?.capacity_v4?.methodology?.fleet_projection}
        </p>
        <p className="text-xs text-slate-500">
          {data?.capacity_v4?.methodology?.exhaustion}
        </p>
        {(data?.capacity_v4?.methodology?.limitations || []).map(item => (
          <p key={`v4-${item}`} className="text-sm text-slate-400">• {item}</p>
        ))}
        {(data?.methodology?.limitations || []).map(item => (
          <p key={item} className="text-sm text-slate-400">• {item}</p>
        ))}
        <p className="text-sm text-slate-400">{data?.methodology?.forecast}</p>
        <p className="text-xs text-slate-500">
          Forecast confidence describes historical trend fit and sample quality.
          R² is not a probability or guarantee of future resource usage.
        </p>
        <p className="text-xs text-slate-500">
          Last updated: {data?.generated_at ? new Date(data.generated_at).toLocaleString() : '—'}
        </p>
      </section>
    </div>
  )
}
