import CloudPilotErrorState from '../components/CloudPilotErrorState'
import CloudPilotEmptyState from '../components/CloudPilotEmptyState'
import { useCallback, useEffect, useMemo, useState } from 'react'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import {
  Activity,
  Cpu,
  HardDrive,
  MemoryStick,
  Network,
  RefreshCw,
  Server,
  Wifi,
  WifiOff,
} from 'lucide-react'

import {
  getServers,
  getServerAvailabilityIntelligence,
  getServerReliabilityIntelligence,
  getServerPrediction,
  updateServerMetadata,
} from '../services/api'
import ServerPrediction from '../components/ServerPrediction'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return '—'

  if (bytes < 1024) return `${bytes} B`

  const units = ['KB', 'MB', 'GB', 'TB']
  let value = bytes / 1024
  let unit = 0

  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit++
  }

  return `${value.toFixed(2)} ${units[unit]}`
}

function formatLastSeen(timestamp) {
  if (!timestamp) return 'Never'

  return new Date(timestamp).toLocaleString()
}

function MetricBar({ label, value, icon: Icon }) {
  const hasValue =
    value !== null &&
    value !== undefined &&
    Number.isFinite(Number(value))

  const safeValue = hasValue ? Number(value) : 0

  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-sm">
        <span className="flex items-center gap-2 text-slate-400">
          <Icon size={15} />
          {label}
        </span>

        <span className="font-semibold text-white">
          {hasValue ? `${safeValue.toFixed(1)}%` : '—'}
        </span>
      </div>

      <div className="h-2 overflow-hidden rounded-full bg-slate-800">
        {hasValue && (
          <div
            className="h-full rounded-full bg-cyan-500 transition-all"
            style={{ width: `${Math.min(100, safeValue)}%` }}
          />
        )}
      </div>
    </div>
  )
}

function AgentHealthBadge({ health }) {
  const styles = {
    ONLINE: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
    STALE: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
    OFFLINE: 'bg-red-500/10 text-red-400 border-red-500/20',
    UNKNOWN: 'bg-slate-500/10 text-slate-400 border-slate-500/20',
  }

  const status = health || 'UNKNOWN'

  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${
        styles[status] || styles.UNKNOWN
      }`}
    >
      {status}
    </span>
  )
}

function ServerCard({ server, onMetadataSaved, onViewDetails }) {
  const online = server.status === 'ONLINE'

  const [prediction, setPrediction] = useState(null)
  const [predictionLoading, setPredictionLoading] = useState(online)
  const [predictionError, setPredictionError] = useState('')

  const [environment, setEnvironment] = useState(
    server.environment || 'Unassigned',
  )
  const [serverGroup, setServerGroup] = useState(
    server.server_group || 'Default',
  )
  const [savingMetadata, setSavingMetadata] = useState(false)
  const [metadataMessage, setMetadataMessage] = useState('')
  const [metadataError, setMetadataError] = useState('')

  const handleMetadataSave = async () => {
    setSavingMetadata(true)
    setMetadataMessage('')
    setMetadataError('')

    try {
      await updateServerMetadata(server.server_id, {
        environment,
        server_group: serverGroup.trim(),
      })

      setMetadataMessage('Metadata saved successfully.')
      onMetadataSaved()
    } catch (err) {
      setMetadataError(err.message || 'Unable to save metadata.')
    } finally {
      setSavingMetadata(false)
    }
  }

  useEffect(() => {
    let active = true

    if (!online) {
      return () => {
        active = false
      }
    }

    const loadPrediction = async () => {
      try {
        const data = await getServerPrediction(server.server_id)

        if (active) {
          setPrediction(data)
          setPredictionError('')
        }
      } catch (err) {
        if (active) {
          setPredictionError(
            err.message || 'Unable to load server prediction',
          )
        }
      } finally {
        if (active) {
          setPredictionLoading(false)
        }
      }
    }

    loadPrediction()

    const interval = setInterval(loadPrediction, 15000)

    return () => {
      active = false
      clearInterval(interval)
    }
  }, [online, server.server_id])

  return (
    <article className="cp-card p-5">
      <div className="mb-5 flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-blue-500/10 p-3 text-blue-400">
            <Server size={23} />
          </div>

          <div>
            <h3 className="font-semibold text-white">
              {server.hostname}
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              {server.ip_address || 'IP unavailable'}
            </p>
          </div>
        </div>

        <span
          className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
            online
              ? 'bg-emerald-500/10 text-emerald-400'
              : 'bg-red-500/10 text-red-400'
          }`}
        >
          {online ? <Wifi size={13} /> : <WifiOff size={13} />}
          {server.status}
        </span>
        <div className="flex flex-col items-end gap-1">
          <span className="text-[10px] uppercase tracking-wider text-slate-500">
            Agent Health
          </span>
          <AgentHealthBadge health={server.agent_health} />
          <span className="text-[10px] text-slate-500">
            {server.heartbeat_age_seconds !== null &&
            server.heartbeat_age_seconds !== undefined
              ? `${server.heartbeat_age_seconds}s ago`
              : 'No heartbeat data'}
          </span>
        </div>
      </div>

      <p className="mb-5 truncate text-xs text-slate-500" title={server.platform}>
        {server.platform}
      </p>

      <button
        type="button"
        onClick={() => onViewDetails(server.server_id)}
        className="mb-5 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-sm font-semibold text-cyan-400 transition hover:bg-cyan-500/20"
      >
        View Server Details →
      </button>

      <div className="mb-5 rounded-xl border border-slate-800 bg-slate-900/50 p-4">
        <h4 className="mb-3 text-sm font-semibold text-white">
          Infrastructure Metadata
        </h4>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block text-xs text-slate-400">
            Environment
            <select
              value={environment}
              onChange={(event) => setEnvironment(event.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-cyan-500"
            >
              <option value="Unassigned">Unassigned</option>
              <option value="Development">Development</option>
              <option value="Staging">Staging</option>
              <option value="Production">Production</option>
            </select>
          </label>

          <label className="block text-xs text-slate-400">
            Server Group
            <input
              type="text"
              value={serverGroup}
              maxLength={80}
              onChange={(event) => setServerGroup(event.target.value)}
              placeholder="e.g. Web Servers"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-cyan-500"
            />
          </label>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div aria-live="polite" className="text-xs">
            {metadataMessage && (
              <span className="text-emerald-400">{metadataMessage}</span>
            )}
            {metadataError && (
              <span className="text-red-400">{metadataError}</span>
            )}
          </div>

          <button
            type="button"
            onClick={handleMetadataSave}
            disabled={savingMetadata || !serverGroup.trim()}
            className="rounded-lg bg-cyan-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {savingMetadata ? 'Saving...' : 'Save Metadata'}
          </button>
        </div>
      </div>

      {!online && (
        <div className="mb-5 rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          Server is offline. Last known metrics are hidden to avoid showing stale data.
        </div>
      )}

      <div className="space-y-5">
        <MetricBar
          label="CPU Usage"
          value={online ? server.latest_metrics?.cpu_usage : null}
          icon={Cpu}
        />

        <MetricBar
          label="Memory Usage"
          value={online ? server.latest_metrics?.memory_usage : null}
          icon={MemoryStick}
        />

        <MetricBar
          label="Disk Usage"
          value={online ? server.latest_metrics?.disk_usage : null}
          icon={HardDrive}
        />
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-800 pt-4">
        <div>
          <p className="text-xs text-slate-500">Network Sent</p>
          <p className="mt-1 text-sm font-semibold text-white">
            {online
              ? formatBytes(server.latest_metrics?.network_sent_bytes)
              : '—'}
          </p>
        </div>

        <div>
          <p className="text-xs text-slate-500">Network Received</p>
          <p className="mt-1 text-sm font-semibold text-white">
            {online
              ? formatBytes(server.latest_metrics?.network_recv_bytes)
              : '—'}
          </p>
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-4 text-xs text-slate-500">
        <span>Last heartbeat</span>
        <span>{formatLastSeen(server.last_seen)}</span>
      </div>

      <div className="mt-3 text-xs text-slate-500">
        Metrics collected: {server.metric_count}
      </div>

      {online ? (
        <ServerPrediction
          prediction={prediction}
          loading={predictionLoading}
          error={predictionError}
        />
      ) : (
        <div className="mt-5 rounded-xl border border-slate-800 p-4 text-sm text-slate-500">
          Incident prediction is unavailable while this server is offline.
        </div>
      )}
    </article>
  )
}

function Servers({ onViewServer }) {
  const [servers, setServers] = useState([])
  const [availabilityIntel, setAvailabilityIntel] = useState(null)
  const [reliabilityIntel, setReliabilityIntel] = useState(null)
  const [slaTarget, setSlaTarget] = useState(99.9)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [environmentFilter, setEnvironmentFilter] = useState('All')
  const [groupFilter, setGroupFilter] = useState('All')

  const fetchServers = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)

    try {
      const data = await getServers()
      setServers(data.servers || [])
      setError('')

      try {
        const intelligence = await getServerAvailabilityIntelligence()
        setAvailabilityIntel(intelligence)
      } catch {
        setAvailabilityIntel(null)
      }

      try {
        const reliability = await getServerReliabilityIntelligence(slaTarget)
        setReliabilityIntel(reliability)
      } catch {
        setReliabilityIntel(null)
      }
    } catch (err) {
      setError(err.message || 'Unable to load servers')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [slaTarget])

  useEffect(() => {
    const timeout = setTimeout(() => {
      fetchServers()
    }, 0)

    const interval = setInterval(() => {
      fetchServers()
    }, 15000)

    return () => {
      clearTimeout(timeout)
      clearInterval(interval)
    }
  }, [fetchServers])

  const onlineCount = servers.filter(
    (server) => server.status === 'ONLINE',
  ).length

  const offlineCount = servers.length - onlineCount

  const onlineAgentCount = servers.filter(
    (server) => server.agent_health === 'ONLINE',
  ).length

  const staleAgentCount = servers.filter(
    (server) => server.agent_health === 'STALE',
  ).length

  const offlineAgentCount = servers.filter(
    (server) => server.agent_health === 'OFFLINE',
  ).length

  const environments = [
    ...new Set(servers.map((server) => server.environment || 'Unassigned')),
  ].sort()

  const serverGroups = [
    ...new Set(servers.map((server) => server.server_group || 'Default')),
  ].sort()

  const filteredServers = useMemo(() => servers.filter((server) => {
    const matchesEnvironment =
      environmentFilter === 'All' ||
      (server.environment || 'Unassigned') === environmentFilter

    const matchesGroup =
      groupFilter === 'All' ||
      (server.server_group || 'Default') === groupFilter

    return matchesEnvironment && matchesGroup
  }), [servers, environmentFilter, groupFilter])

  const serverPagination = useCloudPilotPagination(filteredServers, 10)


  const stats = [
    {
      label: 'Total Servers',
      value: servers.length,
      icon: Server,
      color: 'text-blue-400',
    },
    {
      label: 'Online Servers',
      value: onlineCount,
      icon: Activity,
      color: 'text-emerald-400',
    },
    {
      label: 'Offline Servers',
      value: offlineCount,
      icon: WifiOff,
      color: 'text-red-400',
    },
    {
      label: 'Online Agents',
      value: onlineAgentCount,
      icon: Wifi,
      color: 'text-emerald-400',
    },
    {
      label: 'Stale Agents',
      value: staleAgentCount,
      icon: Activity,
      color: 'text-amber-400',
    },
    {
      label: 'Offline Agents',
      value: offlineAgentCount,
      icon: WifiOff,
      color: 'text-red-400',
    },
  ]

  if (loading) {
    return <CloudPilotSkeleton variant="table" count={7} />
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">
            Server Monitoring
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Monitor infrastructure health and server performance.
          </p>
        </div>

        <button
          onClick={() => fetchServers(true)}
          disabled={refreshing}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 transition hover:bg-slate-800 disabled:opacity-50"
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
          onRetry={() => fetchServers(true)}
          retrying={refreshing}
        />
      )}

      {staleAgentCount > 0 && (
        <div className="rounded-lg border border-amber-500/20 bg-amber-500/10 p-4 text-sm text-amber-400">
          Warning: {staleAgentCount} agent(s) have delayed heartbeats.
          Check agent connectivity and backend communication.
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {stats.map((stat) => {
          const Icon = stat.icon

          return (
            <div key={stat.label} className="cp-card p-5">
              <div className="flex items-center justify-between">
                <p className="text-sm text-slate-400">{stat.label}</p>
                <Icon size={20} className={stat.color} />
              </div>

              <p className="mt-3 text-3xl font-bold text-white">
                {stat.value}
              </p>
            </div>
          )
        })}
      </div>

      {availabilityIntel && (
        <section className="cp-card space-y-5 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-lg font-semibold text-white">
                Server Availability Intelligence
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Heartbeat health, investigation priorities and recorded recovery history.
              </p>
            </div>
            <span className="rounded-full border border-cyan-500/20 bg-cyan-500/10 px-3 py-1 text-xs text-cyan-300">
              Read-only intelligence
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[
              ['Online', availabilityIntel.summary.online, 'text-emerald-400'],
              ['Stale', availabilityIntel.summary.stale, 'text-amber-400'],
              ['Offline', availabilityIntel.summary.offline, 'text-rose-400'],
              ['Unknown', availabilityIntel.summary.unknown, 'text-slate-400'],
            ].map(([label, value, tone]) => (
              <div key={label} className="rounded-lg bg-slate-900 p-3">
                <p className="text-xs text-slate-500">{label}</p>
                <p className={`mt-1 text-2xl font-bold ${tone}`}>{value}</p>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-800 p-3">
              <p className="text-xs text-slate-500">Active outages</p>
              <p className="mt-1 text-xl font-bold text-white">
                {availabilityIntel.summary.active_outages}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 p-3">
              <p className="text-xs text-slate-500">Investigation required</p>
              <p className="mt-1 text-xl font-bold text-white">
                {availabilityIntel.summary.servers_requiring_investigation}
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 p-3">
              <p className="text-xs text-slate-500">Recorded recoveries</p>
              <p className="mt-1 text-xl font-bold text-white">
                {availabilityIntel.recovery_intelligence.recovered_outages}
              </p>
            </div>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-semibold text-white">
              Investigation priorities
            </h4>
            {availabilityIntel.servers.length ? (
              <div className="space-y-2">
                {availabilityIntel.servers.map((item) => (
                  <div key={item.server_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-200">
                        {item.hostname || item.server_id}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {item.availability_classification}
                        {' · '}
                        {item.heartbeat_age_seconds == null
                          ? 'Heartbeat age unavailable'
                          : `${item.heartbeat_age_seconds}s since heartbeat`}
                        {' · '}
                        {item.historical_availability_incidents} recorded availability incidents
                      </p>
                      {item.active_outage_started_at && (
                        <p className="mt-1 text-xs text-rose-300">
                          Outage recorded since {new Date(item.active_outage_started_at).toLocaleString()}
                          {item.active_outage_duration_seconds != null
                            ? ` · ${Math.floor(item.active_outage_duration_seconds / 60)} minutes elapsed`
                            : ''}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-slate-400">
                        Priority {item.investigation_priority}/100
                      </span>
                      <span className={`rounded-full border px-2 py-1 text-[10px] font-bold ${
                        item.priority_level === 'CRITICAL'
                          ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                          : item.priority_level === 'HIGH'
                            ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                            : item.priority_level === 'REVIEW'
                              ? 'border-slate-600 bg-slate-800 text-slate-300'
                              : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                      }`}>
                        {item.priority_level}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500">No registered servers.</p>
            )}
          </div>

          <div className="rounded-lg border border-slate-800 p-4">
            <h4 className="text-sm font-semibold text-white">Recovery intelligence</h4>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
              {[
                ['Measurable recoveries', availabilityIntel.recovery_intelligence.measurable_recoveries],
                ['Average recovery', availabilityIntel.recovery_intelligence.average_recovery_seconds == null
                  ? '—'
                  : `${Math.round(availabilityIntel.recovery_intelligence.average_recovery_seconds / 60)} min`],
                ['Median recovery', availabilityIntel.recovery_intelligence.median_recovery_seconds == null
                  ? '—'
                  : `${Math.round(availabilityIntel.recovery_intelligence.median_recovery_seconds / 60)} min`],
              ].map(([label, value]) => (
                <div key={label}>
                  <p className="text-xs text-slate-500">{label}</p>
                  <p className="mt-1 text-lg font-semibold text-white">{value}</p>
                </div>
              ))}
            </div>
            <p className="mt-3 text-[11px] text-slate-500">
              Recovery durations use recorded availability incident start and resolution timestamps.
              They are not independent proof of continuous availability.
            </p>
          </div>
        </section>
      )}

      {reliabilityIntel && (
        <section className="cp-card space-y-5 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-lg font-semibold text-white">
                Server Reliability & SLA Intelligence
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Incident-derived availability estimates, recovery metrics and reliability ranking.
              </p>
            </div>
            <label className="text-xs text-slate-400">
              SLA target
              <select
                value={slaTarget}
                onChange={(event) => setSlaTarget(Number(event.target.value))}
                className="ml-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
              >
                <option value={99}>99%</option>
                <option value={99.5}>99.5%</option>
                <option value={99.9}>99.9%</option>
                <option value={99.95}>99.95%</option>
                <option value={99.99}>99.99%</option>
              </select>
            </label>
          </div>

          <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3">
            <p className="text-sm font-semibold text-amber-300">
              SLA compliance: NOT VERIFIABLE
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Continuous heartbeat coverage history is not retained yet.
              Percentages below are estimates from recorded availability incidents,
              not certified uptime or contractual SLA results.
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[620px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-xs text-slate-500">
                  <th className="px-3 py-3">Server</th>
                  <th className="px-3 py-3">7 days</th>
                  <th className="px-3 py-3">30 days</th>
                  <th className="px-3 py-3">90 days</th>
                  <th className="px-3 py-3">Recorded outages</th>
                </tr>
              </thead>
              <tbody>
                {reliabilityIntel.servers.map((item) => (
                  <tr key={item.server_id} className="border-b border-slate-900">
                    <td className="px-3 py-3 font-medium text-slate-200">
                      {item.hostname || item.server_id}
                    </td>
                    {['7d', '30d', '90d'].map((window) => {
                      const value = item.availability_windows[window].recorded_availability_percent
                      return (
                        <td key={window} className="px-3 py-3 text-slate-300">
                          {value == null ? '—' : `${value.toFixed(3)}%`}
                        </td>
                      )
                    })}
                    <td className="px-3 py-3 text-slate-300">
                      {item.recorded_outage_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-semibold text-white">
              Reliability ranking · 30-day incident-derived estimate
            </h4>
            <div className="space-y-2">
              {reliabilityIntel.reliability_ranking.map((item, index) => {
                const metrics = item.availability_windows['30d']
                const availability = metrics.recorded_availability_percent
                return (
                  <div key={item.server_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 p-3">
                    <div>
                      <p className="text-sm font-medium text-slate-200">
                        #{index + 1} {item.hostname || item.server_id}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {item.recorded_outage_count} recorded outages
                        {' · '}
                        {item.recovered_outage_count} recovered
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-lg font-semibold text-white">
                        {availability == null ? 'Insufficient history' : `${availability.toFixed(3)}%`}
                      </p>
                      <p className="text-[10px] text-amber-300">
                        Estimate · SLA not verified
                      </p>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[
              ['Recorded outages', reliabilityIntel.summary.recorded_availability_incidents],
              ['Servers with 30-day estimates', reliabilityIntel.summary.servers_with_30d_estimate],
              ['SLA-verifiable servers', reliabilityIntel.summary.sla_verifiable_servers],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-slate-800 p-3">
                <p className="text-xs text-slate-500">{label}</p>
                <p className="mt-1 text-xl font-semibold text-white">{value}</p>
              </div>
            ))}
          </div>

          <div>
            <h4 className="mb-3 text-sm font-semibold text-white">
              Recovery metrics
            </h4>
            <div className="space-y-2">
              {reliabilityIntel.servers.map((item) => (
                <div key={item.server_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-950/60 p-3">
                  <span className="text-sm text-slate-300">
                    {item.hostname || item.server_id}
                  </span>
                  <span className="text-xs text-slate-400">
                    MTTR: {item.average_recovery_seconds == null
                      ? 'Insufficient recovery data'
                      : `${(item.average_recovery_seconds / 60).toFixed(1)} min`}
                    {' · '}
                    MTBF estimate: {item.availability_windows['30d'].mtbf_seconds == null
                      ? 'Insufficient outage data'
                      : `${(item.availability_windows['30d'].mtbf_seconds / 3600).toFixed(1)} hrs`}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-semibold text-white">
              Availability incident timeline
            </h4>
            {reliabilityIntel.outage_timeline.length ? (
              <div className="space-y-2">
                {reliabilityIntel.outage_timeline.slice(0, 10).map((event) => (
                  <div key={event.incident_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 p-3">
                    <div>
                      <p className="text-sm text-slate-200">
                        {event.hostname || event.server_id}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {event.started_at ? new Date(event.started_at).toLocaleString() : 'Unknown start'}
                      </p>
                    </div>
                    <span className={`rounded-full px-2 py-1 text-[10px] font-bold ${
                      event.status === 'ACTIVE'
                        ? 'bg-rose-500/10 text-rose-300'
                        : 'bg-emerald-500/10 text-emerald-300'
                    }`}>
                      {event.status}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500">No availability incidents recorded.</p>
            )}
          </div>

          <p className="text-[11px] leading-relaxed text-slate-500">
            MTTR uses recorded incident start-to-recovery duration. MTBF is an
            approximation using registered observation time and recorded outage
            starts. Missing heartbeat periods are not automatically counted as
            confirmed downtime. The selected SLA target is used for comparison
            only; compliance remains unverified.
          </p>
        </section>
      )}

      <div className="cp-card grid grid-cols-1 gap-4 p-4 sm:grid-cols-2">
        <label className="block text-sm text-slate-400">
          Filter by Environment
          <select
            value={environmentFilter}
            onChange={(event) => setEnvironmentFilter(event.target.value)}
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-cyan-500"
          >
            <option value="All">All Environments</option>
            {environments.map((environment) => (
              <option key={environment} value={environment}>
                {environment}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm text-slate-400">
          Filter by Server Group
          <select
            value={groupFilter}
            onChange={(event) => setGroupFilter(event.target.value)}
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-cyan-500"
          >
            <option value="All">All Server Groups</option>
            {serverGroups.map((group) => (
              <option key={group} value={group}>
                {group}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex items-center gap-2">
        <Network size={18} className="text-cyan-400" />
        <h3 className="font-semibold text-white">
          Registered Infrastructure
        </h3>
        <span className="rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-400">
          {servers.length}
        </span>
      </div>

      {servers.length === 0 ? (
        error ? null : (
          <CloudPilotEmptyState
            variant="first-run"
            title="No servers registered"
            description="Start a CloudPilot AI agent to register your first server."
          />
        )
      ) : (
        <>
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            {serverPagination.items.map((server) => (
              <ServerCard
                key={server.server_id}
                server={server}
                onMetadataSaved={() => fetchServers()}
                onViewDetails={onViewServer}
              />
            ))}
          </div>
          <CloudPilotPagination
            table={serverPagination.table}
            totalItems={filteredServers.length}
          />
        </>
      )}
    </div>
  )
}

export default Servers

