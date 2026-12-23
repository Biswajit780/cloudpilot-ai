import CloudPilotErrorState from '../components/CloudPilotErrorState'
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Boxes,
  Cable,
  Clock3,
  Database,
  GitCompare,
  HardDrive,
  Image,
  Network,
  RefreshCw,
  Server,
  ShieldCheck,
  Workflow,
} from 'lucide-react'
import useCloudPilotPagination from '../hooks/useCloudPilotPagination'
import CloudPilotPagination from '../components/CloudPilotPagination'
import CloudPilotSkeleton from '../components/CloudPilotSkeleton'
import {
  getInfrastructureSummary,
  getInfrastructureComponents,
  getInfrastructureChanges,
  getInfrastructureTopology,
  getInfrastructureDrift,
  getInfrastructureHealth,
  getInfrastructureImpact,
  getInfrastructureBlastRadius,
} from '../services/api'

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function displayValue(value) {
  if (value === undefined || value === null || value === '') return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function Badge({ value }) {
  const status = String(value || 'UNKNOWN').toUpperCase()
  const good = ['ONLINE', 'UP', 'RUNNING', 'DISCOVERED', 'RESTORED', 'HEALTHY'].includes(status)
  const bad = ['OFFLINE', 'DOWN', 'EXITED', 'REMOVED', 'DEAD', 'FAILED', 'DEGRADED'].includes(status)
  const style = good
    ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400'
    : bad
      ? 'border-rose-500/20 bg-rose-500/10 text-rose-400'
      : 'border-amber-500/20 bg-amber-500/10 text-amber-400'

  return (
    <span className={`rounded-full border px-2 py-1 text-[11px] font-semibold ${style}`}>
      {status}
    </span>
  )
}

function Metric({ label, value, icon: Icon, subtitle }) {
  return (
    <section className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{label}</p>
        <Icon size={19} className="text-cyan-400" />
      </div>
      <p className="mt-4 text-3xl font-bold text-white">{value ?? '—'}</p>
      <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
    </section>
  )
}

function Section({ title, icon: Icon, children, subtitle }) {
  return (
    <section className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-5">
      <div className="mb-4">
        <h2 className="flex items-center gap-2 font-semibold text-white">
          <Icon size={18} className="text-cyan-400" />
          {title}
        </h2>
        {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

function ChangeComparison({ change }) {
  const previous = change.previous_details || {}
  const current = change.details || {}
  const keys = [...new Set([...Object.keys(previous), ...Object.keys(current)])]
  const changed = keys.filter((key) => previous[key] !== current[key])

  if (change.event_type !== 'UPDATED' || !changed.length) {
    return (
      <p className="mt-2 text-xs text-slate-500">
        {change.event_type === 'ADDED' ? 'New asset discovered' : 'Asset state or inventory event'}
      </p>
    )
  }

  return (
    <div className="mt-3 space-y-2">
      {changed.slice(0, 6).map((key) => (
        <div key={key} className="grid gap-2 rounded-lg bg-slate-900/70 p-2 sm:grid-cols-[110px_1fr_1fr]">
          <span className="text-xs font-semibold text-slate-400">{key}</span>
          <span className="break-all text-xs text-rose-300">
            Before: {displayValue(previous[key])}
          </span>
          <span className="break-all text-xs text-emerald-300">
            After: {displayValue(current[key])}
          </span>
        </div>
      ))}
    </div>
  )
}


function TopologyGraph({ topology }) {
  const nodes = topology?.nodes || []
  const edges = topology?.edges || []

  const typeOrder = [
    'SERVICE',
    'SERVER',
    'NETWORK_INTERFACE',
    'NETWORK_ROUTE',
    'NETWORK_GATEWAY',
    'DNS_CONFIGURATION',
    'DNS_SERVER',
    'CONTAINER',
    'DISK',
  ]

  const groups = new Map()
  nodes.forEach((node) => {
    const type = typeOrder.includes(node.type) ? node.type : 'OTHER'
    if (!groups.has(type)) groups.set(type, [])
    groups.get(type).push(node)
  })

  const types = [
    ...typeOrder.filter((type) => groups.has(type)),
    ...(groups.has('OTHER') ? ['OTHER'] : []),
  ]

  types.forEach((type) => {
    groups.get(type).sort((a, b) =>
      String(a.label).localeCompare(String(b.label))
    )
  })

  const nodeWidth = 190
  const nodeHeight = 64
  const columnGap = 75
  const rowGap = 28
  const margin = 35
  const positions = new Map()

  types.forEach((type, column) => {
    groups.get(type).forEach((node, row) => {
      positions.set(node.id, {
        x: margin + column * (nodeWidth + columnGap),
        y: margin + row * (nodeHeight + rowGap),
      })
    })
  })

  const maxRows = Math.max(1, ...types.map((type) => groups.get(type).length))
  const width = Math.max(
    500,
    margin * 2 + types.length * nodeWidth
      + Math.max(0, types.length - 1) * columnGap
  )
  const height = Math.max(
    180,
    margin * 2 + maxRows * nodeHeight
      + Math.max(0, maxRows - 1) * rowGap
  )

  const statusColor = (status) => {
    const value = String(status || '').toUpperCase()
    if (['ONLINE', 'UP', 'RUNNING', 'HEALTHY', 'DISCOVERED'].includes(value)) {
      return { stroke: '#059669', fill: '#064e3b' }
    }
    if (['OFFLINE', 'DOWN', 'FAILED', 'DEGRADED', 'EXITED'].includes(value)) {
      return { stroke: '#e11d48', fill: '#4c0519' }
    }
    return { stroke: '#d97706', fill: '#451a03' }
  }

  const typeLabel = (type) => type.replaceAll('_', ' ')

  if (!nodes.length) {
    return (
      <p className="py-8 text-center text-sm text-slate-500">
        Topology will appear after servers report their inventory.
      </p>
    )
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-3 text-[11px] text-slate-400">
        <span className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Healthy
        </span>
        <span className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Unhealthy
        </span>
        <span className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Unknown
        </span>
        <span>{nodes.length} nodes · {edges.length} relationships</span>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/60">
        <svg
          role="img"
          aria-label={`Infrastructure topology with ${nodes.length} nodes and ${edges.length} relationships`}
          viewBox={`0 0 ${width} ${height}`}
          width={width}
          height={height}
          className="max-w-none"
        >
          <title>Infrastructure topology</title>
          <defs>
            <marker
              id="topology-arrow"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L8,3 z" fill="#64748b" />
            </marker>
          </defs>

          {edges.map((edge) => {
            const source = positions.get(edge.source)
            const target = positions.get(edge.target)
            if (!source || !target) return null

            const sourceX = source.x + nodeWidth / 2
            const sourceY = source.y + nodeHeight / 2
            const targetX = target.x + nodeWidth / 2
            const targetY = target.y + nodeHeight / 2
            const middleX = (sourceX + targetX) / 2
            const middleY = (sourceY + targetY) / 2

            return (
              <g key={edge.id}>
                <path
                  d={`M ${sourceX} ${sourceY} L ${targetX} ${targetY}`}
                  stroke="#475569"
                  strokeWidth="1.5"
                  fill="none"
                  markerEnd="url(#topology-arrow)"
                  opacity="0.75"
                />
                <title>{edge.relationship}</title>
                <text
                  x={middleX}
                  y={middleY - 5}
                  fill="#94a3b8"
                  fontSize="9"
                  textAnchor="middle"
                >
                  {edge.relationship.replaceAll('_', ' ')}
                </text>
              </g>
            )
          })}

          {types.map((type) => {
            const first = positions.get(groups.get(type)[0].id)
            return (
              <text
                key={`heading-${type}`}
                x={first.x}
                y={18}
                fill="#67e8f9"
                fontSize="10"
                fontWeight="600"
                letterSpacing="1"
              >
                {typeLabel(type)}
              </text>
            )
          })}

          {nodes.map((node) => {
            const position = positions.get(node.id)
            const colors = statusColor(node.status)
            const label = String(node.label || node.type)
            const shortLabel = label.length > 25
              ? `${label.slice(0, 22)}…`
              : label

            return (
              <g key={node.id}>
                <rect
                  x={position.x}
                  y={position.y}
                  width={nodeWidth}
                  height={nodeHeight}
                  rx="9"
                  fill={colors.fill}
                  stroke={colors.stroke}
                  strokeWidth="1.5"
                />
                <text
                  x={position.x + 12}
                  y={position.y + 25}
                  fill="#f8fafc"
                  fontSize="12"
                  fontWeight="600"
                >
                  {shortLabel}
                </text>
                <text
                  x={position.x + 12}
                  y={position.y + 44}
                  fill="#cbd5e1"
                  fontSize="10"
                >
                  {String(node.status || 'UNKNOWN').toUpperCase()}
                </text>
                <title>
                  {`${node.type}: ${label} · ${node.status || 'UNKNOWN'}`}
                </title>
              </g>
            )
          })}
        </svg>
      </div>
    </div>
  )
}

function Infrastructure() {
  const [summary, setSummary] = useState(null)
  const [components, setComponents] = useState([])
  const [changes, setChanges] = useState([])
  const [topology, setTopology] = useState({ nodes: [], edges: [] })
  const [drift, setDrift] = useState({ components: [], total_drifted_components: 0 })
  const [health, setHealth] = useState(null)
  const [impact, setImpact] = useState({ impacts: [], total_correlated_changes: 0, window_minutes: 15 })
  const [selectedBlastComponent, setSelectedBlastComponent] = useState('')
  const [blastRadius, setBlastRadius] = useState(null)
  const [blastError, setBlastError] = useState('')
  const [filter, setFilter] = useState('ALL')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setError('')
      const [
        summaryData,
        componentData,
        changeData,
        topologyData,
        driftData,
        healthData,
        impactData,
      ] = await Promise.all([
        getInfrastructureSummary(),
        getInfrastructureComponents(),
        getInfrastructureChanges(50),
        getInfrastructureTopology(),
        getInfrastructureDrift(),
        getInfrastructureHealth(),
        getInfrastructureImpact(15),
      ])

      setSummary(summaryData)
      setComponents(componentData.components || [])
      setChanges(changeData.changes || [])
      setTopology(topologyData || { nodes: [], edges: [] })
      setDrift(driftData || { components: [], total_drifted_components: 0 })
      setHealth(healthData)
      setImpact(impactData || { impacts: [], total_correlated_changes: 0 })
    } catch (loadError) {
      setError(loadError.message || 'Unable to load infrastructure intelligence.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const initialLoad = window.setTimeout(() => load(), 0)
    const timer = window.setInterval(load, 30000)

    return () => {
      window.clearTimeout(initialLoad)
      window.clearInterval(timer)
    }
  }, [load])

  const visibleComponents = useMemo(
    () => filter === 'ALL'
      ? components
      : components.filter((item) => item.component_type === filter),
    [components, filter],
  )
  const assetPagination = useCloudPilotPagination(visibleComponents, 10)


  const selectBlastComponent = async (value) => {
    setSelectedBlastComponent(value)
    setBlastError('')

    if (!value) {
      setBlastRadius(null)
      return
    }

    try {
      const result = await getInfrastructureBlastRadius(value, 4)
      setBlastRadius(result)
    } catch (error) {
      setBlastRadius(null)
      setBlastError(error.message || 'Unable to calculate potential impact.')
    }
  }

  const assets = summary?.assets || {}

  const containerImageChanges = useMemo(() => changes.filter((change) =>
    change.component_type === 'CONTAINER'
    && change.event_type === 'UPDATED'
    && (
      change.previous_details?.image !== change.details?.image
      || change.previous_details?.image_id !== change.details?.image_id
    )
  ), [changes])

  const imageChangePagination = useCloudPilotPagination(containerImageChanges, 10)
  const infrastructureChangePagination = useCloudPilotPagination(changes, 10)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm text-slate-400">
            Infrastructure inventory, configuration drift, health and change impact
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Automatically refreshed every 30 seconds
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <CloudPilotErrorState
          title="Infrastructure intelligence unavailable"
          message={error}
          onRetry={load}
          retrying={loading}
        />
      )}

      {loading && (
        <CloudPilotSkeleton variant="cards" count={4} compact />
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Monitored servers" value={summary?.servers?.total} icon={Server} subtitle={`${summary?.servers?.online ?? 0} online · ${summary?.servers?.offline ?? 0} not online`} />
        <Metric label="Discovered assets" value={assets.total} icon={Boxes} subtitle="Active inventory components" />
        <Metric label="Containers" value={assets.containers} icon={Boxes} subtitle="Docker-discovered containers" />
        <Metric label="Changes · 24 hours" value={summary?.changes_last_24_hours} icon={Activity} subtitle="Added, updated, removed or restored" />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Disks" value={assets.disks} icon={HardDrive} subtitle="Discovered storage devices" />
        <Metric label="Network interfaces" value={assets.network_interfaces} icon={Network} subtitle="Discovered interfaces" />
        <Metric label="Topology relationships" value={topology.edges?.length ?? 0} icon={Workflow} subtitle={`${topology.nodes?.length ?? 0} nodes`} />
        <Metric label="Configuration drift" value={drift.total_drifted_components ?? 0} icon={GitCompare} subtitle="Components differing from baseline" />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Default gateways" value={assets.network_gateways} icon={Network} subtitle="Discovered gateway addresses" />
        <Metric label="Network routes" value={assets.network_routes} icon={Workflow} subtitle="Discovered routing entries" />
        <Metric label="DNS configurations" value={assets.dns_configurations} icon={Activity} subtitle="Resolver configurations" />
        <Metric label="DNS servers" value={assets.dns_servers} icon={Server} subtitle="Discovered upstream resolvers" />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Section title="Infrastructure health" icon={ShieldCheck} subtitle={health?.scoring_note}>
          <div className="flex items-end gap-2">
            <span className="text-5xl font-bold text-white">
              {health?.score === null || health?.score === undefined ? '—' : `${health.score}%`}
            </span>
            {health?.status && <Badge value={health.status} />}
          </div>
          <div className="mt-5 h-2 overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-cyan-400 transition-all"
              style={{ width: `${health?.score ?? 0}%` }}
            />
          </div>
          <div className="mt-5 grid grid-cols-3 gap-2 text-center">
            <div className="rounded-lg bg-emerald-500/10 p-3">
              <p className="text-xl font-bold text-emerald-400">{health?.healthy ?? '—'}</p>
              <p className="text-xs text-slate-400">Healthy</p>
            </div>
            <div className="rounded-lg bg-rose-500/10 p-3">
              <p className="text-xl font-bold text-rose-400">{health?.unhealthy ?? '—'}</p>
              <p className="text-xs text-slate-400">Unhealthy</p>
            </div>
            <div className="rounded-lg bg-amber-500/10 p-3">
              <p className="text-xl font-bold text-amber-400">{health?.unknown ?? '—'}</p>
              <p className="text-xs text-slate-400">Unknown</p>
            </div>
          </div>
          <p className="mt-3 text-xs text-slate-500">
            {health?.total ?? 0} total server and infrastructure states
          </p>
        </Section>

        <Section title="Configuration drift" icon={GitCompare} subtitle="Differences from each component's captured baseline">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm text-slate-400">Drifted components</span>
            <span className="text-2xl font-bold text-white">
              {drift.total_drifted_components ?? 0}
            </span>
          </div>
          {drift.components?.length ? (
            <div className="max-h-64 space-y-3 overflow-y-auto pr-1">
              {drift.components.map((item) => (
                <div key={item.component_id} className="rounded-lg border border-slate-800 p-3">
                  <p className="text-sm font-medium text-white">{item.name}</p>
                  <p className="mt-1 text-xs text-slate-500">{item.hostname} · {item.component_type.replaceAll('_', ' ')}</p>
                  <div className="mt-2 space-y-2">
                    {item.changed_fields.map((field) => (
                      <div key={field.field} className="text-xs">
                        <p className="font-semibold text-amber-300">{field.field}</p>
                        <p className="break-all text-slate-400">
                          Baseline: {displayValue(field.baseline)}
                        </p>
                        <p className="break-all text-cyan-300">
                          Current: {displayValue(field.current)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-8 text-center text-sm text-emerald-400">
              No configuration drift detected.
            </p>
          )}
        </Section>

        <Section title="Change impact correlation" icon={AlertTriangle} subtitle={`Same-server incidents within ±${impact.window_minutes ?? 15} minutes`}>
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm text-slate-400">Correlated changes</span>
            <span className="text-2xl font-bold text-white">
              {impact.total_correlated_changes ?? 0}
            </span>
          </div>
          {impact.impacts?.length ? (
            <div className="max-h-64 space-y-3 overflow-y-auto pr-1">
              {impact.impacts.map((item) => (
                <div key={item.event_id} className="rounded-lg border border-slate-800 p-3">
                  <p className="text-sm font-medium text-white">{item.component_name}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {item.hostname} · {item.event_type} · {formatDate(item.created_at)}
                  </p>
                  {item.related_incidents.map((incident) => (
                    <div key={incident.incident_id} className="mt-2 rounded bg-slate-900 p-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs text-slate-300">{incident.component}</span>
                        <Badge value={incident.severity} />
                      </div>
                      <p className="mt-1 text-xs text-slate-400">{incident.message}</p>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          ) : (
            <p className="py-8 text-center text-sm text-slate-500">
              No nearby infrastructure changes and incidents correlated.
            </p>
          )}
          <p className="mt-3 text-[11px] text-amber-400">
            Temporal correlation only. This does not establish causation.
          </p>
        </Section>
      </div>

      <Section
        title="Dependency blast-radius explorer"
        icon={Workflow}
        subtitle="Explore assets that may be affected through discovered dependency relationships."
      >
        <label className="block">
          <span className="mb-2 block text-xs font-medium text-slate-400">
            Select a server or infrastructure component
          </span>
          <select
            value={selectedBlastComponent}
            onChange={(event) => selectBlastComponent(event.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
          >
            <option value="">Choose a component…</option>
            {components.map((item) => {
              const value = item.component_type === 'SERVER'
                ? `server:${item.server_id}`
                : item.component_id

              return (
                <option key={item.component_id} value={value}>
                  {item.hostname} · {item.component_type.replaceAll('_', ' ')} · {item.name}
                </option>
              )
            })}
          </select>
        </label>

        {blastError && (
          <p role="alert" className="mt-3 text-sm text-rose-300">
            {blastError}
          </p>
        )}

        {blastRadius && (
          <div className="mt-4 space-y-4">
            {blastRadius.status === 'NOT_FOUND' ? (
              <p className="rounded-lg bg-slate-900 p-4 text-sm text-amber-300">
                The selected component is not present in the active topology.
              </p>
            ) : (
              <>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  <div className="rounded-lg border border-slate-800 p-3">
                    <p className="text-xs text-slate-500">Selected component</p>
                    <p className="mt-1 truncate text-sm font-semibold text-white">
                      {blastRadius.root?.label}
                    </p>
                    <Badge value={blastRadius.root?.status} />
                  </div>

                  <div className="rounded-lg border border-slate-800 p-3">
                    <p className="text-xs text-slate-500">Potentially affected assets</p>
                    <p className="mt-1 text-2xl font-bold text-white">
                      {blastRadius.affected_count}
                    </p>
                  </div>

                  <div className="rounded-lg border border-slate-800 p-3">
                    <p className="text-xs text-slate-500">Potential impact level</p>
                    <p className="mt-1 text-xl font-bold text-white">
                      {blastRadius.potential_impact_level}
                    </p>
                  </div>

                  <div className="rounded-lg border border-slate-800 p-3">
                    <p className="text-xs text-slate-500">Graph evidence strength</p>
                    <p className="mt-1 text-xl font-bold text-white">
                      {blastRadius.confidence_score}%
                    </p>
                  </div>
                </div>

                {blastRadius.affected_servers?.length > 0 && (
                  <div>
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                      Potentially affected servers
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {blastRadius.affected_servers.map((server) => (
                        <span
                          key={server.server_id}
                          className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-3 py-2 text-xs text-cyan-200"
                        >
                          {server.hostname}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {blastRadius.affected_assets?.length > 0 ? (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[620px] text-left text-sm">
                      <thead className="text-xs uppercase text-slate-500">
                        <tr>
                          <th className="pb-2 pr-3">Affected asset</th>
                          <th className="pb-2 pr-3">Type</th>
                          <th className="pb-2 pr-3">Status</th>
                          <th className="pb-2 pr-3">Depth</th>
                          <th className="pb-2">Dependency path</th>
                        </tr>
                      </thead>
                      <tbody>
                        {blastRadius.affected_assets.map((item) => (
                          <tr key={item.id} className="border-t border-slate-800">
                            <td className="py-2 pr-3 font-medium text-white">
                              {item.label}
                            </td>
                            <td className="py-2 pr-3 text-slate-400">
                              {item.type.replaceAll('_', ' ')}
                            </td>
                            <td className="py-2 pr-3">
                              <Badge value={item.status} />
                            </td>
                            <td className="py-2 pr-3 text-slate-300">
                              {item.depth}
                            </td>
                            <td className="py-2 text-xs text-cyan-300">
                              {item.relationship_path.join(' → ')}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="rounded-lg bg-slate-900 p-4 text-sm text-emerald-300">
                    No downstream dependencies were found in the discovered topology.
                  </p>
                )}

                <p className="text-[11px] text-amber-400">
                  Potential dependency impact only. Evidence strength reflects discovered
                  graph paths, not failure probability or confirmed causation.
                </p>
              </>
            )}
          </div>
        )}
      </Section>

      <Section title="Discovered asset inventory" icon={Database}>
        <div className="mb-4 flex flex-wrap gap-2">
          {[
            ['ALL', 'All assets'],
            ['SERVER', 'Servers'],
            ['DISK', 'Disks'],
            ['NETWORK_INTERFACE', 'Interfaces'],
            ['NETWORK_GATEWAY', 'Gateways'],
            ['NETWORK_ROUTE', 'Routes'],
            ['DNS_CONFIGURATION', 'DNS Config'],
            ['DNS_SERVER', 'DNS Servers'],
            ['CONTAINER', 'Containers'],
          ].map(([value, label]) => (
            <button
              key={value}
              onClick={() => setFilter(value)}
              className={`rounded-lg border px-3 py-1.5 text-xs ${
                filter === value
                  ? 'border-cyan-500/40 bg-cyan-500/10 text-cyan-300'
                  : 'border-slate-700 text-slate-400 hover:bg-slate-800'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {visibleComponents.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr>
                  <th className="pb-3 pr-4">Asset</th>
                  <th className="pb-3 pr-4">Type</th>
                  <th className="pb-3 pr-4">Server</th>
                  <th className="pb-3 pr-4">Status</th>
                  <th className="pb-3">Last discovered</th>
                </tr>
              </thead>
              <tbody>
                {assetPagination.items.map((item) => (
                  <tr key={item.component_id} className="border-t border-slate-800">
                    <td className="py-3 pr-4 font-medium text-white">{item.name}</td>
                    <td className="py-3 pr-4 text-slate-400">{item.component_type.replaceAll('_', ' ')}</td>
                    <td className="py-3 pr-4 text-slate-400">{item.hostname}</td>
                    <td className="py-3 pr-4"><Badge value={item.status} /></td>
                    <td className="py-3 text-xs text-slate-500">{formatDate(item.last_seen)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <CloudPilotPagination
              table={assetPagination.table}
              totalItems={visibleComponents.length}
            />
          </div>
        ) : (
          <p className="py-8 text-center text-sm text-slate-500">
            {loading ? 'Loading discovered assets…' : 'No assets found for this filter yet.'}
          </p>
        )}
      </Section>

      <div className="grid gap-6 xl:grid-cols-2">
        <Section title="Infrastructure relationships" icon={Cable}>
          <TopologyGraph topology={topology} />

          {topology.edges?.some((edge) =>
            edge.relationship !== 'HOSTS' && edge.relationship !== 'TARGETS'
          ) && (
            <div className="mt-4 rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3">
              <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-cyan-300">
                Relationship details
              </p>
              <div className="max-h-64 space-y-2 overflow-y-auto">
                {topology.edges
                  .filter((edge) =>
                    edge.relationship !== 'HOSTS'
                    && edge.relationship !== 'TARGETS'
                  )
                  .map((edge) => {
                    const source = topology.nodes.find(
                      (node) => node.id === edge.source
                    )
                    const target = topology.nodes.find(
                      (node) => node.id === edge.target
                    )

                    return (
                      <div
                        key={edge.id}
                        className="flex flex-wrap items-center gap-2 rounded-md bg-slate-900/80 px-3 py-2 text-xs"
                      >
                        <span className="font-medium text-white">
                          {source?.label || 'Unknown'}
                        </span>
                        <span className="text-cyan-400">
                          {edge.relationship.replaceAll('_', ' ')}
                        </span>
                        <span className="font-medium text-white">
                          {target?.label || 'Unknown'}
                        </span>
                      </div>
                    )
                  })}
              </div>
            </div>
          )}
        </Section>

      <Section title="Container image changes" icon={Image} subtitle="Tracks image/version updates independently of container restarts">
          {containerImageChanges.length ? (
            <>
              <div className="max-h-[420px] space-y-3 overflow-y-auto pr-1">
              {imageChangePagination.items.map((change) => (
                <div key={change.event_id} className="rounded-lg border border-slate-800 p-3">
                  <p className="text-sm font-medium text-white">{change.name}</p>
                  <p className="mt-1 text-xs text-slate-500">{change.hostname} · {formatDate(change.created_at)}</p>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    <div className="rounded bg-rose-500/10 p-2">
                      <p className="text-[11px] text-rose-300">Previous image</p>
                      <p className="mt-1 break-all text-xs text-slate-300">{displayValue(change.previous_details?.image)}</p>
                      <p className="mt-1 break-all text-[10px] text-slate-500">{displayValue(change.previous_details?.image_id)}</p>
                    </div>
                    <div className="rounded bg-emerald-500/10 p-2">
                      <p className="text-[11px] text-emerald-300">Current image</p>
                      <p className="mt-1 break-all text-xs text-slate-300">{displayValue(change.details?.image)}</p>
                      <p className="mt-1 break-all text-[10px] text-slate-500">{displayValue(change.details?.image_id)}</p>
                    </div>
                  </div>
                </div>
              ))}
              </div>
              <CloudPilotPagination
                table={imageChangePagination.table}
                totalItems={containerImageChanges.length}
              />
            </>
          ) : (
            <p className="py-8 text-center text-sm text-slate-500">
              No container image changes recorded in the recent change history.
            </p>
          )}
        </Section>
      </div>

      <Section title="Recent infrastructure changes" icon={Clock3} subtitle="Expanded before-and-after details are available for updates">
        {changes.length ? (
          <>
            <div className="max-h-[600px] space-y-4 overflow-y-auto pr-1">
            {infrastructureChangePagination.items.map((change) => (
              <div key={change.event_id} className="border-b border-slate-800 pb-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-white">{change.name}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      {change.hostname} · {change.component_type.replaceAll('_', ' ')}
                    </p>
                    <p className="mt-1 text-xs text-slate-600">{formatDate(change.created_at)}</p>
                  </div>
                  <Badge value={change.event_type} />
                </div>
                <ChangeComparison change={change} />
              </div>
            ))}
            </div>
            <CloudPilotPagination
              table={infrastructureChangePagination.table}
              totalItems={changes.length}
            />
          </>
        ) : (
          <p className="py-8 text-center text-sm text-slate-500">
            No infrastructure changes recorded yet.
          </p>
        )}
      </Section>
    </div>
  )
}

export default Infrastructure
