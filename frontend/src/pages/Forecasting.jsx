import CloudPilotErrorState from '../components/CloudPilotErrorState'
import CloudPilotEmptyState from '../components/CloudPilotEmptyState'
import { useCallback, useEffect, useMemo, useState } from 'react'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Cpu,
  HardDrive,
  MemoryStick,
  RefreshCw,
  Server,
  ShieldCheck,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { Line } from 'react-chartjs-2'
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

import {
  getForecastSummary,
  getForecastHistory,
  getForecastAlerts,
  acknowledgeForecastAlert,
} from '../services/api'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
  Filler,
)

const RESOURCE_CONFIG = {
  cpu: { label: 'CPU', icon: Cpu },
  memory: { label: 'Memory', icon: MemoryStick },
  disk: { label: 'Disk', icon: HardDrive },
}

const CHART_COLORS = [
  '#22d3ee',
  '#a78bfa',
  '#34d399',
  '#f59e0b',
  '#f87171',
]

function formatEta(minutes) {
  if (minutes === null || minutes === undefined || !Number.isFinite(Number(minutes))) {
    return 'No reliable ETA'
  }

  const value = Number(minutes)

  if (value < 1) return 'Less than 1 minute'
  if (value < 60) return `${Math.round(value)} minutes`
  if (value < 1440) return `${(value / 60).toFixed(1)} hours`

  return `${(value / 1440).toFixed(1)} days`
}

function formatTime(timestamp) {
  if (!timestamp) return '—'

  const date = new Date(timestamp)

  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString()
}

function riskColor(level) {
  switch (level) {
    case 'CRITICAL':
      return 'text-red-400 bg-red-500/10 border-red-500/20'
    case 'HIGH':
      return 'text-orange-400 bg-orange-500/10 border-orange-500/20'
    case 'MEDIUM':
      return 'text-amber-400 bg-amber-500/10 border-amber-500/20'
    default:
      return 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20'
  }
}

function statusColor(status) {
  if (status === 'CRITICAL') return 'text-red-400'
  if (status === 'WARNING') return 'text-orange-400'
  if (status === 'APPROACHING_CRITICAL') return 'text-amber-400'
  if (status === 'NORMAL') return 'text-emerald-400'
  return 'text-slate-400'
}

function RiskBadge({ level }) {
  return (
    <span className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${riskColor(level)}`}>
      {level || 'UNKNOWN'}
    </span>
  )
}

function SummaryCard({ title, value, description, icon: Icon, color }) {
  return (
    <article className="cp-card p-5">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-slate-400">{title}</p>
          <p className="mt-2 text-3xl font-bold text-white">{value}</p>
          <p className="mt-2 text-xs text-slate-500">{description}</p>
        </div>

        <div className={`rounded-xl bg-${color}-500/10 p-3 text-${color}-400`}>
          <Icon size={23} />
        </div>
      </div>
    </article>
  )
}

function ResourceCard({ resourceKey, forecast }) {
  const config = RESOURCE_CONFIG[resourceKey]
  const Icon = config.icon
  const currentValue = Number(forecast.current_value)
  const hasValue = Number.isFinite(currentValue)
  const threshold = Number(forecast.critical_threshold)
  const hasThreshold = Number.isFinite(threshold)
  const progress = hasValue
    ? Math.min(100, Math.max(0, currentValue))
    : 0

  return (
    <article className="cp-card p-5">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-blue-500/10 p-2.5 text-blue-400">
            <Icon size={21} />
          </div>
          <h3 className="font-semibold text-white">{config.label}</h3>
        </div>

        <span className={`text-xs font-semibold ${statusColor(forecast.status)}`}>
          {forecast.status?.replaceAll('_', ' ') || 'UNKNOWN'}
        </span>
      </div>

      <div className="flex items-end gap-2">
        <span className="text-3xl font-bold text-white">
          {hasValue ? `${currentValue.toFixed(1)}%` : '—'}
        </span>
        <span className="mb-1 text-xs text-slate-500">
          Current usage
        </span>
      </div>

      <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-800">
        <div
          className={`h-full rounded-full transition-all ${
            forecast.status === 'CRITICAL'
              ? 'bg-red-500'
              : forecast.status === 'WARNING'
                ? 'bg-orange-500'
                : 'bg-cyan-500'
          }`}
          style={{ width: `${progress}%` }}
        />
      </div>

      <div className="mt-3 flex justify-between text-xs text-slate-500">
        <span>Current usage</span>
        <span>
          Critical: {hasThreshold ? `${threshold.toFixed(0)}%` : '—'}
        </span>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-800 pt-4">
        <div>
          <p className="text-xs text-slate-500">Estimated exhaustion</p>
          <p className="mt-1 text-sm font-semibold text-white">
            {formatEta(forecast.estimated_minutes)}
          </p>
        </div>

        <div>
          <p className="text-xs text-slate-500">Confidence</p>
          <p className="mt-1 text-sm font-semibold text-white">
            {forecast.confidence || '—'}
          </p>
        </div>

        <div>
          <p className="text-xs text-slate-500">Trend / minute</p>
          <p className="mt-1 text-sm font-semibold text-white">
            {Number.isFinite(Number(forecast.slope_per_minute))
              ? `${Number(forecast.slope_per_minute).toFixed(4)}%`
              : '—'}
          </p>
        </div>

        <div>
          <p className="text-xs text-slate-500">Samples analyzed</p>
          <p className="mt-1 text-sm font-semibold text-white">
            {forecast.samples_analyzed ?? '—'}
          </p>
        </div>
      </div>
    </article>
  )
}

function Forecasting() {
  const [summary, setSummary] = useState(null)
  const [history, setHistory] = useState([])
  const [alerts, setAlerts] = useState([])
  const [selectedServer, setSelectedServer] = useState('all')
  const [hours, setHours] = useState(24)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [acknowledging, setAcknowledging] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const loadData = useCallback(async (showLoading = false) => {
    if (showLoading) setRefreshing(true)

    try {
      const [summaryData, historyData, alertData] = await Promise.all([
        getForecastSummary(),
        getForecastHistory(
          selectedServer === 'all' ? null : selectedServer,
          hours,
        ),
        getForecastAlerts(),
      ])

      setSummary(summaryData)
      setHistory(historyData.history || [])
      setAlerts(alertData.alerts || [])
      setError('')
      setLastUpdated(new Date())
    } catch (err) {
      setError(err.message || 'Unable to load forecasting data.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [selectedServer, hours])

  useEffect(() => {
    const initialLoad = setTimeout(() => {
      loadData()
    }, 0)

    const interval = setInterval(() => {
      if (!document.hidden) loadData()
    }, 15000)

    return () => {
      clearTimeout(initialLoad)
      clearInterval(interval)
    }
  }, [loadData])

  const servers = summary?.servers || []

  const selectedForecast = selectedServer === 'all'
    ? summary?.highest_risk
    : servers.find((server) => server.server_id === selectedServer)

  const resources = selectedForecast?.predictions?.resources || {}

  const activeAlerts = alerts.filter(
    (alert) => alert.status === 'ACTIVE',
  )
  const alertPagination = useCloudPilotPagination(alerts, 10)

  const chartData = useMemo(() => {
    const grouped = new Map()

    history.forEach((item) => {
      const key = item.server_id

      if (!grouped.has(key)) {
        grouped.set(key, {
          label: item.hostname || 'Server',
          points: [],
        })
      }

      grouped.get(key).points.push(item)
    })

    const labels = [...new Set(
      history.map((item) => item.timestamp),
    )].sort((a, b) => new Date(a) - new Date(b))

    return {
      labels: labels.map((timestamp) =>
        new Date(timestamp).toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
        }),
      ),
      datasets: [...grouped.values()].map((group, index) => {
        const values = new Map(
          group.points.map((point) => [
            point.timestamp,
            point.risk_score,
          ]),
        )

        return {
          label: group.label,
          data: labels.map((timestamp) => values.get(timestamp) ?? null),
          borderColor: CHART_COLORS[index % CHART_COLORS.length],
          backgroundColor: CHART_COLORS[index % CHART_COLORS.length],
          borderWidth: 2,
          tension: 0.3,
          spanGaps: true,
          pointRadius: 0,
        }
      }),
    }
  }, [history])

  const chartOptions = useMemo(() => ({
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: {
      intersect: false,
      mode: 'index',
    },
    plugins: {
      legend: {
        display: true,
        labels: { color: '#94a3b8' },
      },
    },
    scales: {
      x: {
        grid: { color: 'rgba(148, 163, 184, 0.08)' },
        ticks: { color: '#64748b', maxTicksLimit: 10 },
      },
      y: {
        min: 0,
        max: 100,
        grid: { color: 'rgba(148, 163, 184, 0.08)' },
        ticks: { color: '#64748b' },
        title: {
          display: true,
          text: 'Risk score',
          color: '#64748b',
        },
      },
    },
  }), [])

  async function handleAcknowledge(alertId) {
    setAcknowledging(alertId)

    try {
      await acknowledgeForecastAlert(
        alertId,
        'CloudPilot Operator',
      )
      await loadData()
    } catch (err) {
      setError(err.message || 'Unable to acknowledge alert.')
    } finally {
      setAcknowledging('')
    }
  }

  if (loading && !summary) {
    return <CloudPilotSkeleton variant="charts" count={4} />
  }

  return (
    <div className="space-y-7">
      <section className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">
            AI Incident Forecasting
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Infrastructure risk trends and predictive resource monitoring.
          </p>
          {lastUpdated && (
            <p className="mt-2 text-xs text-slate-500">
              Last updated: {lastUpdated.toLocaleTimeString()}
            </p>
          )}
        </div>

        <button
          onClick={() => loadData(true)}
          disabled={refreshing}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw size={14} className={refreshing ? 'animate-spin' : ''} />
          Refresh
        </button>
      </section>

      {error && (
        <CloudPilotErrorState
          title="Forecasting data unavailable"
          message={error}
          onRetry={() => loadData(true)}
          retrying={refreshing}
        />
      )}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          title="Monitored Servers"
          value={summary?.server_count ?? 0}
          description="Servers with forecast history"
          icon={Server}
          color="blue"
        />

        <SummaryCard
          title="Average Risk"
          value={`${summary?.average_risk_score ?? 0}/100`}
          description="Infrastructure risk score"
          icon={Activity}
          color="cyan"
        />

        <SummaryCard
          title="Active Alerts"
          value={activeAlerts.length}
          description="Awaiting acknowledgment"
          icon={AlertTriangle}
          color="orange"
        />

        <SummaryCard
          title="Critical Alerts"
          value={summary?.alerts?.critical ?? 0}
          description="Critical forecast alerts"
          icon={ShieldCheck}
          color="red"
        />
      </section>

      <section className="cp-card p-5">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold text-white">
              Historical Infrastructure Risk
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Risk score history from stored forecast snapshots.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              value={selectedServer}
              onChange={(event) => setSelectedServer(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-300"
            >
              <option value="all">All servers</option>
              {servers.map((server) => (
                <option key={server.server_id} value={server.server_id}>
                  {server.hostname}
                </option>
              ))}
            </select>

            <select
              value={hours}
              onChange={(event) => setHours(Number(event.target.value))}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-300"
            >
              <option value={24}>Last 24 hours</option>
              <option value={48}>Last 48 hours</option>
              <option value={168}>Last 7 days</option>
            </select>
          </div>
        </div>

        <div className="h-72">
          {chartData.labels.length > 0 ? (
            <Line data={chartData} options={chartOptions} />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              No historical forecast data available for this selection.
            </div>
          )}
        </div>
      </section>

      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-white">
              Resource Exhaustion Forecast
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              {selectedForecast?.hostname
                ? `Forecast for ${selectedForecast.hostname}`
                : 'Select a server to inspect resource forecasts.'}
            </p>
          </div>

          {selectedForecast && (
            <RiskBadge level={selectedForecast.risk_level} />
          )}
        </div>

        {Object.keys(resources).length > 0 ? (
          <div className="grid gap-4 lg:grid-cols-3">
            {Object.entries(RESOURCE_CONFIG).map(([key]) => (
              resources[key] && (
                <ResourceCard
                  key={key}
                  resourceKey={key}
                  forecast={resources[key]}
                />
              )
            ))}
          </div>
        ) : (
          <div className="cp-card p-6 text-center text-sm text-slate-500">
            No resource forecast is available yet.
          </div>
        )}
      </section>

      <section className="cp-card overflow-hidden">
        <div className="border-b border-slate-800 p-5">
          <h3 className="font-semibold text-white">
            Server Risk Ranking
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            Servers ordered by their latest forecast risk score.
          </p>
        </div>

        {servers.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[650px] text-left text-sm">
              <thead className="bg-slate-900/60 text-xs text-slate-500">
                <tr>
                  <th className="px-5 py-3">Server</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Risk</th>
                  <th className="px-5 py-3">Primary risk</th>
                  <th className="px-5 py-3">Last forecast</th>
                </tr>
              </thead>
              <tbody>
                {servers.map((server) => (
                  <tr
                    key={server.server_id}
                    className="border-t border-slate-800"
                  >
                    <td className="px-5 py-4 font-medium text-white">
                      {server.hostname}
                    </td>
                    <td className="px-5 py-4">
                      <span className={`flex items-center gap-2 text-xs ${
                        server.server_status === 'ONLINE'
                          ? 'text-emerald-400'
                          : 'text-red-400'
                      }`}>
                        {server.server_status === 'ONLINE'
                          ? <Wifi size={14} />
                          : <WifiOff size={14} />}
                        {server.server_status}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-white">
                          {server.risk_score}/100
                        </span>
                        <RiskBadge level={server.risk_level} />
                      </div>
                    </td>
                    <td className="px-5 py-4 capitalize text-slate-300">
                      {server.primary_risk || '—'}
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-500">
                      {formatTime(server.timestamp)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="p-6 text-sm text-slate-500">
            No server forecast snapshots are available.
          </p>
        )}
      </section>

      <section className="cp-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 p-5">
          <div>
            <h3 className="font-semibold text-white">
              Early-Warning Alerts
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Predicted resource risks requiring attention.
            </p>
          </div>

          <span className="rounded-full bg-orange-500/10 px-3 py-1 text-xs font-semibold text-orange-400">
            {activeAlerts.length} active
          </span>
        </div>

        {alerts.length > 0 ? (
          <>
            <div className="divide-y divide-slate-800">
            {alertPagination.items.map((alert) => (
              <article
                key={alert.alert_id}
                className="flex flex-col gap-4 p-5 lg:flex-row lg:items-center lg:justify-between"
              >
                <div className="min-w-0">
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <RiskBadge level={alert.severity} />
                    <span className="text-xs font-semibold text-slate-300">
                      {alert.component}
                    </span>
                    <span className="text-xs text-slate-500">
                      {alert.hostname}
                    </span>
                    <span className="rounded-full bg-slate-800 px-2 py-1 text-[10px] text-slate-400">
                      {alert.status}
                    </span>
                  </div>

                  <p className="text-sm text-slate-300">
                    {alert.message}
                  </p>

                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
                    <span>
                      Current: {alert.current_value ?? '—'}%
                    </span>
                    <span>
                      Threshold: {alert.threshold_value ?? '—'}%
                    </span>
                    <span>
                      Estimated: {formatEta(alert.estimated_minutes)}
                    </span>
                    <span>
                      Created: {formatTime(alert.created_at)}
                    </span>
                  </div>
                </div>

                {alert.status === 'ACTIVE' && (
                  <button
                    onClick={() => handleAcknowledge(alert.alert_id)}
                    disabled={acknowledging === alert.alert_id}
                    className="flex shrink-0 items-center justify-center gap-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-4 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/20 disabled:opacity-50"
                  >
                    {acknowledging === alert.alert_id
                      ? <RefreshCw size={14} className="animate-spin" />
                      : <CheckCircle2 size={14} />}
                    Acknowledge
                  </button>
                )}

                {alert.status === 'ACKNOWLEDGED' && (
                  <span className="shrink-0 text-xs text-emerald-400">
                    Acknowledged by {alert.acknowledged_by || 'Operator'}
                  </span>
                )}
              </article>
            ))}
            </div>
            <CloudPilotPagination
              table={alertPagination.table}
              totalItems={alerts.length}
            />
          </>
        ) : error ? null : (
          <CloudPilotEmptyState
            title="No forecast alerts"
            description="No active or historical resource exhaustion alerts were returned."
            compact
          />
        )}
      </section>

      <p className="flex items-start gap-2 text-xs leading-relaxed text-slate-500">
        <Clock3 size={14} className="mt-0.5 shrink-0" />
        Forecasts use recent metric trends and statistical extrapolation.
        Estimated exhaustion times are indicative, not guaranteed failure
        predictions. Confidence and sample count should be considered when
        interpreting each estimate.
      </p>
    </div>
  )
}

export default Forecasting
