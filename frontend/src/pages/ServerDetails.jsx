import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  ArrowLeft,
  Clock3,
  Cpu,
  HardDrive,
  MemoryStick,
  RefreshCw,
  Server,
  Wifi,
  WifiOff,
} from 'lucide-react'

import {
  getServers,
  getServerMetrics,
  getServerIncidents,
  getServerPrediction,
  getServerInfrastructure,
} from '../services/api'

import ChartCard from '../components/charts/ChartCard'
import ServerPrediction from '../components/ServerPrediction'

function formatTime(value) {
  if (!value) return '—'

  const date = new Date(value)

  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString()
}

function formatDuration(seconds) {
  if (!Number.isFinite(Number(seconds))) return '—'

  const value = Number(seconds)

  if (value < 60) return `${value}s`
  if (value < 3600) return `${Math.floor(value / 60)}m`
  if (value < 86400) return `${Math.floor(value / 3600)}h`

  return `${Math.floor(value / 86400)}d`
}

function StatCard({ label, value, icon: Icon, color }) {
  return (
    <article className="cp-card p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{label}</p>
        <Icon size={20} className={color} />
      </div>
      <p className="mt-3 text-2xl font-bold text-white">{value}</p>
    </article>
  )
}

function IncidentCard({ incident }) {
  const severityColor = {
    CRITICAL: 'text-red-400 bg-red-500/10',
    HIGH: 'text-orange-400 bg-orange-500/10',
    MEDIUM: 'text-amber-400 bg-amber-500/10',
    LOW: 'text-cyan-400 bg-cyan-500/10',
  }[incident.severity] || 'text-slate-400 bg-slate-500/10'

  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${severityColor}`}>
            {incident.severity}
          </span>
          <span className="rounded-full bg-slate-800 px-2.5 py-1 text-xs text-slate-300">
            {incident.status}
          </span>
          <span className="text-xs text-slate-500">
            {incident.component}
          </span>
        </div>

        <span className="text-xs text-slate-500">
          {formatDuration(incident.duration_seconds)}
        </span>
      </div>

      <p className="mt-3 text-sm text-slate-200">
        {incident.message}
      </p>

      <div className="mt-3 grid grid-cols-2 gap-3 text-xs text-slate-500">
        <span>First observed: {formatTime(incident.first_observed)}</span>
        <span>Last observed: {formatTime(incident.last_observed)}</span>
        <span>Events: {incident.event_count}</span>
        <span>
          Acknowledged: {incident.acknowledged ? 'Yes' : 'No'}
        </span>
      </div>

      {incident.timeline?.length > 0 && (
        <div className="mt-4 border-t border-slate-800 pt-3">
          <h4 className="mb-3 text-xs font-semibold text-slate-400">
            Incident Timeline
          </h4>

          <div className="space-y-3">
            {incident.timeline.map((event) => (
              <div key={event.event_id} className="flex gap-3">
                <div className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">
                    {event.event_type}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    {event.message}
                  </p>
                  <p className="mt-1 text-xs text-slate-600">
                    {formatTime(event.created_at)}
                    {event.actor ? ` · ${event.actor}` : ''}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </article>
  )
}

function ServerDetails({ serverId, onBack }) {
  const [server, setServer] = useState(null)
  const [metrics, setMetrics] = useState([])
  const [incidents, setIncidents] = useState([])
  const [prediction, setPrediction] = useState(null)
  const [infrastructure, setInfrastructure] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [predictionError, setPredictionError] = useState('')

  const loadDetails = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)

    try {
      const [serverData, metricData, incidentData] = await Promise.all([
        getServers(),
        getServerMetrics(serverId, 100),
        getServerIncidents(),
      ])

      const selectedServer = (serverData.servers || []).find(
        (item) => item.server_id === serverId,
      )

      if (!selectedServer) {
        throw new Error('Server not found.')
      }

      setServer(selectedServer)

      // Inventory is optional; its failure must not block server monitoring.
      try {
        const inventoryData = await getServerInfrastructure(serverId)
        setInfrastructure(inventoryData.infrastructure || null)
      } catch {
        setInfrastructure(null)
      }

      setMetrics(
        (metricData.metrics || [])
          .slice()
          .reverse(),
      )

      setIncidents(
        (incidentData.incidents || []).filter(
          (item) => item.server_id === serverId,
        ),
      )

      setError('')

      if (selectedServer.status === 'ONLINE') {
        try {
          const predictionData = await getServerPrediction(serverId)
          setPrediction(predictionData)
          setPredictionError('')
        } catch (err) {
          setPredictionError(
            err.message || 'Unable to load prediction.',
          )
        }
      } else {
        setPrediction(null)
        setPredictionError('')
      }
    } catch (err) {
      setError(err.message || 'Unable to load server details.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [serverId])

  useEffect(() => {
    const timeout = setTimeout(() => loadDetails(), 0)
    const interval = setInterval(() => loadDetails(), 15000)

    return () => {
      clearTimeout(timeout)
      clearInterval(interval)
    }
  }, [loadDetails])

  const online = server?.status === 'ONLINE'
  const activeIncidents = incidents.filter(
    (item) => item.status === 'ACTIVE',
  ).length

  const latestMetric = metrics[metrics.length - 1]

  const chartData = (field) => metrics
    .filter((item) => (
      item[field] !== null &&
      item[field] !== undefined &&
      Number.isFinite(Number(item[field]))
    ))
    .map((item) => ({
      timestamp: item.timestamp,
      value: Number(item[field]),
    }))

  if (loading) {
    return (
      <div className="cp-card flex min-h-64 items-center justify-center text-slate-400">
        <RefreshCw size={20} className="mr-3 animate-spin" />
        Loading server details...
      </div>
    )
  }

  if (error && !server) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="flex items-center gap-2 text-sm text-cyan-400 hover:text-cyan-300"
        >
          <ArrowLeft size={16} />
          Back to Servers
        </button>

        <div className="rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
          {error}
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <button
            type="button"
            onClick={onBack}
            className="mb-3 flex items-center gap-2 text-sm text-cyan-400 transition hover:text-cyan-300"
          >
            <ArrowLeft size={16} />
            Back to Servers
          </button>

          <h2 className="flex items-center gap-3 text-2xl font-bold text-white">
            <Server className="text-cyan-400" size={25} />
            {server.hostname}
          </h2>

          <p className="mt-1 text-sm text-slate-500">
            {server.ip_address || 'IP unavailable'} · {server.platform}
          </p>
        </div>

        <button
          type="button"
          onClick={() => loadDetails(true)}
          disabled={refreshing}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 transition hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw size={16} className={refreshing ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-400">
          {error}
        </div>
      )}

      <section className="cp-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex items-center gap-3">
          {online
            ? <Wifi className="text-emerald-400" size={22} />
            : <WifiOff className="text-red-400" size={22} />}

          <div>
            <p className="text-sm font-semibold text-white">
              {server.status}
            </p>
            <p className="text-xs text-slate-500">
              Last heartbeat: {formatTime(server.last_seen)}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-5 text-xs text-slate-400">
          <span>Environment: {server.environment || 'Unassigned'}</span>
          <span>Group: {server.server_group || 'Default'}</span>
          <span>Platform: {server.platform || 'Unknown'}</span>
        </div>
      </section>

      <section className="cp-card p-5">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-white">
              Infrastructure Inventory
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Discovered hardware and operating system information
            </p>
          </div>
          <span className={`rounded-full px-3 py-1 text-xs font-semibold ${
            infrastructure
              ? 'bg-emerald-500/10 text-emerald-400'
              : 'bg-amber-500/10 text-amber-400'
          }`}>
            {infrastructure ? 'AVAILABLE' : 'PENDING'}
          </span>
        </div>

        {infrastructure ? (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {[
                ['Operating System', [infrastructure.os_name, infrastructure.os_version].filter(Boolean).join(' ') || '—'],
                ['Kernel', infrastructure.kernel_version || '—'],
                ['Architecture', infrastructure.architecture || '—'],
                ['CPU Model', infrastructure.cpu_model || '—'],
                ['Physical Cores', infrastructure.cpu_physical_cores ?? '—'],
                ['Logical Cores', infrastructure.cpu_logical_cores ?? '—'],
                ['Total RAM', infrastructure.total_memory_gb != null ? `${infrastructure.total_memory_gb} GB` : '—'],
                ['Uptime', formatDuration(infrastructure.uptime_seconds)],
                ['OS Identifier', infrastructure.os_id || '—'],
              ].map(([label, value]) => (
                <div
                  key={label}
                  className="rounded-lg border border-slate-800 bg-slate-950/40 p-4"
                >
                  <p className="text-xs text-slate-500">{label}</p>
                  <p className="mt-2 break-words text-sm font-semibold text-slate-200">
                    {value}
                  </p>
                </div>
              ))}
            </div>

            <div className="mt-6 border-t border-slate-800 pt-5">
              <div className="mb-4">
                <h4 className="text-sm font-semibold text-white">
                  Disk Inventory
                </h4>
                <p className="mt-1 text-xs text-slate-500">
                  Mounted storage devices and capacity utilization
                </p>
              </div>

              {(infrastructure.disks || []).length > 0 ? (
                <div className="overflow-x-auto rounded-lg border border-slate-800">
                  <table className="w-full min-w-[760px] text-left text-xs">
                    <thead className="bg-slate-900/70 text-slate-400">
                      <tr>
                        <th className="px-4 py-3 font-medium">Mount Point</th>
                        <th className="px-4 py-3 font-medium">Device</th>
                        <th className="px-4 py-3 font-medium">Filesystem</th>
                        <th className="px-4 py-3 font-medium">Total</th>
                        <th className="px-4 py-3 font-medium">Used</th>
                        <th className="px-4 py-3 font-medium">Free</th>
                        <th className="px-4 py-3 font-medium">Usage</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800">
                      {infrastructure.disks.map((disk) => {
                        const usage = Math.min(
                          100,
                          Math.max(0, Number(disk.usage_percent) || 0),
                        )

                        return (
                          <tr
                            key={`${disk.device}-${disk.mountpoint}`}
                            className="text-slate-300"
                          >
                            <td className="px-4 py-3 font-medium text-white">
                              {disk.mountpoint || '—'}
                            </td>
                            <td className="px-4 py-3">{disk.device || '—'}</td>
                            <td className="px-4 py-3 uppercase">
                              {disk.filesystem || '—'}
                            </td>
                            <td className="px-4 py-3">
                              {disk.total_gb ?? '—'} GB
                            </td>
                            <td className="px-4 py-3">
                              {disk.used_gb ?? '—'} GB
                            </td>
                            <td className="px-4 py-3">
                              {disk.free_gb ?? '—'} GB
                            </td>
                            <td className="px-4 py-3">
                              <div className="flex items-center gap-2">
                                <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                                  <div
                                    className={`h-full rounded-full ${
                                      usage >= 90
                                        ? 'bg-red-500'
                                        : usage >= 75
                                          ? 'bg-amber-400'
                                          : 'bg-emerald-400'
                                    }`}
                                    style={{ width: `${usage}%` }}
                                  />
                                </div>
                                <span>{usage.toFixed(1)}%</span>
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="rounded-lg border border-slate-800 bg-slate-950/40 p-4 text-sm text-slate-500">
                  No mounted disk inventory has been reported.
                </p>
              )}
            </div>

            <p className="mt-4 text-xs text-slate-500">
              Last discovered: {formatTime(infrastructure.discovered_at)}
            </p>
          </>
        ) : (
          <p className="text-sm text-slate-500">
            Infrastructure inventory has not been received yet. It will appear
            after the monitoring agent sends its next successful heartbeat.
          </p>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="CPU Usage"
          value={online && latestMetric?.cpu_usage != null
            ? `${Number(latestMetric.cpu_usage).toFixed(1)}%`
            : '—'}
          icon={Cpu}
          color="text-cyan-400"
        />
        <StatCard
          label="Memory Usage"
          value={online && latestMetric?.memory_usage != null
            ? `${Number(latestMetric.memory_usage).toFixed(1)}%`
            : '—'}
          icon={MemoryStick}
          color="text-purple-400"
        />
        <StatCard
          label="Disk Usage"
          value={online && latestMetric?.disk_usage != null
            ? `${Number(latestMetric.disk_usage).toFixed(1)}%`
            : '—'}
          icon={HardDrive}
          color="text-amber-400"
        />
        <StatCard
          label="Active Incidents"
          value={activeIncidents}
          icon={Activity}
          color={activeIncidents > 0 ? 'text-red-400' : 'text-emerald-400'}
        />
      </div>

      {!online && (
        <div className="rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
          This server is offline. Current metric values and prediction are unavailable. Historical charts below show previously collected data.
        </div>
      )}

      <section>
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold text-white">
              Historical Performance
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Latest {metrics.length} collected metric samples
            </p>
          </div>
          <Clock3 size={19} className="text-slate-500" />
        </div>

        <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
          <ChartCard
            title="CPU Usage"
            subtitle="Historical CPU utilization"
            data={chartData('cpu_usage')}
            color="#22d3ee"
          />
          <ChartCard
            title="Memory Usage"
            subtitle="Historical memory utilization"
            data={chartData('memory_usage')}
            color="#a78bfa"
          />
          <ChartCard
            title="Disk Usage"
            subtitle="Historical disk utilization"
            data={chartData('disk_usage')}
            color="#f59e0b"
          />
        </div>
      </section>

      <section>
        <h3 className="mb-4 text-lg font-semibold text-white">
          Incident History
        </h3>

        {incidents.length === 0 ? (
          <div className="cp-card p-6 text-center text-sm text-slate-500">
            No incidents recorded for this server.
          </div>
        ) : (
          <div className="space-y-4">
            {incidents.map((incident) => (
              <IncidentCard
                key={incident.incident_id}
                incident={incident}
              />
            ))}
          </div>
        )}
      </section>

      <section>
        <h3 className="mb-4 text-lg font-semibold text-white">
          Incident Prediction
        </h3>

        {online ? (
          <ServerPrediction
            prediction={prediction}
            loading={!prediction && !predictionError}
            error={predictionError}
          />
        ) : (
          <div className="cp-card p-5 text-sm text-slate-500">
            Prediction is unavailable while this server is offline.
          </div>
        )}
      </section>
    </div>
  )
}

export default ServerDetails
