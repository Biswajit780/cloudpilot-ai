

import { useCallback, useEffect, useMemo, useState } from 'react'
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
  analyzeServerIncident,
} from '../services/api'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from './CloudPilotPagination'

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
  onAnalyze,
  actionLoading,
  analysisLoading,
  analysisResult,
  analysisError,
}) {
  const recovered = incident.status === 'RECOVERED'
  const networkDiagnosticAssessment =
    analysisResult?.evidence?.network_diagnostic_assessment

  const diagnosticStatusStyles = {
    HEALTHY: 'border-green-500/30 bg-green-500/10 text-green-400',
    UNHEALTHY: 'border-red-500/30 bg-red-500/10 text-red-400',
    INSUFFICIENT_DATA: 'border-yellow-500/30 bg-yellow-500/10 text-yellow-400',
  }

  const diagnosticDetails = networkDiagnosticAssessment
    ? [
        ['Observed Status', networkDiagnosticAssessment.observed_status],
        ['Gateway Address', networkDiagnosticAssessment.gateway],
        ['Threshold', networkDiagnosticAssessment.threshold_value],
        [
          'Packet Loss',
          networkDiagnosticAssessment.diagnostic_type === 'packet_loss'
            && networkDiagnosticAssessment.latest_value != null
            ? `${networkDiagnosticAssessment.latest_value}%`
            : null,
        ],
        [
          'Gateway Latency',
          networkDiagnosticAssessment.diagnostic_type === 'latency'
            && networkDiagnosticAssessment.latest_value != null
            ? `${networkDiagnosticAssessment.latest_value} ms`
            : null,
        ],
        [
          'DNS Resolution Time',
          networkDiagnosticAssessment.diagnostic_type === 'dns'
            && networkDiagnosticAssessment.latest_value != null
            ? `${networkDiagnosticAssessment.latest_value} ms`
            : null,
        ],
        ['DNS Hostname', networkDiagnosticAssessment.dns_hostname],
        [
          'Resolved Addresses',
          Array.isArray(networkDiagnosticAssessment.dns_resolved_addresses)
            ? networkDiagnosticAssessment.dns_resolved_addresses.join(', ')
            : networkDiagnosticAssessment.dns_resolved_addresses,
        ],
        ['First Sample', networkDiagnosticAssessment.first_sample_at],
        ['Latest Sample', networkDiagnosticAssessment.latest_sample_at],
        ['Incident Samples', networkDiagnosticAssessment.sample_count],
        ['Context Samples', networkDiagnosticAssessment.context_sample_count],
      ].filter(([, value]) => value !== null && value !== undefined && value !== '')
    : []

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

          {analysisError && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-400">
              {analysisError}
            </div>
          )}

          {analysisResult && (
            <div className="space-y-4 rounded-xl border border-purple-500/30 bg-slate-900/70 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h5 className="font-bold text-white">
                  Root Cause Analysis
                </h5>
                <span className="rounded-full border border-green-500/30 bg-green-500/10 px-3 py-1 text-xs font-semibold text-green-400">
                  {analysisResult.root_cause_analysis?.status || 'COMPLETED'}
                </span>
              </div>

              <p className="text-xs text-slate-500">
                Analysis engine: {analysisResult.root_cause_analysis?.model || 'Unknown'}
              </p>

              {analysisResult.evidence?.network_assessment?.status === 'analyzed' && (
                <div>
                  <h6 className="mb-3 text-sm font-semibold text-sky-400">
                    Network Traffic Evidence
                  </h6>

                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {[
                      ['Interface', analysisResult.evidence.network_assessment.interface],
                      ['Direction', analysisResult.evidence.network_assessment.direction],
                      ['Historical Baseline', `${analysisResult.evidence.network_assessment.historical_baseline_mbps} Mbps`],
                      ['Peak Traffic', `${analysisResult.evidence.network_assessment.peak_incident_mbps} Mbps`],
                      ['Latest Traffic', `${analysisResult.evidence.network_assessment.incident_current_value_mbps} Mbps`],
                      ['Threshold', `${analysisResult.evidence.network_assessment.incident_threshold_mbps} Mbps`],
                      ['Deviation', `${analysisResult.evidence.network_assessment.deviation_multiplier}x`],
                      ['Deviation %', `${analysisResult.evidence.network_assessment.deviation_percentage}%`],
                      ['Samples', `${analysisResult.evidence.network_assessment.baseline_samples} baseline / ${analysisResult.evidence.network_assessment.incident_samples} incident`],
                    ].map(([label, value]) => (
                      <div key={label} className="rounded-lg bg-slate-800/70 p-3">
                        <p className="text-xs text-slate-500">{label}</p>
                        <p className="mt-1 break-words text-sm font-semibold text-slate-200">
                          {value ?? '—'}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {networkDiagnosticAssessment && (
                <div className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h6 className="text-sm font-semibold text-cyan-300">
                      Network Diagnostic Evidence
                    </h6>

                    <span
                      className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                        diagnosticStatusStyles[networkDiagnosticAssessment.status]
                        || diagnosticStatusStyles.INSUFFICIENT_DATA
                      }`}
                    >
                      {networkDiagnosticAssessment.status}
                    </span>
                  </div>

                  <div className="mb-3 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-slate-800 px-3 py-2 text-slate-300">
                      Evidence: {networkDiagnosticAssessment.sample_context || 'UNKNOWN'}
                    </span>
                    <span className="rounded-md bg-slate-800 px-3 py-2 text-slate-300">
                      Type: {networkDiagnosticAssessment.diagnostic_type || 'Network'}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {diagnosticDetails.map(([label, value]) => (
                      <div key={label} className="min-w-0 rounded-lg bg-slate-800/70 p-3">
                        <p className="text-xs text-slate-500">{label}</p>
                        <p className="mt-1 break-words text-sm font-semibold text-slate-200">
                          {value}
                        </p>
                      </div>
                    ))}
                  </div>

                  {networkDiagnosticAssessment.finding && (
                    <div className="mt-3 rounded-lg bg-slate-800/70 p-3">
                      <p className="text-xs font-semibold text-slate-300">
                        Diagnostic Finding
                      </p>
                      <p className="mt-1 text-sm text-slate-400">
                        {networkDiagnosticAssessment.finding}
                      </p>
                    </div>
                  )}

                  {networkDiagnosticAssessment.evidence_limitations?.length > 0 && (
                    <div className="mt-3 rounded-lg border border-yellow-500/20 bg-yellow-500/5 p-3">
                      <p className="mb-2 text-xs font-semibold text-yellow-300">
                        Evidence Limitations
                      </p>
                      {networkDiagnosticAssessment.evidence_limitations.map((limitation, index) => (
                        <p key={index} className="text-xs leading-5 text-yellow-200/80">
                          • {limitation}
                        </p>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div>
                <h6 className="mb-2 text-sm font-semibold text-sky-400">
                  Analysis Report
                </h6>
                <pre className="whitespace-pre-wrap break-words rounded-lg bg-slate-950/70 p-4 font-sans text-xs leading-6 text-slate-300">
                  {analysisResult.root_cause_analysis?.analysis || 'No analysis report returned.'}
                </pre>
              </div>
            </div>
          )}

          <p className="break-all text-xs text-slate-600">
            Incident ID: {incident.incident_id}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => onAnalyze(incident.incident_id)}
            disabled={analysisLoading}
            className="rounded-lg border border-purple-500/30 bg-purple-500/10 px-4 py-2 text-xs font-semibold text-purple-400 transition hover:bg-purple-500/20 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {analysisLoading ? 'Analyzing...' : 'Analyze Incident'}
          </button>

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
  const [analysisByIncident, setAnalysisByIncident] = useState({})
  const [analysisLoadingId, setAnalysisLoadingId] = useState(null)
  const [analysisError, setAnalysisError] = useState('')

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

  const handleAnalyzeIncident = async (incidentId) => {
    setAnalysisLoadingId(incidentId)
    setAnalysisError('')

    try {
      const result = await analyzeServerIncident(incidentId)

      setAnalysisByIncident((current) => ({
        ...current,
        [incidentId]: result,
      }))
    } catch (err) {
      setAnalysisError(err.message || 'Failed to analyze incident')
    } finally {
      setAnalysisLoadingId(null)
    }
  }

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

  const incidents = useMemo(() => data?.incidents || [], [data])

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

  const filteredIncidents = useMemo(() => incidents.filter((incident) => {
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
  }), [incidents, filters])

  const incidentPagination = useCloudPilotPagination(filteredIncidents, 10)

  const correlationItems = useMemo(
    () => correlationData?.correlations || [],
    [correlationData],
  )
  const correlationPagination = useCloudPilotPagination(correlationItems, 10)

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

        {correlationData?.network_summary && (
          <div className="mb-4 rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h5 className="font-semibold text-cyan-300">
                Network Correlation Summary
              </h5>
              <span className="rounded-full bg-cyan-500/10 px-3 py-1 text-xs font-bold text-cyan-300">
                Network Analysis
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-lg bg-slate-900/70 p-3">
                <p className="text-xs text-slate-500">Network Correlations</p>
                <p className="mt-1 text-2xl font-bold text-white">
                  {correlationData.network_summary.total_network_correlations ?? 0}
                </p>
              </div>

              <div className="rounded-lg bg-slate-900/70 p-3">
                <p className="text-xs text-slate-500">Affected Servers</p>
                <p className="mt-1 text-2xl font-bold text-white">
                  {correlationData.network_summary.affected_server_count ?? 0}
                </p>
              </div>

              <div className="col-span-2 rounded-lg bg-slate-900/70 p-3 sm:col-span-1">
                <p className="text-xs text-slate-500">Detected Rules</p>
                <p className="mt-2 text-sm font-semibold text-cyan-300">
                  {correlationData.network_summary.rules_detected?.length ?? 0}
                </p>
              </div>
            </div>

            {correlationData.network_summary.rules_detected?.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {correlationData.network_summary.rules_detected.map((rule) => (
                  <span
                    key={rule}
                    className="rounded-full border border-cyan-500/20 bg-cyan-500/10 px-3 py-1 text-xs text-cyan-200"
                  >
                    {rule.replaceAll('_', ' ')}
                  </span>
                ))}
              </div>
            )}

            <p className="mt-3 text-xs text-slate-400">
              {correlationData.network_summary.notice}
            </p>
          </div>
        )}

        {correlationItems.length > 0 ? (
          <>
            <div className="space-y-3">
              {correlationPagination.items.map((correlation) => (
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

                {correlation.category === 'NETWORK' && (
                  <div className="mt-3 rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3">
                    <p className="mb-2 text-xs font-semibold text-cyan-300">
                      Network Telemetry Evidence
                    </p>

                    {(correlation.network_evidence || []).map((item) => (
                      <div
                        key={item.incident_id}
                        className="mb-2 rounded-lg bg-slate-900/70 p-3 last:mb-0"
                      >
                        <p className="text-sm font-medium text-white">
                          {item.component}
                        </p>
                        <p className="mt-1 text-xs text-slate-400">
                          Severity: {item.severity || 'Unknown'}
                          {' · '}Current: {item.current_value ?? '—'}
                          {' · '}Threshold: {item.threshold_value ?? '—'}
                        </p>

                        {item.traffic_sample && (
                          <p className="mt-2 text-xs text-cyan-200">
                            {item.traffic_sample.direction} on{' '}
                            {item.traffic_sample.interface}: {' '}
                            {item.traffic_sample.observed_mbps} Mbps
                          </p>
                        )}

                        {item.diagnostic_sample && (
                          <p className="mt-1 text-xs text-slate-400">
                            Gateway: {item.diagnostic_sample.gateway_status || 'Unknown'}
                            {' · '}DNS: {item.diagnostic_sample.dns_status || 'Unknown'}
                            {' · '}Packet loss: {item.diagnostic_sample.gateway_packet_loss_percent ?? '—'}%
                            {' · '}Latency: {item.diagnostic_sample.gateway_latency_ms ?? '—'} ms
                          </p>
                        )}
                      </div>
                    ))}

                    {correlation.investigation_summary && (
                      <p className="mt-2 text-xs text-cyan-200">
                        {correlation.investigation_summary}
                      </p>
                    )}
                  </div>
                )}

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

            <CloudPilotPagination
              table={correlationPagination.table}
              totalItems={correlationItems.length}
            />
          </>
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
        <>
          {incidentPagination.items.map((incident) => (
          <ServerIncidentCard
            key={incident.incident_id}
            incident={incident}
            onAcknowledge={handleAcknowledge}
            onReopen={handleReopen}
            onAnalyze={handleAnalyzeIncident}
            actionLoading={actionLoadingId === incident.incident_id}
            analysisLoading={analysisLoadingId === incident.incident_id}
            analysisResult={analysisByIncident[incident.incident_id]}
            analysisError={
              analysisError && analysisLoadingId === null
                ? analysisError
                : ''
            }
          />
          ))}
          <CloudPilotPagination
            table={incidentPagination.table}
            totalItems={filteredIncidents.length}
          />
        </>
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
