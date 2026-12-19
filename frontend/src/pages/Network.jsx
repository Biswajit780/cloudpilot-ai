import NetworkTopology from '../components/NetworkTopology'
import NetworkTraffic from '../components/NetworkTraffic'
import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Globe,
  Network as NetworkIcon,
  RefreshCw,
  Server,
  ShieldAlert,
  Wifi,
  WifiOff,
} from 'lucide-react'

import {
  getServers,
  getServerNetworkDiagnostics,
  getServerNetworkTraffic,
  getServerIncidents,
} from '../services/api'

const REFRESH_INTERVAL = 15000
const DIAGNOSTIC_MAX_AGE_SECONDS = 180

function formatTime(timestamp) {
  if (!timestamp) return 'Never'
  return new Date(timestamp).toLocaleString()
}

function getNetworkStatus(server, diagnostic) {
  if (server.status !== 'ONLINE') return 'OFFLINE'
  if (!diagnostic) return 'NO DATA'

  const age = (Date.now() - new Date(diagnostic.checked_at).getTime()) / 1000

  if (!Number.isFinite(age) || age > DIAGNOSTIC_MAX_AGE_SECONDS) {
    return 'NO DATA'
  }

  if (
    diagnostic.gateway_status !== 'HEALTHY' ||
    diagnostic.dns_status !== 'HEALTHY' ||
    Number(diagnostic.gateway_packet_loss_percent) >= 20 ||
    Number(diagnostic.gateway_latency_ms) >= 100
  ) {
    return 'DEGRADED'
  }

  return 'HEALTHY'
}

function StatusBadge({ status }) {
  const styles = {
    HEALTHY: 'bg-emerald-500/10 text-emerald-400',
    DEGRADED: 'bg-amber-500/10 text-amber-400',
    OFFLINE: 'bg-red-500/10 text-red-400',
    'NO DATA': 'bg-slate-500/10 text-slate-400',
  }

  return (
    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${styles[status] || styles['NO DATA']}`}>
      {status}
    </span>
  )
}

function OverviewCard({ title, value, subtitle, icon: Icon, color }) {
  return (
    <article className="cp-card">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-slate-400">{title}</p>
          <h3 className="mt-3 text-3xl font-bold text-white">{value}</h3>
          <p className="mt-2 text-xs text-slate-500">{subtitle}</p>
        </div>

        <div className={`rounded-xl bg-slate-800/80 p-3 ${color}`}>
          <Icon size={24} />
        </div>
      </div>
    </article>
  )
}

function Network() {
  const [servers, setServers] = useState([])
  const [diagnostics, setDiagnostics] = useState({})
  const [traffic, setTraffic] = useState({})
  const [incidents, setIncidents] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const fetchNetworkData = useCallback(async () => {
    setRefreshing(true)

    try {
      const [serverData, incidentData] = await Promise.all([
        getServers(),
        getServerIncidents(),
      ])

      const serverList = serverData.servers || []
      setServers(serverList)

      const diagnosticResults = await Promise.allSettled(
        serverList.map(async (server) => {
          const result = await getServerNetworkDiagnostics(server.server_id, 100)
          return {
            serverId: server.server_id,
            diagnostic: result.diagnostics?.[result.diagnostics.length - 1] || null,
          }
        }),
      )

      const diagnosticMap = {}

      diagnosticResults.forEach((result) => {
        if (result.status === 'fulfilled') {
          diagnosticMap[result.value.serverId] = result.value.diagnostic
        }
      })

      setDiagnostics(diagnosticMap)

      const trafficResults = await Promise.allSettled(
        serverList.map(async (server) => {
          const result = await getServerNetworkTraffic(server.server_id, 100)
          return {
            serverId: server.server_id,
            records: result.traffic || [],
          }
        }),
      )

      const trafficMap = {}

      trafficResults.forEach((result) => {
        if (result.status === 'fulfilled') {
          trafficMap[result.value.serverId] = result.value.records
        }
      })

      setTraffic(trafficMap)
      setIncidents(incidentData.incidents || [])
      setError('')
      setLastUpdated(new Date())
    } catch (err) {
      setError(err.message || 'Unable to load network monitoring data.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    let timeoutId

    const poll = async () => {
      if (cancelled || document.hidden) return

      await fetchNetworkData()

      if (!cancelled && !document.hidden) {
        timeoutId = setTimeout(poll, REFRESH_INTERVAL)
      }
    }

    const handleVisibility = () => {
      clearTimeout(timeoutId)

      if (!document.hidden) {
        poll()
      }
    }

    poll()

    document.addEventListener('visibilitychange', handleVisibility)

    return () => {
      cancelled = true
      clearTimeout(timeoutId)
      document.removeEventListener('visibilitychange', handleVisibility)
    }
  }, [fetchNetworkData])

  const networkServers = servers.map((server) => ({
    ...server,
    diagnostic: diagnostics[server.server_id] || null,
    networkStatus: getNetworkStatus(
      server,
      diagnostics[server.server_id],
    ),
  }))

  const healthy = networkServers.filter(
    (server) => server.networkStatus === 'HEALTHY',
  ).length

  const degraded = networkServers.filter(
    (server) => server.networkStatus === 'DEGRADED',
  ).length

  const offline = networkServers.filter(
    (server) => server.networkStatus === 'OFFLINE',
  ).length

  const activeIncidents = incidents.filter(
    (incident) => incident.status === 'ACTIVE',
  )

  const networkIncidents = incidents.filter((incident) =>
    incident.component?.toLowerCase().includes('network'),
  )

  const latestDiagnostics = networkServers
    .map((server) => server.diagnostic)
    .filter(Boolean)

  const averageLatency = latestDiagnostics.length
    ? latestDiagnostics.reduce(
        (total, item) => total + Number(item.gateway_latency_ms || 0),
        0,
      ) / latestDiagnostics.length
    : null

  const averagePacketLoss = latestDiagnostics.length
    ? latestDiagnostics.reduce(
        (total, item) => total + Number(item.gateway_packet_loss_percent || 0),
        0,
      ) / latestDiagnostics.length
    : null

  return (
    <div className="space-y-7">
      <section className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <NetworkIcon className="text-cyan-400" size={27} />
            <h2 className="text-2xl font-bold text-white">
              Network Operations Center
            </h2>
          </div>

          <p className="mt-2 text-sm text-slate-400">
            Centralized network health and connectivity monitoring.
          </p>
        </div>

        <div className="flex items-center gap-4">
          <span className="text-xs text-slate-500">
            {refreshing ? 'Refreshing...' : 'Auto-refresh: 15s'}
          </span>

          <button
            onClick={fetchNetworkData}
            disabled={refreshing}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw
              size={15}
              className={refreshing ? 'animate-spin' : ''}
            />
            Refresh
          </button>
        </div>
      </section>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="cp-card flex min-h-64 items-center justify-center text-slate-400">
          <RefreshCw className="mr-3 animate-spin" size={20} />
          Loading network monitoring data...
        </div>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <OverviewCard
              title="Monitored Servers"
              value={servers.length}
              subtitle={`${healthy} healthy network connections`}
              icon={Server}
              color="text-blue-400"
            />

            <OverviewCard
              title="Healthy Networks"
              value={healthy}
              subtitle="Recent successful diagnostics"
              icon={CheckCircle2}
              color="text-emerald-400"
            />

            <OverviewCard
              title="Degraded Networks"
              value={degraded}
              subtitle={`${offline} servers offline`}
              icon={AlertTriangle}
              color="text-amber-400"
            />

            <OverviewCard
              title="Active Incidents"
              value={activeIncidents.length}
              subtitle={`${networkIncidents.filter((item) => item.status === 'ACTIVE').length} network-related incidents`}
              icon={ShieldAlert}
              color="text-red-400"
            />
          </section>

          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <OverviewCard
              title="Average Gateway Latency"
              value={averageLatency === null ? '—' : `${averageLatency.toFixed(2)} ms`}
              subtitle="Across available diagnostics"
              icon={Activity}
              color="text-cyan-400"
            />

            <OverviewCard
              title="Average Packet Loss"
              value={averagePacketLoss === null ? '—' : `${averagePacketLoss.toFixed(2)}%`}
              subtitle="Across available diagnostics"
              icon={Wifi}
              color="text-blue-400"
            />

            <OverviewCard
              title="DNS Healthy"
              value={`${latestDiagnostics.filter((item) => item.dns_status === 'HEALTHY').length}/${latestDiagnostics.length}`}
              subtitle="Servers with recent diagnostics"
              icon={Globe}
              color="text-emerald-400"
            />

            <OverviewCard
              title="Offline Servers"
              value={offline}
              subtitle="Awaiting heartbeat recovery"
              icon={WifiOff}
              color="text-red-400"
            />
          </section>

          <NetworkTopology servers={networkServers} />

          <NetworkTraffic servers={servers} traffic={traffic} incidents={incidents} />

          <section className="cp-card">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-lg font-bold text-white">
                  Server Network Health
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  Gateway, latency, packet loss and DNS diagnostics.
                </p>
              </div>

              <span className="text-xs text-slate-500">
                {servers.length} servers monitored
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[850px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-700 text-xs text-slate-500">
                    <th className="px-3 py-3">SERVER</th>
                    <th className="px-3 py-3">STATUS</th>
                    <th className="px-3 py-3">GATEWAY</th>
                    <th className="px-3 py-3">LATENCY</th>
                    <th className="px-3 py-3">PACKET LOSS</th>
                    <th className="px-3 py-3">DNS</th>
                    <th className="px-3 py-3">LAST CHECK</th>
                  </tr>
                </thead>

                <tbody>
                  {networkServers.map((server) => {
                    const diagnostic = server.diagnostic

                    return (
                      <tr
                        key={server.server_id}
                        className="border-b border-slate-800 last:border-0"
                      >
                        <td className="px-3 py-4">
                          <p className="font-semibold text-white">
                            {server.hostname}
                          </p>
                          <p className="mt-1 text-xs text-slate-500">
                            {server.ip_address || 'IP unavailable'}
                          </p>
                        </td>

                        <td className="px-3 py-4">
                          <StatusBadge status={server.networkStatus} />
                        </td>

                        <td className="px-3 py-4 text-slate-300">
                          {diagnostic?.gateway || '—'}
                        </td>

                        <td className="px-3 py-4 text-slate-300">
                          {diagnostic?.gateway_latency_ms != null
                            ? `${Number(diagnostic.gateway_latency_ms).toFixed(2)} ms`
                            : '—'}
                        </td>

                        <td className="px-3 py-4 text-slate-300">
                          {diagnostic?.gateway_packet_loss_percent != null
                            ? `${Number(diagnostic.gateway_packet_loss_percent).toFixed(2)}%`
                            : '—'}
                        </td>

                        <td className="px-3 py-4">
                          {diagnostic ? (
                            <span className={diagnostic.dns_status === 'HEALTHY' ? 'text-emerald-400' : 'text-red-400'}>
                              {diagnostic.dns_status}
                            </span>
                          ) : (
                            <span className="text-slate-500">NO DATA</span>
                          )}
                        </td>

                        <td className="px-3 py-4 text-xs text-slate-500">
                          {diagnostic ? formatTime(diagnostic.checked_at) : 'No diagnostics'}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="cp-card">
            <div className="mb-5 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-bold text-white">
                  Active Network & Infrastructure Alerts
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  Current unresolved incidents across monitored servers.
                </p>
              </div>

              <ShieldAlert className="text-amber-400" size={22} />
            </div>

            {activeIncidents.length === 0 ? (
              <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-6 text-center">
                <CheckCircle2 className="mx-auto mb-2 text-emerald-400" size={27} />
                <p className="font-semibold text-white">No active incidents</p>
                <p className="mt-1 text-xs text-slate-500">
                  All reported incidents are currently resolved.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {activeIncidents.map((incident) => (
                  <div
                    key={incident.incident_id}
                    className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/40 p-4"
                  >
                    <div className="flex items-start gap-3">
                      <AlertTriangle className="mt-1 shrink-0 text-red-400" size={18} />

                      <div>
                        <p className="font-semibold text-white">
                          {incident.component}
                        </p>
                        <p className="mt-1 text-sm text-slate-400">
                          {incident.message}
                        </p>
                        <p className="mt-2 text-xs text-slate-500">
                          {incident.hostname} · {formatTime(incident.first_observed)}
                        </p>
                      </div>
                    </div>

                    <span className="rounded-full bg-red-500/10 px-3 py-1 text-xs font-semibold text-red-400">
                      {incident.severity}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="cp-card">
            <div className="mb-4 flex items-center gap-2">
              <Clock className="text-cyan-400" size={19} />
              <h3 className="text-lg font-bold text-white">
                Recent Network Incident History
              </h3>
            </div>

            {networkIncidents.length === 0 ? (
              <p className="py-5 text-center text-sm text-slate-500">
                No network incidents recorded.
              </p>
            ) : (
              <div className="space-y-3">
                {networkIncidents.slice(0, 8).map((incident) => (
                  <div
                    key={incident.incident_id}
                    className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3 last:border-0"
                  >
                    <div>
                      <p className="text-sm font-semibold text-slate-200">
                        {incident.component}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {incident.hostname} · {formatTime(incident.first_observed)}
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className={`rounded-full px-2 py-1 text-xs ${
                        incident.status === 'ACTIVE'
                          ? 'bg-red-500/10 text-red-400'
                          : 'bg-emerald-500/10 text-emerald-400'
                      }`}>
                        {incident.status}
                      </span>

                      <span className="text-xs text-slate-500">
                        {incident.severity}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span>
              <span className="mr-2 inline-block h-2 w-2 rounded-full bg-emerald-500" />
              Live monitoring enabled
            </span>

            <span>
              Last updated: {lastUpdated ? lastUpdated.toLocaleTimeString() : '—'}
            </span>
          </div>
        </>
      )}
    </div>
  )
}

export default Network
