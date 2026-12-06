import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  GitBranch,
  RefreshCw,
  Server,
  ShieldAlert,
} from 'lucide-react'

import {
  getServerIncidents,
  getServerIncidentCorrelations,
  acknowledgeServerIncident,
  reopenServerIncident,
} from '../services/api'

const severityStyles = {
  CRITICAL: 'border-red-500/30 bg-red-500/10 text-red-400',
  HIGH: 'border-orange-500/30 bg-orange-500/10 text-orange-400',
  MEDIUM: 'border-yellow-500/30 bg-yellow-500/10 text-yellow-400',
  LOW: 'border-blue-500/30 bg-blue-500/10 text-blue-400',
}

function SeverityBadge({ severity }) {
  return (
    <span
      className={`rounded-full border px-3 py-1 text-xs font-bold ${
        severityStyles[severity] || severityStyles.LOW
      }`}
    >
      {severity}
    </span>
  )
}

function formatIncidentDuration(seconds) {
  const total = Math.max(0, Number(seconds) || 0)

  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const remainingSeconds = total % 60

  if (days > 0) return `${days}d ${hours}h ${minutes}m`
  if (hours > 0) return `${hours}h ${minutes}m`
  if (minutes > 0) return `${minutes}m ${remainingSeconds}s`

  return `${remainingSeconds}s`
}

function ServerIncidentCard({
  incident,
  onAcknowledge,
  onReopen,
  actionLoading,
}) {
  const recovered = incident.status === 'RECOVERED'

  return (
    <div className="border-b border-slate-800 p-5 last:border-b-0">
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <SeverityBadge severity={incident.severity} />

            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${
                recovered
                  ? 'bg-green-500/10 text-green-400'
                  : 'bg-red-500/10 text-red-400'
              }`}
            >
              {incident.status}
            </span>

            {incident.acknowledged && (
              <span className="text-xs text-green-400">
                Acknowledged by {incident.acknowledged_by}
              </span>
            )}
          </div>

          <div>
            <h4 className="font-semibold text-white">
              {incident.component} Usage Alert
            </h4>
            <p className="mt-1 text-sm text-slate-400">
              {incident.message}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="text-xs text-slate-500">Hostname</p>
              <p className="mt-1 text-sm text-slate-200">
                {incident.hostname || 'Unknown'}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-500">IP Address</p>
              <p className="mt-1 text-sm text-slate-200">
                {incident.ip_address || 'Unknown'}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-500">Current Value</p>
              <p className="mt-1 text-sm font-semibold text-white">
                {incident.current_value != null
                  ? `${incident.current_value}%`
                  : '—'}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-500">Threshold</p>
              <p className="mt-1 text-sm text-slate-200">
                {incident.threshold_value != null
                  ? `${incident.threshold_value}%`
                  : '—'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-4 text-xs text-slate-500">
            <span>Events: {incident.event_count}</span>
            <span>
              Duration: {formatIncidentDuration(incident.duration_seconds)}
            </span>
            <span>
              First observed:{' '}
              {new Date(incident.first_observed).toLocaleString()}
            </span>
            {incident.acknowledged_at && (
              <span>
                Acknowledged:{' '}
                {new Date(incident.acknowledged_at).toLocaleString()}
              </span>
            )}
            {incident.resolved_at && (
              <span>
                Recovered:{' '}
                {new Date(incident.resolved_at).toLocaleString()}
              </span>
            )}
          </div>

          <div className="mt-4 rounded-lg border border-slate-800 bg-slate-900/50 p-4">
            <h5 className="mb-3 text-sm font-semibold text-slate-200">
              Incident Timeline
            </h5>

            {incident.timeline?.length > 0 ? (
              <ol className="space-y-3">
                {incident.timeline.map((event) => (
                  <li key={event.event_id} className="flex gap-3">
                    <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-sky-400" />
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-200">
                        {event.event_type.replaceAll('_', ' ')}
                        {event.actor ? ` — ${event.actor}` : ''}
                      </p>
                      <p className="mt-1 text-xs text-slate-400">
                        {event.message}
                      </p>
                      <p className="mt-1 text-xs text-slate-600">
                        {new Date(event.created_at).toLocaleString()}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-xs text-slate-500">
                No event history available for this incident.
              </p>
            )}
          </div>

          <p className="break-all text-xs text-slate-600">
            Incident ID: {incident.incident_id}
          </p>
        </div>

        {!recovered && (
          <button
            onClick={() =>
              incident.acknowledged
                ? onReopen(incident.incident_id)
                : onAcknowledge(incident.incident_id)
            }
            disabled={actionLoading}
            className={`rounded-lg px-4 py-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
              incident.acknowledged
                ? 'border border-orange-500/30 bg-orange-500/10 text-orange-400 hover:bg-orange-500/20'
                : 'border border-green-500/30 bg-green-500/10 text-green-400 hover:bg-green-500/20'
            }`}
          >
            {actionLoading
              ? 'Processing...'
              : incident.acknowledged
                ? 'Reopen'
                : 'Acknowledge'}
          </button>
        )}
      </div>
    </div>
  )
}

function ServerIncidents() {
  const [data, setData] = useState(null)
  const [correlationData, setCorrelationData] = useState(null)
  const [correlationError, setCorrelationError] = useState('')
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)
  const [actionLoadingId, setActionLoadingId] = useState(null)

  const [filters, setFilters] = useState({
    severity: 'ALL',
    status: 'ALL',
    component: 'ALL',
    server: 'ALL',
  })

  const loadServerIncidents = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)

    try {
      const [incidentResult, correlationResult] = await Promise.allSettled([
        getServerIncidents(),
        getServerIncidentCorrelations(),
      ])

      if (incidentResult.status === 'rejected') {
        throw incidentResult.reason
      }

      setData(incidentResult.value)
      setError('')

      if (correlationResult.status === 'fulfilled') {
        setCorrelationData(correlationResult.value)
        setCorrelationError('')
      } else {
        setCorrelationError(
          correlationResult.reason?.message ||
          'Unable to load incident correlations'
        )
      }

      setLastUpdated(new Date())
    } catch (err) {
      setError(err.message || 'Unable to load server incidents')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  const handleAcknowledge = async (incidentId) => {
    const acknowledgedBy = window.prompt('Enter the engineer name:')

    if (!acknowledgedBy || !acknowledgedBy.trim()) return

    setActionLoadingId(incidentId)
    setError('')

    try {
      await acknowledgeServerIncident(
        incidentId,
        acknowledgedBy.trim(),
      )
      await loadServerIncidents()
    } catch (err) {
      setError(err.message || 'Failed to acknowledge server incident')
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleReopen = async (incidentId) => {
    const confirmed = window.confirm(
      `Are you sure you want to reopen ${incidentId}?`,
    )

    if (!confirmed) return

    setActionLoadingId(incidentId)
    setError('')

    try {
      await reopenServerIncident(incidentId)
      await loadServerIncidents()
    } catch (err) {
      setError(err.message || 'Failed to reopen server incident')
    } finally {
      setActionLoadingId(null)
    }
  }

  useEffect(() => {
    const initialTimeout = setTimeout(() => {
      loadServerIncidents()
    }, 0)

    const interval = setInterval(() => {
      loadServerIncidents()
    }, 10000)

    return () => {
      clearTimeout(initialTimeout)
      clearInterval(interval)
    }
  }, [loadServerIncidents])

  const summary = data?.severity_summary || {}
  const status = data?.status_summary || {}

  const incidents = data?.incidents || []

  const serverOptions = [
    ...new Map(
      incidents.map((incident) => [
        incident.server_id,
        {
          id: incident.server_id,
          hostname: incident.hostname || incident.server_id,
        },
      ]),
    ).values(),
  ]

  const filteredIncidents = incidents.filter((incident) => {
    return (
      (filters.severity === 'ALL' ||
        incident.severity === filters.severity) &&
      (filters.status === 'ALL' ||
        incident.status === filters.status) &&
      (filters.component === 'ALL' ||
        incident.component === filters.component) &&
      (filters.server === 'ALL' ||
        incident.server_id === filters.server)
    )
  })

  if (loading && !data) {
    return (
      <div className="cp-card flex min-h-40 items-center justify-center gap-3 text-slate-400">
        <RefreshCw className="animate-spin" size={20} />
        Loading server incidents...
      </div>
    )
  }

  return (
    <section className="cp-card overflow-hidden">
      <div className="flex flex-col justify-between gap-3 border-b border-slate-800 p-5 sm:flex-row sm:items-center">
        <div>
          <h3 className="flex items-center gap-2 font-bold text-white">
            <Server size={19} className="text-blue-400" />
            Server Metric Incidents
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            CPU, memory and disk threshold monitoring
          </p>
        </div>

        <div className="flex items-center gap-3">
          {lastUpdated && (
            <span className="flex items-center gap-1 text-xs text-slate-500">
              <Clock size={13} />
              {lastUpdated.toLocaleTimeString()}
            </span>
          )}

          <button
            onClick={() => loadServerIncidents(true)}
            disabled={refreshing}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw
              size={14}
              className={refreshing ? 'animate-spin' : ''}
            />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="m-5 flex items-center gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">
          <AlertTriangle size={17} />
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 border-b border-slate-800 p-5 lg:grid-cols-4">
        {[
          {
            title: 'Total',
            value: data?.total_incidents,
            icon: Activity,
            color: 'text-blue-400',
          },
          {
            title: 'Critical',
            value: summary.CRITICAL,
            icon: ShieldAlert,
            color: 'text-red-400',
          },
          {
            title: 'Active',
            value: status.ACTIVE,
            icon: AlertTriangle,
            color: 'text-orange-400',
          },
          {
            title: 'Recovered',
            value: status.RECOVERED,
            icon: CheckCircle2,
            color: 'text-green-400',
          },
        ].map((card) => {
          const Icon = card.icon

          return (
            <div key={card.title} className="rounded-lg bg-slate-900 p-4">
              <div className={`flex items-center gap-2 ${card.color}`}>
                <Icon size={17} />
                <span className="text-xs">{card.title}</span>
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {card.value ?? 0}
              </p>
            </div>
          )
        })}
      </div>


      {/* AI-Powered Incident Correlation */}
      <div className="border-b border-slate-800 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="flex items-center gap-2 font-bold text-white">
              <GitBranch size={18} className="text-purple-400" />
              AI-Powered Incident Correlation
            </h4>
            <p className="mt-1 text-xs text-slate-500">
              Rule-based analysis of related incidents within a
              {` ${correlationData?.window_minutes ?? 15}-minute window`}
            </p>
          </div>

          <span className="rounded-full border border-purple-500/30 bg-purple-500/10 px-3 py-1 text-xs font-bold text-purple-400">
            {correlationData?.total_correlations ?? 0} Correlations
          </span>
        </div>

        {correlationError && (
          <div className="mb-3 rounded-lg border border-yellow-500/30 bg-yellow-500/10 p-3 text-xs text-yellow-400">
            {correlationError}
          </div>
        )}

        {correlationData?.correlations?.length > 0 ? (
          <div className="space-y-3">
            {correlationData.correlations.map((correlation) => (
              <div
                key={correlation.correlation_id}
                className="rounded-lg border border-slate-700 bg-slate-900/70 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-white">
                    {correlation.rule.replaceAll('_', ' ')}
                  </span>

                  <span
                    className={`rounded-full border px-3 py-1 text-xs font-bold ${
                      correlation.confidence === 'HIGH'
                        ? 'border-green-500/30 bg-green-500/10 text-green-400'
                        : 'border-yellow-500/30 bg-yellow-500/10 text-yellow-400'
                    }`}
                  >
                    {correlation.confidence} CONFIDENCE
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <p className="text-xs text-slate-500">Servers</p>
                    <div className="mt-1 space-y-1">
                      {(correlation.servers || []).map((server) => (
                        <p
                          key={server.server_id}
                          className="break-all text-sm text-slate-200"
                        >
                          {server.hostname || server.server_id}
                        </p>
                      ))}
                    </div>
                  </div>

                  <div>
                    <p className="text-xs text-slate-500">Components</p>
                    <p className="mt-1 text-sm text-slate-200">
                      {(correlation.components || []).join(', ') || '—'}
                    </p>
                  </div>

                  <div>
                    <p className="text-xs text-slate-500">Time Difference</p>
                    <p className="mt-1 text-sm text-slate-200">
                      {correlation.time_difference_minutes} minutes
                    </p>
                  </div>
                </div>

                <div className="mt-3 rounded-lg bg-slate-800/70 p-3">
                  <p className="text-xs font-semibold text-slate-300">
                    Supporting Evidence
                  </p>
                  <p className="mt-1 text-sm text-slate-400">
                    {correlation.evidence}
                  </p>
                </div>

                <div className="mt-3 flex items-start gap-2 text-xs text-yellow-400">
                  <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                  <p>{correlation.causation_warning}</p>
                </div>

                <p className="mt-3 break-all text-xs text-slate-600">
                  Related Incident IDs: {
                    (correlation.related_incident_ids || []).join(', ')
                  }
                </p>
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-lg bg-slate-900/60 p-5 text-center">
            <GitBranch className="mx-auto mb-2 text-slate-500" size={25} />
            <p className="text-sm text-slate-400">
              {correlationError
                ? 'Correlation data is currently unavailable.'
                : 'No related incidents detected.'}
            </p>
          </div>
        )}

        {correlationData?.notice && (
          <p className="mt-3 text-xs text-slate-500">
            {correlationData.notice}
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-3 border-b border-slate-800 p-5 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            key: 'severity',
            label: 'Severity',
            options: ['ALL', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'],
          },
          {
            key: 'status',
            label: 'Status',
            options: ['ALL', 'ACTIVE', 'RECOVERED'],
          },
          {
            key: 'component',
            label: 'Component',
            options: ['ALL', 'CPU', 'Memory', 'Disk', 'Availability'],
          },
        ].map((filter) => (
          <label key={filter.key} className="text-xs text-slate-400">
            {filter.label}
            <select
              value={filters[filter.key]}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  [filter.key]: event.target.value,
                }))
              }
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
            >
              {filter.options.map((option) => (
                <option key={option} value={option}>
                  {option === 'ALL' ? 'All' : option}
                </option>
              ))}
            </select>
          </label>
        ))}

        <label className="text-xs text-slate-400">
          Server
          <select
            value={filters.server}
            onChange={(event) =>
              setFilters((current) => ({
                ...current,
                server: event.target.value,
              }))
            }
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
          >
            <option value="ALL">All servers</option>
            {serverOptions.map((server) => (
              <option key={server.id} value={server.id}>
                {server.hostname}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3">
        <p className="text-xs text-slate-400">
          Showing {filteredIncidents.length} of {incidents.length} incidents
        </p>

        <button
          onClick={() =>
            setFilters({
              severity: 'ALL',
              status: 'ALL',
              component: 'ALL',
              server: 'ALL',
            })
          }
          className="text-xs text-blue-400 hover:text-blue-300"
        >
          Clear filters
        </button>
      </div>

      {filteredIncidents.length > 0 ? (
        filteredIncidents.map((incident) => (
          <ServerIncidentCard
            key={incident.incident_id}
            incident={incident}
            onAcknowledge={handleAcknowledge}
            onReopen={handleReopen}
            actionLoading={actionLoadingId === incident.incident_id}
          />
        ))
      ) : (
        <div className="p-10 text-center">
          <CheckCircle2
            className="mx-auto mb-3 text-green-400"
            size={32}
          />
          <p className="font-semibold text-white">
            {incidents.length > 0
              ? 'No incidents match these filters'
              : 'No server incidents detected'}
          </p>
          <p className="mt-1 text-sm text-slate-400">
            {incidents.length > 0
              ? 'Try changing or clearing your filters.'
              : 'Server incidents will appear here when monitoring detects an issue.'}
          </p>
        </div>
      )}
    </section>
  )
}

export default ServerIncidents
