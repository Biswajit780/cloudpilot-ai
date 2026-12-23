import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  Boxes,
  Cable,
  CircleDot,
  Database,
  Filter,
  GitBranch,
  Network,
  RefreshCw,
  Search,
  Server,
  ShieldCheck,
  Waypoints,
  X,
} from 'lucide-react'
import {
  getInfrastructureTopology,
  getInfrastructureBlastRadius,
} from '../services/api'

const TYPE_ORDER = [
  'SERVICE',
  'SERVER',
  'CONTAINER',
  'NETWORK_INTERFACE',
  'NETWORK_GATEWAY',
  'NETWORK_ROUTE',
  'DNS_CONFIGURATION',
  'DNS_SERVER',
  'DISK',
]

const TYPE_ICONS = {
  SERVICE: Activity,
  SERVER: Server,
  CONTAINER: Boxes,
  NETWORK_INTERFACE: Network,
  NETWORK_GATEWAY: Network,
  NETWORK_ROUTE: GitBranch,
  DNS_CONFIGURATION: Waypoints,
  DNS_SERVER: Database,
  DISK: Database,
}

function statusStyle(status) {
  const value = String(status || 'UNKNOWN').toUpperCase()
  if (['ONLINE', 'UP', 'RUNNING', 'HEALTHY', 'DISCOVERED', 'RESTORED'].includes(value)) {
    return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
  }
  if (['OFFLINE', 'DOWN', 'FAILED', 'DEGRADED', 'EXITED', 'REMOVED'].includes(value)) {
    return 'border-rose-500/30 bg-rose-500/10 text-rose-300'
  }
  return 'border-amber-500/30 bg-amber-500/10 text-amber-300'
}

function StatusBadge({ status }) {
  return (
    <span className={`inline-flex rounded-full border px-2.5 py-1 text-[10px] font-semibold tracking-wide ${statusStyle(status)}`}>
      {String(status || 'UNKNOWN').toUpperCase()}
    </span>
  )
}

function InfrastructureRelationships() {
  const [topology, setTopology] = useState({ nodes: [], edges: [] })
  const [selectedId, setSelectedId] = useState('')
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [blastRadius, setBlastRadius] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [blastLoading, setBlastLoading] = useState(false)

  const load = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)
    else setLoading(true)

    try {
      setError('')
      const topologyData = await getInfrastructureTopology()
      setTopology({
        nodes: Array.isArray(topologyData?.nodes) ? topologyData.nodes : [],
        edges: Array.isArray(topologyData?.edges) ? topologyData.edges : [],
      })
    } catch (loadError) {
      setError(loadError.message || 'Unable to load infrastructure relationships.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    const initialLoad = window.setTimeout(() => load(), 0)
    const timer = window.setInterval(() => load(true), 30000)

    return () => {
      window.clearTimeout(initialLoad)
      window.clearInterval(timer)
    }
  }, [load])

  const allNodes = useMemo(
    () => Array.isArray(topology.nodes) ? topology.nodes : [],
    [topology.nodes],
  )
  const allEdges = useMemo(
    () => Array.isArray(topology.edges) ? topology.edges : [],
    [topology.edges],
  )

  const availableTypes = useMemo(
    () => [...new Set(allNodes.map((node) => node.type || 'OTHER'))].sort(),
    [allNodes],
  )

  const filteredNodes = useMemo(() => {
    const term = search.trim().toLowerCase()
    return allNodes.filter((node) => {
      const matchesType = typeFilter === 'ALL' || node.type === typeFilter
      const matchesStatus = statusFilter === 'ALL'
        || String(node.status || 'UNKNOWN').toUpperCase() === statusFilter
      const matchesSearch = !term
        || `${node.label || ''} ${node.type || ''} ${node.id || ''} ${node.status || ''}`.toLowerCase().includes(term)
      return matchesType && matchesStatus && matchesSearch
    })
  }, [allNodes, search, typeFilter, statusFilter])

  const visibleIds = useMemo(
    () => new Set(filteredNodes.map((node) => node.id)),
    [filteredNodes],
  )

  const visibleEdges = useMemo(
    () => allEdges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target)),
    [allEdges, visibleIds],
  )

  const selectedNode = allNodes.find((node) => node.id === selectedId) || null

  const relatedEdges = useMemo(
    () => selectedId
      ? allEdges.filter((edge) => edge.source === selectedId || edge.target === selectedId)
      : [],
    [allEdges, selectedId],
  )

  const connectedNodes = useMemo(() => {
    const ids = new Set()
    relatedEdges.forEach((edge) => {
      if (edge.source !== selectedId) ids.add(edge.source)
      if (edge.target !== selectedId) ids.add(edge.target)
    })
    return [...ids].map((id) => allNodes.find((node) => node.id === id)).filter(Boolean)
  }, [allNodes, relatedEdges, selectedId])

  const groups = useMemo(() => {
    const map = new Map()
    filteredNodes.forEach((node) => {
      const type = node.type || 'OTHER'
      if (!map.has(type)) map.set(type, [])
      map.get(type).push(node)
    })
    const ordered = [
      ...TYPE_ORDER.filter((type) => map.has(type)),
      ...[...map.keys()].filter((type) => !TYPE_ORDER.includes(type)).sort(),
    ]
    return ordered.map((type) => ({
      type,
      nodes: map.get(type).sort((a, b) => String(a.label || '').localeCompare(String(b.label || ''))),
    }))
  }, [filteredNodes])

  const graph = useMemo(() => {
    const nodeWidth = 205
    const nodeHeight = 70
    const columnGap = 85
    const rowGap = 38
    const margin = 42
    const positions = new Map()

    groups.forEach((group, column) => {
      group.nodes.forEach((node, row) => {
        positions.set(node.id, {
          x: margin + column * (nodeWidth + columnGap),
          y: margin + row * (nodeHeight + rowGap) + 24,
        })
      })
    })

    const rows = Math.max(1, ...groups.map((group) => group.nodes.length))
    const width = Math.max(680, margin * 2 + groups.length * nodeWidth + Math.max(0, groups.length - 1) * columnGap)
    const height = Math.max(230, margin * 2 + rows * nodeHeight + Math.max(0, rows - 1) * rowGap + 25)

    return { positions, width, height, nodeWidth, nodeHeight }
  }, [groups])

  async function inspectBlastRadius() {
    if (!selectedNode?.id) return
    setBlastLoading(true)
    setBlastRadius(null)
    try {
      const result = await getInfrastructureBlastRadius(selectedNode.id, 4)
      setBlastRadius(result)
    } catch (blastError) {
      setBlastRadius({ error: blastError.message || 'Unable to calculate blast radius.' })
    } finally {
      setBlastLoading(false)
    }
  }

  const healthyCount = allNodes.filter((node) =>
    ['ONLINE', 'UP', 'RUNNING', 'HEALTHY', 'DISCOVERED', 'RESTORED'].includes(String(node.status || '').toUpperCase())
  ).length

  const unhealthyCount = allNodes.filter((node) =>
    ['OFFLINE', 'DOWN', 'FAILED', 'DEGRADED', 'EXITED', 'REMOVED'].includes(String(node.status || '').toUpperCase())
  ).length

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Waypoints className="text-cyan-400" size={25} />
            <h2 className="text-2xl font-bold text-white">Infrastructure Relationships</h2>
          </div>
          <p className="mt-2 max-w-3xl text-sm text-slate-400">
            Explore discovered infrastructure components, dependency relationships and potential impact paths.
          </p>
          <p className="mt-1 text-xs text-slate-500">Automatically refreshed every 30 seconds.</p>
        </div>
        <button
          onClick={() => load(true)}
          disabled={refreshing}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw size={15} className={refreshing ? 'animate-spin' : ''} />
          Refresh topology
        </button>
      </header>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric icon={Boxes} label="Discovered nodes" value={allNodes.length} />
        <Metric icon={Cable} label="Relationships" value={allEdges.length} />
        <Metric icon={ShieldCheck} label="Healthy components" value={healthyCount} />
        <Metric icon={CircleDot} label="Unhealthy components" value={unhealthyCount} />
      </div>

      <section className="cp-card space-y-4 rounded-xl border border-slate-800 bg-[#0b1424] p-4 md:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 font-semibold text-white">
              <Network size={19} className="text-cyan-400" />
              Infrastructure dependency map
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Select any node to inspect its relationships. Scroll horizontally to explore larger topologies.
            </p>
          </div>
          <span className="text-xs text-slate-400">
            Showing {filteredNodes.length} of {allNodes.length} nodes · {visibleEdges.length} relationships
          </span>
        </div>

        <div className="grid gap-3 lg:grid-cols-[minmax(220px,1.5fr)_1fr_1fr]">
          <label className="relative block">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search components..."
              className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2.5 pl-9 pr-3 text-sm text-white outline-none focus:border-cyan-500"
            />
          </label>
          <label className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3">
            <Filter size={15} className="shrink-0 text-slate-500" />
            <select
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value)}
              className="w-full bg-transparent py-2.5 text-sm text-white outline-none"
            >
              <option value="ALL">All component types</option>
              {availableTypes.map((type) => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}
            </select>
          </label>
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2.5 text-sm text-white outline-none focus:border-cyan-500"
          >
            <option value="ALL">All statuses</option>
            <option value="HEALTHY">Healthy</option>
            <option value="ONLINE">Online</option>
            <option value="RUNNING">Running</option>
            <option value="OFFLINE">Offline</option>
            <option value="DOWN">Down</option>
            <option value="DEGRADED">Degraded</option>
            <option value="UNKNOWN">Unknown</option>
          </select>
        </div>

        <div className="flex flex-wrap gap-4 text-[11px] text-slate-400">
          <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Healthy / online</span>
          <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Unhealthy / offline</span>
          <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Unknown / other</span>
          <span className="flex items-center gap-2"><span className="h-[2px] w-5 bg-slate-500" /> Discovered relationship</span>
        </div>

        {loading ? (
          <div className="flex min-h-64 items-center justify-center text-sm text-slate-400">
            Loading infrastructure topology...
          </div>
        ) : !filteredNodes.length ? (
          <div className="flex min-h-64 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-slate-700 text-center">
            <Network size={28} className="text-slate-600" />
            <p className="text-sm text-slate-300">No matching infrastructure components.</p>
            <p className="text-xs text-slate-500">Try changing the search or filters.</p>
            <button
              onClick={() => { setSearch(''); setTypeFilter('ALL'); setStatusFilter('ALL') }}
              className="mt-2 text-xs text-cyan-400 hover:text-cyan-300"
            >
              Clear filters
            </button>
          </div>
        ) : (
          <div className="overflow-auto rounded-xl border border-slate-800 bg-[#070d18]" style={{ maxHeight: 'min(72vh, 850px)' }}>
            <svg
              role="img"
              aria-label={`Infrastructure relationship map with ${filteredNodes.length} nodes and ${visibleEdges.length} relationships`}
              viewBox={`0 0 ${graph.width} ${graph.height}`}
              width={graph.width}
              height={graph.height}
              className="max-w-none"
            >
              <defs>
                <marker id="infra-relationship-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                  <path d="M0,0 L0,6 L8,3 z" fill="#64748b" />
                </marker>
              </defs>

              {visibleEdges.map((edge) => {
                const source = graph.positions.get(edge.source)
                const target = graph.positions.get(edge.target)
                if (!source || !target) return null
                const x1 = source.x + graph.nodeWidth / 2
                const y1 = source.y + graph.nodeHeight / 2
                const x2 = target.x + graph.nodeWidth / 2
                const y2 = target.y + graph.nodeHeight / 2
                const active = selectedId && (edge.source === selectedId || edge.target === selectedId)
                return (
                  <g key={edge.id}>
                    <path
                      d={`M ${x1} ${y1} L ${x2} ${y2}`}
                      stroke={active ? '#22d3ee' : '#475569'}
                      strokeWidth={active ? 2.5 : 1.5}
                      fill="none"
                      markerEnd="url(#infra-relationship-arrow)"
                      opacity={active ? 1 : 0.65}
                    />
                    <title>{String(edge.relationship || 'RELATED').replaceAll('_', ' ')}</title>
                    <text
                      x={(x1 + x2) / 2}
                      y={(y1 + y2) / 2 - 6}
                      fill={active ? '#67e8f9' : '#94a3b8'}
                      fontSize="9"
                      textAnchor="middle"
                    >
                      {String(edge.relationship || 'RELATED').replaceAll('_', ' ')}
                    </text>
                  </g>
                )
              })}

              {groups.map((group) => {
                const first = graph.positions.get(group.nodes[0]?.id)
                if (!first) return null
                return (
                  <text
                    key={`heading-${group.type}`}
                    x={first.x}
                    y={first.y - 12}
                    fill="#67e8f9"
                    fontSize="10"
                    fontWeight="600"
                    letterSpacing="1"
                  >
                    {group.type.replaceAll('_', ' ')}
                  </text>
                )
              })}

              {filteredNodes.map((node) => {
                const position = graph.positions.get(node.id)
                if (!position) return null
                const status = String(node.status || 'UNKNOWN').toUpperCase()
                const good = ['ONLINE', 'UP', 'RUNNING', 'HEALTHY', 'DISCOVERED', 'RESTORED'].includes(status)
                const bad = ['OFFLINE', 'DOWN', 'FAILED', 'DEGRADED', 'EXITED', 'REMOVED'].includes(status)
                const stroke = good ? '#059669' : bad ? '#e11d48' : '#d97706'
                const fill = good ? '#064e3b' : bad ? '#4c0519' : '#451a03'
                const selected = node.id === selectedId
                const label = String(node.label || node.type || node.id)
                const Icon = TYPE_ICONS[node.type] || CircleDot

                return (
                  <g
                    key={node.id}
                    role="button"
                    tabIndex={0}
                    aria-label={`Inspect ${label}, ${status}`}
                    onClick={() => { setSelectedId(node.id); setBlastRadius(null) }}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault()
                        setSelectedId(node.id)
                        setBlastRadius(null)
                      }
                    }}
                    style={{ cursor: 'pointer', outline: 'none' }}
                  >
                    <rect
                      x={position.x}
                      y={position.y}
                      width={graph.nodeWidth}
                      height={graph.nodeHeight}
                      rx="10"
                      fill={selected ? '#12304a' : fill}
                      stroke={selected ? '#22d3ee' : stroke}
                      strokeWidth={selected ? 3 : 1.5}
                    />
                    <circle cx={position.x + 17} cy={position.y + 19} r="4" fill={stroke} />
                    <text x={position.x + 29} y={position.y + 23} fill="#f8fafc" fontSize="11" fontWeight="600">
                      {label.length > 23 ? `${label.slice(0, 20)}…` : label}
                    </text>
                    <text x={position.x + 12} y={position.y + 48} fill="#cbd5e1" fontSize="10">
                      {status}
                    </text>
                    <title>{`${node.type}: ${label} · ${status}`}</title>
                    <foreignObject x={position.x + 174} y={position.y + 40} width="20" height="20">
                      <div xmlns="http://www.w3.org/1999/xhtml" style={{ color: '#94a3b8' }}>
                        <Icon size={13} />
                      </div>
                    </foreignObject>
                  </g>
                )
              })}
            </svg>
          </div>
        )}
      </section>

      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.85fr)]">
        <div className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-5">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h3 className="font-semibold text-white">Component details</h3>
              <p className="mt-1 text-xs text-slate-500">Select a node in the map to inspect it.</p>
            </div>
            {selectedNode && (
              <button
                onClick={() => { setSelectedId(''); setBlastRadius(null) }}
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-800 hover:text-white"
                aria-label="Clear selected component"
              >
                <X size={16} />
              </button>
            )}
          </div>

          {selectedNode ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="break-all text-lg font-semibold text-white">{selectedNode.label || selectedNode.id}</p>
                  <p className="mt-1 break-all text-xs text-slate-500">{selectedNode.type} · {selectedNode.id}</p>
                </div>
                <StatusBadge status={selectedNode.status} />
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <Info label="Component type" value={selectedNode.type} />
                <Info label="Status" value={selectedNode.status || 'UNKNOWN'} />
                <Info label="Connected components" value={connectedNodes.length} />
                <Info label="Relationships" value={relatedEdges.length} />
              </div>
              <div className="mt-5">
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Connected components</h4>
                {connectedNodes.length ? (
                  <div className="space-y-2">
                    {relatedEdges.map((edge) => {
                      const otherId = edge.source === selectedId ? edge.target : edge.source
                      const other = allNodes.find((node) => node.id === otherId)
                      if (!other) return null
                      return (
                        <button
                          key={edge.id}
                          onClick={() => { setSelectedId(other.id); setBlastRadius(null) }}
                          className="flex w-full flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/60 p-3 text-left hover:border-cyan-500/40"
                        >
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-medium text-white">{other.label || other.id}</span>
                            <span className="mt-1 block text-[11px] text-slate-500">
                              {other.type} · {String(edge.relationship || 'RELATED').replaceAll('_', ' ')}
                            </span>
                          </span>
                          <StatusBadge status={other.status} />
                        </button>
                      )
                    })}
                  </div>
                ) : (
                  <p className="rounded-lg bg-slate-900 p-3 text-xs text-slate-500">No direct relationships found for this component.</p>
                )}
              </div>
              <button
                onClick={inspectBlastRadius}
                disabled={blastLoading}
                className="mt-4 inline-flex items-center gap-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/20 disabled:opacity-50"
              >
                <GitBranch size={14} />
                {blastLoading ? 'Calculating impact...' : 'Explore dependency blast radius'}
              </button>
              {blastRadius && (
                <div className="mt-3 rounded-lg border border-slate-700 bg-slate-900/70 p-3">
                  {blastRadius.error ? (
                    <p className="text-xs text-rose-300">{blastRadius.error}</p>
                  ) : (
                    <>
                      <p className="text-sm font-semibold text-white">
                        {blastRadius.affected_count ?? 0} potentially affected assets
                      </p>
                      <p className="mt-1 text-xs text-slate-400">
                        Impact: {blastRadius.potential_impact_level || 'UNKNOWN'} · Evidence strength: {blastRadius.confidence_score ?? '—'}%
                      </p>
                      {blastRadius.affected_assets?.length > 0 && (
                        <div className="mt-3 space-y-2">
                          {blastRadius.affected_assets.slice(0, 12).map((item) => (
                            <div key={item.id} className="text-xs text-slate-300">
                              {item.label} <span className="text-slate-500">· depth {item.depth}</span>
                            </div>
                          ))}
                        </div>
                      )}
                      <p className="mt-3 text-[10px] text-amber-400">
                        Potential graph impact only; it does not prove causation or failure probability.
                      </p>
                    </>
                  )}
                </div>
              )}
            </>
          ) : (
            <div className="flex min-h-44 flex-col items-center justify-center text-center">
              <CircleDot size={28} className="text-slate-600" />
              <p className="mt-3 text-sm text-slate-300">No component selected</p>
              <p className="mt-1 text-xs text-slate-500">Choose a node in the relationship map.</p>
            </div>
          )}
        </div>

        <div className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-5">
          <h3 className="font-semibold text-white">Relationship inventory</h3>
          <p className="mt-1 text-xs text-slate-500">Discovered connection types in the current topology.</p>
          {allEdges.length ? (
            <div className="mt-4 max-h-[440px] space-y-2 overflow-y-auto pr-1">
              {Object.entries(allEdges.reduce((counts, edge) => {
                const type = String(edge.relationship || 'RELATED').replaceAll('_', ' ')
                counts[type] = (counts[type] || 0) + 1
                return counts
              }, {})).sort((a, b) => b[1] - a[1]).map(([relationship, count]) => (
                <div key={relationship} className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/50 p-3">
                  <span className="text-xs text-slate-300">{relationship}</span>
                  <span className="rounded-md bg-cyan-500/10 px-2 py-1 text-xs font-semibold text-cyan-300">{count}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 rounded-lg bg-slate-900 p-4 text-xs text-slate-500">No relationships have been discovered yet.</p>
          )}
        </div>
      </section>

      <p className="text-[11px] text-slate-500">
        Relationships represent discovered infrastructure graph evidence. A connection alone does not establish operational causation.
      </p>
    </div>
  )
}

function Metric({ icon: Icon, label, value }) {
  return (
    <div className="cp-card rounded-xl border border-slate-800 bg-[#0b1424] p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-slate-400">{label}</p>
        <Icon size={17} className="text-cyan-400" />
      </div>
      <p className="mt-3 text-3xl font-bold text-white">{value}</p>
    </div>
  )
}

function Info({ label, value }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-1 break-all text-sm font-medium text-slate-200">{value ?? '—'}</p>
    </div>
  )
}

export default InfrastructureRelationships
