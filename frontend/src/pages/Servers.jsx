import { useCallback, useEffect, useState } from 'react'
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
  getServerPrediction,
  updateServerMetadata,
} from '../services/api'
import ServerPrediction from '../components/ServerPrediction'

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
    } catch (err) {
      setError(err.message || 'Unable to load servers')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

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

  const environments = [
    ...new Set(servers.map((server) => server.environment || 'Unassigned')),
  ].sort()

  const serverGroups = [
    ...new Set(servers.map((server) => server.server_group || 'Default')),
  ].sort()

  const filteredServers = servers.filter((server) => {
    const matchesEnvironment =
      environmentFilter === 'All' ||
      (server.environment || 'Unassigned') === environmentFilter

    const matchesGroup =
      groupFilter === 'All' ||
      (server.server_group || 'Default') === groupFilter

    return matchesEnvironment && matchesGroup
  })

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
  ]

  if (loading) {
    return (
      <div className="cp-card flex min-h-64 items-center justify-center text-slate-400">
        <RefreshCw className="mr-3 animate-spin" size={20} />
        Loading servers...
      </div>
    )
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
        <div className="rounded-lg border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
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
        <div className="cp-card flex min-h-56 flex-col items-center justify-center text-center">
          <Server size={32} className="mb-3 text-slate-500" />
          <h3 className="font-semibold text-white">No servers registered</h3>
          <p className="mt-2 text-sm text-slate-500">
            Start a CloudPilot AI agent to register your first server.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
          {filteredServers.map((server) => (
            <ServerCard
              key={server.server_id}
              server={server}
              onMetadataSaved={() => fetchServers()}
              onViewDetails={onViewServer}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export default Servers

