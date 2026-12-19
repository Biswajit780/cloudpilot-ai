import { useMemo, useState } from 'react'
import {
  Activity,
  Globe,
  Network,
  Server,
  ShieldCheck,
  Wifi,
  WifiOff,
} from 'lucide-react'

const STATUS_COLORS = {
  HEALTHY: '#10b981',
  DEGRADED: '#f59e0b',
  OFFLINE: '#ef4444',
  'NO DATA': '#64748b',
}

function NetworkTopology({ servers = [] }) {
  const [selectedId, setSelectedId] = useState(null)

  const gateway = servers.find(
    (server) => server.diagnostic?.gateway,
  )?.diagnostic?.gateway || 'Gateway unavailable'

  const selectedServer = servers.find(
    (server) => server.server_id === selectedId,
  )

  const positions = useMemo(() => {
    const count = Math.max(servers.length, 1)
    const spacing = 760 / count

    return servers.map((server, index) => ({
      ...server,
      x: 70 + spacing * (index + 0.5),
      y: 310,
    }))
  }, [servers])

  const onlineCount = servers.filter(
    (server) => server.networkStatus === 'HEALTHY',
  ).length

  const statusColor = (status) =>
    STATUS_COLORS[status] || STATUS_COLORS['NO DATA']

  return (
    <section className="cp-card space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Network className="text-cyan-400" size={21} />
            <h3 className="text-lg font-bold text-white">
              Live Network Topology
            </h3>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Visual connectivity map of monitored infrastructure.
          </p>
        </div>

        <span className="rounded-full bg-emerald-500/10 px-3 py-1 text-xs text-emerald-400">
          {onlineCount}/{servers.length} healthy
        </span>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/50">
        <svg
          viewBox="0 0 900 390"
          className="mx-auto block min-w-[680px] w-full"
          role="img"
          aria-label="Network topology showing gateway and monitored servers"
        >
          <defs>
            <linearGradient id="gatewayGradient" x1="0" x2="1">
              <stop offset="0%" stopColor="#0891b2" />
              <stop offset="100%" stopColor="#2563eb" />
            </linearGradient>
          </defs>

          {/* Gateway to server connections */}
          {positions.map((server) => (
            <line
              key={`line-${server.server_id}`}
              x1="450"
              y1="145"
              x2={server.x}
              y2="285"
              stroke={statusColor(server.networkStatus)}
              strokeWidth="2"
              strokeOpacity="0.65"
              strokeDasharray={
                server.networkStatus === 'OFFLINE' ? '7 6' : 'none'
              }
            />
          ))}

          {/* Gateway node */}
          <rect
            x="335"
            y="55"
            width="230"
            height="90"
            rx="15"
            fill="#0f172a"
            stroke="#0891b2"
            strokeWidth="2"
          />
          <circle cx="365" cy="85" r="7" fill="#10b981" />
          <text x="385" y="90" fill="#e2e8f0" fontSize="16" fontWeight="600">
            Network Gateway
          </text>
          <text x="450" y="119" fill="#94a3b8" fontSize="13" textAnchor="middle">
            {gateway}
          </text>

          {/* Gateway connection point */}
          <circle cx="450" cy="145" r="5" fill="#06b6d4" />

          {/* Server nodes */}
          {positions.map((server) => {
            const color = statusColor(server.networkStatus)
            const selected = selectedId === server.server_id

            return (
              <g
                key={server.server_id}
                role="button"
                tabIndex={0}
                aria-label={`Select ${server.hostname}, ${server.networkStatus}`}
                onClick={() => setSelectedId(server.server_id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault()
                    setSelectedId(server.server_id)
                  }
                }}
                style={{ cursor: 'pointer', outline: 'none' }}
              >
                <circle
                  cx={server.x}
                  cy={server.y}
                  r={selected ? 27 : 23}
                  fill={color}
                  fillOpacity="0.12"
                  stroke={color}
                  strokeWidth={selected ? 3 : 2}
                />
                <circle
                  cx={server.x}
                  cy={server.y}
                  r="7"
                  fill={color}
                />
                <text
                  x={server.x}
                  y="350"
                  fill="#e2e8f0"
                  fontSize="13"
                  fontWeight="600"
                  textAnchor="middle"
                >
                  {server.hostname.length > 17
                    ? `${server.hostname.slice(0, 15)}...`
                    : server.hostname}
                </text>
                <text
                  x={server.x}
                  y="371"
                  fill={color}
                  fontSize="11"
                  textAnchor="middle"
                >
                  {server.networkStatus}
                </text>
              </g>
            )
          })}
        </svg>
      </div>

      <div className="flex flex-wrap gap-4 text-xs text-slate-400">
        {Object.entries(STATUS_COLORS).map(([status, color]) => (
          <span key={status} className="flex items-center gap-2">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: color }}
            />
            {status}
          </span>
        ))}
      </div>

      {selectedServer ? (
        <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/5 p-4">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Server className="text-cyan-400" size={19} />
              <h4 className="font-semibold text-white">
                {selectedServer.hostname}
              </h4>
            </div>
            <span
              className="rounded-full px-3 py-1 text-xs font-semibold"
              style={{
                color: statusColor(selectedServer.networkStatus),
                backgroundColor: `${statusColor(selectedServer.networkStatus)}18`,
              }}
            >
              {selectedServer.networkStatus}
            </span>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Detail
              icon={Server}
              label="IP Address"
              value={selectedServer.ip_address || 'Unavailable'}
            />
            <Detail
              icon={Activity}
              label="Gateway Latency"
              value={selectedServer.diagnostic?.gateway_latency_ms != null
                ? `${Number(selectedServer.diagnostic.gateway_latency_ms).toFixed(2)} ms`
                : 'No data'}
            />
            <Detail
              icon={Wifi}
              label="Packet Loss"
              value={selectedServer.diagnostic?.gateway_packet_loss_percent != null
                ? `${Number(selectedServer.diagnostic.gateway_packet_loss_percent).toFixed(2)}%`
                : 'No data'}
            />
            <Detail
              icon={Globe}
              label="DNS Status"
              value={selectedServer.diagnostic?.dns_status || 'No data'}
            />
          </div>

          <button
            onClick={() => setSelectedId(null)}
            className="mt-4 text-xs text-cyan-400 hover:text-cyan-300"
          >
            Close server details
          </button>
        </div>
      ) : (
        <div className="flex items-center gap-2 rounded-lg bg-slate-900/60 p-3 text-xs text-slate-400">
          <ShieldCheck size={16} className="text-cyan-400" />
          Select any server node to inspect its network details.
        </div>
      )}

      <div className="flex items-center gap-2 text-xs text-slate-500">
        {onlineCount > 0
          ? <Wifi size={14} className="text-emerald-400" />
          : <WifiOff size={14} className="text-red-400" />}
        Topology updates automatically with the NOC dashboard.
      </div>
    </section>
  )
}

function Detail({ icon: Icon, label, value }) {
  return (
    <div>
      <p className="mb-1 flex items-center gap-2 text-xs text-slate-500">
        <Icon size={14} />
        {label}
      </p>
      <p className="text-sm font-semibold text-slate-200">{value}</p>
    </div>
  )
}

export default NetworkTopology
