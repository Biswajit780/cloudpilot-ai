import CloudPilotErrorState from '../components/CloudPilotErrorState'
import CloudPilotEmptyState from '../components/CloudPilotEmptyState'
import { useCallback, useEffect, useState } from 'react'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import { Virtuoso } from 'react-virtuoso'
import VirtualizedScroller from '../components/VirtualizedScroller'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldAlert,
  Activity,
  ChevronDown,
  ChevronUp,
  Server,
  Search,
  Filter,
} from 'lucide-react'

import {
  getIncidents,
  acknowledgeIncident,
  reopenIncident,
  getOperationsIntelligence,
} from '../services/api'

import ServerIncidents from '../components/ServerIncidents'

const severityStyles = {
  CRITICAL: 'border-red-500/30 bg-red-500/10 text-red-400',
  HIGH: 'border-orange-500/30 bg-orange-500/10 text-orange-400',
  MEDIUM: 'border-yellow-500/30 bg-yellow-500/10 text-yellow-400',
  LOW: 'border-blue-500/30 bg-blue-500/10 text-blue-400',
  INFORMATIONAL: 'border-slate-500/30 bg-slate-500/10 text-slate-400',
}

function SummaryCard({ title, value, icon: Icon, color }) {
  return (
    <div className="cp-card p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{title}</p>
        <div className={`rounded-lg bg-slate-800 p-2 ${color}`}>
          <Icon size={20} />
        </div>
      </div>
      <p className="mt-4 text-3xl font-bold text-white">{value ?? 0}</p>
    </div>
  )
}

function SeverityBadge({ severity }) {
  return (
    <span
      className={`inline-flex rounded-full border px-3 py-1 text-xs font-bold ${
        severityStyles[severity] || severityStyles.INFORMATIONAL
      }`}
    >
      {severity}
    </span>
  )
}

function StatusBadge({ status }) {
  const recovered = status === 'RECOVERY OBSERVED'

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
        recovered
          ? 'bg-green-500/10 text-green-400'
          : 'bg-red-500/10 text-red-400'
      }`}
    >
      {recovered ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
      {status}
    </span>
  )
}

function IncidentRow({
  incident,
  onAcknowledge,
  onReopen,
  actionLoading,
}) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="border-b border-slate-800 last:border-b-0">
      <div className="grid grid-cols-1 gap-4 p-5 md:grid-cols-[1fr_1fr_1.3fr_auto] md:items-center">
        <div>
          <p className="font-semibold text-white">{incident.incident_id}</p>
          <p className="mt-1 text-xs text-slate-500">
            {incident.component}
          </p>
        </div>

        <div>
          <SeverityBadge severity={incident.severity} />
        </div>

        <div className="space-y-2">
          <StatusBadge status={incident.status} />

          {incident.acknowledged ? (
            <div className="text-xs text-green-400">
              <p className="font-semibold">Acknowledged</p>
              <p className="mt-1 text-slate-400">
                By: {incident.acknowledged_by}
              </p>
              <p className="text-slate-500">
                {incident.acknowledged_at
                  ? new Date(incident.acknowledged_at).toLocaleString()
                  : ''}
              </p>
            </div>
          ) : (
            <p className="text-xs text-orange-400">
              Awaiting acknowledgment
            </p>
          )}
        </div>

        <button
          onClick={() => setExpanded((current) => !current)}
          className="flex items-center gap-2 text-sm font-medium text-blue-400 hover:text-blue-300"
          aria-expanded={expanded}
        >
          {expanded ? 'Hide details' : 'View details'}
          {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>

        <button
          onClick={() =>
            incident.acknowledged
              ? onReopen(incident.incident_id)
              : onAcknowledge(incident.incident_id)
          }
          disabled={actionLoading}
          className={`rounded-lg px-3 py-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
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
      </div>

      {expanded && (
        <div className="space-y-5 bg-slate-900/60 p-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <p className="text-xs text-slate-500">First observed</p>
              <p className="mt-1 text-sm text-slate-200">
                {incident.first_observed}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-500">Last observed</p>
              <p className="mt-1 text-sm text-slate-200">
                {incident.last_observed}
              </p>
            </div>

            <div>
              <p className="text-xs text-slate-500">Problem events</p>
              <p className="mt-1 text-sm text-slate-200">
                {incident.event_count}
              </p>
            </div>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-semibold text-white">
              Detected events
            </h4>

            <div className="space-y-2">
              {incident.events.map((event, index) => (
                <div
                  key={`${event.level}-${event.message}-${index}`}
                  className="flex flex-col gap-2 rounded-lg border border-slate-700 bg-slate-950 p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex items-start gap-3">
                    <span
                      className={`mt-0.5 text-xs font-bold ${
                        event.level === 'ERROR'
                          ? 'text-red-400'
                          : 'text-yellow-400'
                      }`}
                    >
                      {event.level}
                    </span>
                    <p className="text-sm text-slate-300">{event.message}</p>
                  </div>

                  <span className="whitespace-nowrap text-xs text-slate-500">
                    {event.occurrences} occurrence(s)
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-blue-500/20 bg-blue-500/5 p-3">
            <p className="text-xs leading-relaxed text-blue-300">
              Recovery status is based on matching log messages. Independent
              service-health verification is not yet implemented.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}

function Incidents() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)
  const [severityFilter, setSeverityFilter] = useState('ALL')
  const [searchQuery, setSearchQuery] = useState('')
  const [actionLoadingId, setActionLoadingId] = useState(null)
  const [operations, setOperations] = useState(null)
  const [operationsError, setOperationsError] = useState('')
  const [operationsLoading, setOperationsLoading] = useState(true)

  const recommendations = Array.isArray(operations?.recommendations)
    ? operations.recommendations : []
  const recurringPatterns = Array.isArray(operations?.recurring_patterns)
    ? operations.recurring_patterns : []
  const recommendationPagination = useCloudPilotPagination(recommendations, 10)
  const recurringPatternPagination = useCloudPilotPagination(recurringPatterns, 10)

  const loadOperations = useCallback(async () => {
    try {
      const result = await getOperationsIntelligence()
      setOperations(result)
      setOperationsError('')
    } catch (err) {
      setOperationsError(err.message || 'Unable to load operations intelligence')
    } finally {
      setOperationsLoading(false)
    }
  }, [])

  const loadIncidents = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)

    try {
      const result = await getIncidents()
      setData(result)
      setError('')
      setLastUpdated(new Date())
    } catch (err) {
      setError(err.message || 'Unable to load incidents')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  const handleAcknowledge = async (incidentId) => {
    const acknowledgedBy = window.prompt(
      'Enter the engineer name:',
    )

    if (!acknowledgedBy || !acknowledgedBy.trim()) {
      return
    }

    setActionLoadingId(incidentId)
    setError('')

    try {
      await acknowledgeIncident(incidentId, acknowledgedBy.trim())
      await loadIncidents()
    } catch (err) {
      setError(err.message || 'Failed to acknowledge incident')
    } finally {
      setActionLoadingId(null)
    }
  }

  const handleReopen = async (incidentId) => {
    const confirmed = window.confirm(
      `Are you sure you want to reopen ${incidentId}?`,
    )

    if (!confirmed) {
      return
    }

    setActionLoadingId(incidentId)
    setError('')

    try {
      await reopenIncident(incidentId)
      await loadIncidents()
    } catch (err) {
      setError(err.message || 'Failed to reopen incident')
    } finally {
      setActionLoadingId(null)
    }
  }

  useEffect(() => {
    const initialTimeout = setTimeout(loadOperations, 0)
    const operationsInterval = setInterval(loadOperations, 30000)

    return () => {
      clearTimeout(initialTimeout)
      clearInterval(operationsInterval)
    }
  }, [loadOperations])

  useEffect(() => {
    const initialTimeout = setTimeout(() => {
      loadIncidents()
    }, 0)

    const interval = setInterval(() => {
      loadIncidents()
    }, 10000)

    return () => {
      clearTimeout(initialTimeout)
      clearInterval(interval)
    }
  }, [loadIncidents])

  const summary = data?.severity_summary || {}

  const priorityOrder = {
    CRITICAL: 1,
    HIGH: 2,
    MEDIUM: 3,
    LOW: 4,
    INFORMATIONAL: 5,
  }

  const filteredIncidents = (data?.incidents || [])
    .filter((incident) => {
      const matchesSeverity =
        severityFilter === 'ALL' ||
        incident.severity === severityFilter

      const query = searchQuery.toLowerCase()

      const matchesSearch =
        incident.incident_id?.toLowerCase().includes(query) ||
        incident.component?.toLowerCase().includes(query)

      return matchesSeverity && matchesSearch
    })
    .sort(
      (a, b) =>
        (priorityOrder[a.severity] || 99) -
        (priorityOrder[b.severity] || 99),
    )

  if (loading && !data) {
    return <CloudPilotSkeleton variant="list" count={6} />
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-2xl font-bold text-white">
            Incident Management
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Monitor, investigate and track infrastructure incidents.
          </p>
        </div>

        <button
          onClick={() => loadIncidents(true)}
          disabled={refreshing}
          className="cp-button flex items-center justify-center gap-2 disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={refreshing ? 'animate-spin' : ''}
          />
          Refresh
        </button>
      </div>

      {error && (
        <CloudPilotErrorState
          message={error}
          onRetry={() => loadIncidents(true)}
          retrying={refreshing}
        />
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          title="Total Incidents"
          value={data?.total_incidents}
          icon={Activity}
          color="text-blue-400"
        />
        <SummaryCard
          title="Critical"
          value={summary.CRITICAL}
          icon={ShieldAlert}
          color="text-red-400"
        />
        <SummaryCard
          title="High"
          value={summary.HIGH}
          icon={AlertTriangle}
          color="text-orange-400"
        />
        <SummaryCard
          title="Medium"
          value={summary.MEDIUM}
          icon={Server}
          color="text-yellow-400"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="cp-card flex items-center gap-4 p-5">
          <div className="rounded-lg bg-red-500/10 p-3 text-red-400">
            <AlertTriangle size={22} />
          </div>
          <div>
            <p className="text-sm text-slate-400">Investigation required</p>
            <p className="mt-1 text-2xl font-bold text-white">
              {data?.status_summary?.['INVESTIGATION REQUIRED'] ?? 0}
            </p>
          </div>
        </div>

        <div className="cp-card flex items-center gap-4 p-5">
          <div className="rounded-lg bg-green-500/10 p-3 text-green-400">
            <CheckCircle2 size={22} />
          </div>
          <div>
            <p className="text-sm text-slate-400">Recovery observed</p>
            <p className="mt-1 text-2xl font-bold text-white">
              {data?.status_summary?.['RECOVERY OBSERVED'] ?? 0}
            </p>
          </div>
        </div>
      </div>


      <section className="cp-card space-y-5 p-5">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <h3 className="text-lg font-bold text-white">
              AI Operations Intelligence
            </h3>
            <p className="mt-1 text-xs text-slate-400">
              Consolidated incident evidence, operational risk and investigation priorities.
            </p>
          </div>
          <span className="rounded-full border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs font-semibold text-blue-300">
            Evidence-based analysis
          </span>
        </div>

        {operationsLoading && !operations ? (
          <CloudPilotSkeleton variant="cards" count={4} compact />
        ) : operationsError ? (
          <p role="alert" className="text-sm text-rose-400">{operationsError}</p>
        ) : operations ? (
          <>
            <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs text-slate-400">Operational risk</p>
                <p className="mt-2 text-3xl font-bold text-white">
                  {operations.risk.score}<span className="text-sm text-slate-500">/100</span>
                </p>
                <p className="mt-1 text-xs font-semibold text-amber-300">
                  {operations.risk.level}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs text-slate-400">Active incidents</p>
                <p className="mt-2 text-3xl font-bold text-white">
                  {operations.summary.active_incidents}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs text-slate-400">Recurring patterns</p>
                <p className="mt-2 text-3xl font-bold text-white">
                  {operations.summary.recurring_patterns}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <p className="text-xs text-slate-400">Recommendations</p>
                <p className="mt-2 text-3xl font-bold text-white">
                  {operations.summary.recommendations}
                </p>
              </div>
            </div>

            <div className="grid gap-4 xl:grid-cols-2">
              <div className="rounded-xl border border-slate-800 p-4">
                <h4 className="mb-3 font-semibold text-white">Risk contributors</h4>
                <div className="space-y-3">
                  {operations.risk.factors.map((factor) => (
                    <div key={factor.name}>
                      <div className="flex justify-between gap-3 text-xs">
                        <span className="text-slate-300">{factor.name}</span>
                        <span className="font-semibold text-white">+{factor.points}</span>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">{factor.description}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 p-4">
                <h4 className="mb-3 font-semibold text-white">Risk trend and recovery intelligence</h4>
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-lg bg-slate-900 p-3">
                    <p className="text-xs text-slate-500">Risk change</p>
                    <p className={`mt-1 text-xl font-bold ${
                      operations.risk_change > 0
                        ? 'text-red-300'
                        : operations.risk_change < 0
                          ? 'text-green-300'
                          : 'text-slate-200'
                    }`}>
                      {operations.risk_change > 0 ? '+' : ''}{operations.risk_change ?? 0}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {operations.risk_history?.direction || 'UNCHANGED'}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-900 p-3">
                    <p className="text-xs text-slate-500">Recovered incidents</p>
                    <p className="mt-1 text-xl font-bold text-green-300">
                      {operations.recovery_intelligence?.recovered_incidents ?? 0}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {operations.recovery_intelligence?.measurable_recoveries ?? 0} measurable durations
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-900 p-3">
                    <p className="text-xs text-slate-500">Average recovery</p>
                    <p className="mt-1 text-xl font-bold text-white">
                      {operations.recovery_intelligence?.average_recovery_minutes == null
                        ? '—'
                        : `${operations.recovery_intelligence.average_recovery_minutes} min`}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-900 p-3">
                    <p className="text-xs text-slate-500">Risk snapshots</p>
                    <p className="mt-1 text-xl font-bold text-white">
                      {operations.risk_history?.history?.length ?? 0}
                    </p>
                    <p className="text-[11px] text-slate-500">Last 7 days</p>
                  </div>
                </div>
                <p className="mt-3 text-[11px] text-slate-500">
                  {operations.recovery_intelligence?.limitations}
                </p>
              </div>

              <div className="grid gap-4 xl:grid-cols-2">
                <div className="rounded-xl border border-slate-800 p-4">
                  <h4 className="mb-3 font-semibold text-white">
                    Investigation groups
                  </h4>
                  {operations.investigation_groups?.length ? (
                    <div className="space-y-2">
                      {operations.investigation_groups.map((group) => (
                        <div key={group.group_id} className="rounded-lg bg-slate-900 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="text-sm font-semibold text-white">
                              {group.hostname || group.server_id || 'Unmapped server'}
                            </p>
                            <span className="text-xs font-bold text-amber-300">
                              {group.highest_severity}
                            </span>
                          </div>
                          <p className="mt-1 text-xs text-slate-400">
                            {group.incident_count} related incidents · {group.sources.join(', ')}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500">
                            Components: {group.components.join(', ')}
                          </p>
                          <p className="mt-2 text-[11px] text-amber-300/70">
                            Grouped for investigation; not proof of causation.
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">
                      No multi-incident investigation groups detected.
                    </p>
                  )}
                </div>

                <div className="rounded-xl border border-slate-800 p-4">
                  <h4 className="mb-3 font-semibold text-white">
                    Possible duplicate representations
                  </h4>
                  <p className="mb-3 text-xs text-slate-500">
                    {operations.deduplication?.candidate_count ?? 0} cross-source candidates.
                    Original incident records are preserved.
                  </p>
                  {operations.deduplication?.candidates?.length ? (
                    <div className="space-y-2">
                      {operations.deduplication.candidates.slice(0, 5).map((candidate) => (
                        <div key={`${candidate.server_id}-${candidate.fingerprint}`}
                          className="rounded-lg bg-slate-900 p-3">
                          <p className="text-xs font-medium text-slate-200">
                            {candidate.fingerprint}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500">
                            {candidate.hostname || candidate.server_id} · {candidate.sources.join(', ')}
                          </p>
                          <p className="mt-1 text-[11px] text-amber-300">
                            {candidate.incident_count} records · manual verification required
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">
                      No cross-source duplicate candidates detected.
                    </p>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 p-4">
                <h4 className="mb-3 font-semibold text-white">Probable root-cause candidates</h4>
                {operations.probable_causes.length ? (
                  <div className="space-y-3">
                    {operations.probable_causes.slice(0, 5).map((cause, index) => (
                      <div key={`${cause.server_id}-${cause.component}-${index}`}
                        className="rounded-lg bg-slate-900 p-3">
                        <div className="flex justify-between gap-3">
                          <p className="text-sm font-semibold text-white">{cause.component}</p>
                          <span className="text-xs font-bold text-amber-300">{cause.score}/100</span>
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                          {cause.hostname || cause.server_id || 'Server not mapped'}
                          {' · '}{(cause.confidence_label || 'LIMITED_EVIDENCE').replaceAll('_', ' ')}
                        </p>
                        <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-slate-500">
                          {cause.evidence.map((item, itemIndex) => (
                            <li key={itemIndex}>{item}</li>
                          ))}
                        </ul>
                        <p className="mt-2 border-t border-slate-800 pt-2 text-[11px] text-amber-300/80">
                          {cause.interpretation || 'Evidence-based candidate; causation is not confirmed.'}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-slate-500">No active incident evidence to rank.</p>
                )}
              </div>
            </div>

            <div className="grid gap-4 xl:grid-cols-2">
              <div className="rounded-xl border border-slate-800 p-4">
                <h4 className="mb-3 font-semibold text-white">Investigation recommendations</h4>
                {recommendations.length ? (
                  <>
                    <div className="space-y-3">
                    {recommendationPagination.items.map((item, index) => (
                      <div key={`${item.title}-${index}`} className="rounded-lg bg-slate-900 p-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-white">{item.title}</span>
                          <span className="rounded-full bg-amber-500/10 px-2 py-1 text-[10px] font-bold text-amber-300">
                            {item.priority}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-400">{item.reason}</p>
                        <ol className="mt-2 list-decimal space-y-1 pl-4 text-xs text-slate-300">
                          {item.steps.map((step, stepIndex) => (
                            <li key={stepIndex}>{step}</li>
                          ))}
                        </ol>
                      </div>
                    ))}
                    </div>
                    <CloudPilotPagination
                      table={recommendationPagination.table}
                      totalItems={recommendations.length}
                    />
                  </>
                ) : (
                  <p className="text-sm text-slate-500">No recommendations at this time.</p>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 p-4">
                <h4 className="mb-3 font-semibold text-white">Recurring failure patterns · 7 days</h4>
                {recurringPatterns.length ? (
                  <>
                    <div className="space-y-2">
                    {recurringPatternPagination.items.map((item, index) => {
                      const activeCount = item.active_count ?? 0
                      const historicalCount = item.historical_count ?? Math.max(
                        0, (item.recurrence_count ?? item.count ?? 0) - activeCount
                      )
                      const isActive = item.state
                        ? item.state === 'ACTIVE'
                        : activeCount > 0

                      const formatPatternDate = (value) => {
                        if (!value) return 'Not available'
                        const date = new Date(value)
                        return Number.isNaN(date.getTime())
                          ? 'Not available'
                          : date.toLocaleString()
                      }

                      return (
                        <div key={`${item.pattern}-${index}`}
                          className="rounded-lg bg-slate-900 p-3">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <p className="min-w-0 flex-1 text-xs font-medium text-slate-200">
                              {item.pattern}
                            </p>
                            <span className={`rounded-full px-2 py-1 text-[10px] font-bold ${
                              isActive
                                ? 'bg-red-500/10 text-red-300'
                                : 'bg-slate-700/60 text-slate-300'
                            }`}>
                              {isActive ? 'ACTIVE' : 'HISTORICAL'}
                            </span>
                          </div>

                          <div className="mt-3 grid grid-cols-3 gap-2">
                            <div className="rounded-md bg-slate-800/70 p-2">
                              <p className="text-[10px] text-slate-500">Occurrences</p>
                              <p className="mt-1 text-sm font-bold text-white">
                                {item.recurrence_count ?? item.count ?? 0}
                              </p>
                            </div>
                            <div className="rounded-md bg-slate-800/70 p-2">
                              <p className="text-[10px] text-slate-500">Active</p>
                              <p className="mt-1 text-sm font-bold text-red-300">
                                {activeCount}
                              </p>
                            </div>
                            <div className="rounded-md bg-slate-800/70 p-2">
                              <p className="text-[10px] text-slate-500">Historical</p>
                              <p className="mt-1 text-sm font-bold text-slate-300">
                                {historicalCount}
                              </p>
                            </div>
                          </div>

                          <div className="mt-3 grid gap-1 text-[11px] text-slate-500 sm:grid-cols-2">
                            <p>First seen: {formatPatternDate(item.first_seen)}</p>
                            <p>Last seen: {formatPatternDate(item.last_seen || item.latest)}</p>
                          </div>

                          <p className="mt-2 text-[11px] text-slate-500">
                            Sources: {(item.sources || []).join(', ') || 'Unknown'}
                          </p>
                        </div>
                      )
                    })}
                    </div>
                    <CloudPilotPagination
                      table={recurringPatternPagination.table}
                      totalItems={recurringPatterns.length}
                    />
                  </>
                ) : (
                  <p className="text-sm text-slate-500">No repeated patterns detected in the current window.</p>
                )}
              </div>
            </div>

            <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3">
              <p className="text-xs leading-relaxed text-amber-200">
                {operations.limitations.join(' ')}
                {' '}Recommendations are advisory. No remediation is executed automatically.
              </p>
            </div>
          </>
        ) : (
          <p className="text-sm text-slate-500">Operational intelligence is not available.</p>
        )}
      </section>

      <section className="cp-card overflow-hidden">
        <div className="flex flex-col justify-between gap-2 border-b border-slate-800 p-5 sm:flex-row sm:items-center">
          <div>
            <h3 className="font-bold text-white">Detected Incidents</h3>
            <p className="mt-1 text-xs text-slate-500">
              Automatically refreshed every 10 seconds
            </p>
          </div>

          {lastUpdated && (
            <p className="flex items-center gap-2 text-xs text-slate-500">
              <Clock size={13} />
              Updated {lastUpdated.toLocaleTimeString()}
            </p>
          )}
        </div>

        <div className="flex flex-col gap-3 border-b border-slate-800 p-5 md:flex-row">
          <div className="relative flex-1">
            <Search
              size={17}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
            />

            <input
              type="text"
              placeholder="Search by incident ID or component..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2.5 pl-10 pr-4 text-sm text-white outline-none focus:border-blue-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <Filter size={17} className="text-slate-400" />

            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm text-white outline-none focus:border-blue-500"
            >
              <option value="ALL">All Severities</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
              <option value="INFORMATIONAL">Informational</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2 border-b border-slate-800 bg-slate-900/50 px-5 py-3 text-xs font-bold uppercase tracking-wider text-slate-500 md:grid-cols-[1fr_1fr_1.3fr_auto]">
          <span>Incident / Component</span>
          <span>Severity</span>
          <span>Status</span>
          <span>Details</span>
        </div>

        {filteredIncidents.length > 0 ? (
          <Virtuoso
            style={{ height: 'min(68vh, 720px)' }}
            data={filteredIncidents}
            components={{ Scroller: VirtualizedScroller }}
            computeItemKey={(index, incident) =>
              incident.incident_id || index
            }
            increaseViewportBy={{ top: 240, bottom: 480 }}
            itemContent={(_, incident) => (
              <IncidentRow
                incident={incident}
                onAcknowledge={handleAcknowledge}
                onReopen={handleReopen}
                actionLoading={actionLoadingId === incident.incident_id}
              />
            )}
          />
        ) : error ? null : (
          <CloudPilotEmptyState
            variant="filtered"
            title="No matching incidents"
            description="Try changing your search or severity filter."
            compact
          />
        )}
      </section>

      <ServerIncidents />
    </div>
  )
}

export default Incidents
