import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  BrainCircuit,
  Clock,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  Network,
} from 'lucide-react'
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend } from 'chart.js'
import { Line } from 'react-chartjs-2'

import {
  getOperationsIntelligence,
  getOperationsIntelligenceV4,
  recordOperationsRecommendationOutcome,
} from '../services/api'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend)

const OUTCOMES = ['HELPFUL', 'NOT_HELPFUL', 'COMPLETED', 'DEFERRED', 'REJECTED']

function MetricCard({ title, value, detail, icon: Icon, tone = 'text-cyan-300' }) {
  return (
    <div className="cp-card p-5">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-slate-400">{title}</p>
        <Icon size={20} className={tone} />
      </div>
      <p className="mt-3 text-3xl font-bold text-white">{value ?? 0}</p>
      {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
    </div>
  )
}

function Panel({ title, subtitle, children }) {
  return (
    <section className="cp-card min-w-0 space-y-4 p-5">
      <div>
        <h3 className="font-bold text-white">{title}</h3>
        {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

function Empty({ children = 'No records available.' }) {
  return <p className="rounded-lg bg-slate-900/70 p-4 text-sm text-slate-500">{children}</p>
}

function formatDate(value) {
  if (!value) return 'Not available'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Not available' : date.toLocaleString()
}

function OperationsIntelligence() {
  const [v4, setV4] = useState(null)
  const [v3, setV3] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [outcomeKey, setOutcomeKey] = useState('')
  const [outcome, setOutcome] = useState('HELPFUL')
  const [notes, setNotes] = useState('')
  const [recordedBy, setRecordedBy] = useState('')
  const [saving, setSaving] = useState(false)
  const [actionMessage, setActionMessage] = useState('')

  const load = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true)
    try {
      const [v4Result, v3Result] = await Promise.all([
        getOperationsIntelligenceV4(),
        getOperationsIntelligence(),
      ])
      setV4(v4Result)
      setV3(v3Result)
      setError('')
    } catch (err) {
      setError(err.message || 'Unable to load Operations Intelligence.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    const initial = setTimeout(() => load(), 0)
    const interval = setInterval(() => load(), 30000)
    return () => {
      clearTimeout(initial)
      clearInterval(interval)
    }
  }, [load])

  const recommendations = v3?.recommendations || []
  const outcomes = useMemo(
    () => v4?.recommendation_outcomes?.records || [],
    [v4]
  )
  const timeline = v4?.lifecycle?.timeline || []
  const patterns = v4?.recurrence?.patterns || []
  const impacts = v4?.service_impact?.impacted_service_edges || []
  const forecasts = v4?.predictive_risk?.alerts || []
  const snapshots = useMemo(
    () => v4?.risk_trend?.snapshots || [],
    [v4]
  )

  const outcomeSummary = useMemo(() => {
    return outcomes.reduce((summary, item) => {
      summary[item.outcome] = (summary[item.outcome] || 0) + 1
      return summary
    }, {})
  }, [outcomes])

  const chartData = useMemo(() => ({
    labels: snapshots.map((item) => {
      const date = new Date(item.recorded_at)
      return Number.isNaN(date.getTime())
        ? item.recorded_at
        : date.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
    }),
    datasets: [{
      label: 'Operational risk',
      data: snapshots.map((item) => item.score),
      borderColor: '#38bdf8',
      backgroundColor: 'rgba(56, 189, 248, 0.18)',
      pointBackgroundColor: '#38bdf8',
      pointBorderColor: '#e0f2fe',
      pointHoverBackgroundColor: '#ffffff',
      pointHoverBorderColor: '#38bdf8',
      borderWidth: 3,
      pointRadius: 5,
      pointHoverRadius: 7,
      tension: 0.25,
      fill: true,
    }],
  }), [snapshots])

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { labels: { color: '#cbd5e1' } } },
    scales: {
      x: { ticks: { color: '#94a3b8', maxRotation: 45 }, grid: { color: 'rgba(148,163,184,0.10)' } },
      y: { min: 0, max: 100, ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.10)' } },
    },
  }

  async function saveOutcome(event) {
    event.preventDefault()
    if (!outcomeKey.trim()) {
      setActionMessage('Select a recommendation first.')
      return
    }

    setSaving(true)
    setActionMessage('')
    try {
      await recordOperationsRecommendationOutcome({
        recommendation_key: outcomeKey,
        outcome,
        notes,
        recorded_by: recordedBy.trim() || 'admin',
      })
      setNotes('')
      setActionMessage('Recommendation outcome saved.')
      await load()
    } catch (err) {
      setActionMessage(err.message || 'Unable to save recommendation outcome.')
    } finally {
      setSaving(false)
    }
  }

  if (loading && !v4) {
    return (
      <div className="cp-card flex min-h-64 items-center justify-center gap-3 text-slate-400">
        <RefreshCw size={20} className="animate-spin" />
        Loading Operations Intelligence...
      </div>
    )
  }

  if (error && !v4) {
    return (
      <div className="cp-card space-y-4 p-6">
        <p role="alert" className="text-sm text-rose-400">{error}</p>
        <button onClick={() => load(true)} className="cp-button">Retry</button>
      </div>
    )
  }

  const risk = v3?.risk || {}
  const lifecycle = v4?.lifecycle || {}
  const predictive = v4?.predictive_risk || {}

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <BrainCircuit className="text-cyan-300" size={25} />
            <h2 className="text-2xl font-bold text-white">Operations Intelligence</h2>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Unified operational risk, incident lifecycle, recurrence and investigation intelligence.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Generated: {formatDate(v4?.generated_at)}
          </p>
        </div>
        <button
          onClick={() => load(true)}
          disabled={refreshing}
          className="cp-button flex items-center justify-center gap-2 disabled:opacity-50"
        >
          <RefreshCw size={16} className={refreshing ? 'animate-spin' : ''} />
          Refresh intelligence
        </button>
      </div>

      {error && <p role="alert" className="text-sm text-amber-300">{error} Showing the last successful result.</p>}

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <MetricCard title="Operational risk" value={`${risk.score ?? '—'}/100`} detail={risk.level || 'Risk level unavailable'} icon={ShieldAlert} tone="text-amber-300" />
        <MetricCard title="Active incidents" value={lifecycle.active_count} detail={`${lifecycle.incident_count ?? 0} retained incident records`} icon={AlertTriangle} tone="text-red-300" />
        <MetricCard title="Confirmed recurrence patterns" value={patterns.filter((item) => item.recurrence_confirmed).length} detail={`${patterns.length} patterns in 30 days`} icon={TrendingUp} tone="text-orange-300" />
        <MetricCard title="Active forecast alerts" value={predictive.active_forecast_alerts} detail="Leading indicators, not probabilities" icon={Activity} tone="text-cyan-300" />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Operational risk trend" subtitle={v4?.risk_trend?.window || 'Stored risk snapshots'}>
          {snapshots.length ? (
            <div className="h-72">
              <Line data={chartData} options={chartOptions} />
            </div>
          ) : (
            <Empty>No historical risk snapshots have been stored yet.</Empty>
          )}
        </Panel>

        <Panel title="Predictive operational risk" subtitle={predictive.interpretation}>
          {forecasts.length ? (
            <div className="space-y-2">
              {forecasts.map((item, index) => (
                <div key={item.alert_id || item.id || `${item.server_id}-${index}`} className="rounded-lg bg-slate-900 p-3">
                  <div className="flex flex-wrap justify-between gap-2">
                    <p className="text-sm font-semibold text-white">{item.component || item.metric || item.title || 'Forecast alert'}</p>
                    <span className="text-xs font-bold text-amber-300">{item.severity || item.level || 'ACTIVE'}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{item.message || item.description || item.hostname || 'Forecast indicator detected.'}</p>
                  <p className="mt-1 text-[11px] text-slate-500">{item.server_id || ''}</p>
                </div>
              ))}
            </div>
          ) : (
            <Empty>No active forecast indicators.</Empty>
          )}
          {Object.entries(predictive.severity_summary || {}).length > 0 && (
            <div className="flex flex-wrap gap-2">
              {Object.entries(predictive.severity_summary).map(([severity, count]) => (
                <span key={severity} className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-300">{severity}: {count}</span>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Unified incident lifecycle" subtitle={`${lifecycle.timeline_count ?? 0} events across retained incident sources`}>
          {timeline.length ? (
            <div className="max-h-[34rem] space-y-2 overflow-y-auto pr-1">
              {timeline.map((item, index) => (
                <div key={item.event_id || `${item.source}-${item.incident_id}-${index}`} className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-cyan-300">{item.event_type}</span>
                    <span className="text-[11px] text-slate-500">{formatDate(item.created_at)}</span>
                  </div>
                  <p className="mt-1 text-sm text-slate-200">{item.message}</p>
                  <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500">
                    <span>{item.source}</span>
                    <span>{item.component || 'Unknown component'}</span>
                    <span>{item.severity || 'Unclassified'}</span>
                    {item.actor && <span>By {item.actor}</span>}
                  </div>
                  <p className="mt-1 break-all text-[10px] text-slate-600">{item.incident_id}</p>
                </div>
              ))}
            </div>
          ) : (
            <Empty>No retained lifecycle events were found.</Empty>
          )}
        </Panel>

        <Panel title="Recurring failure patterns" subtitle={`Separate incident records evaluated over ${v4?.recurrence?.window_days ?? 30} days`}>
          {patterns.length ? (
            <div className="space-y-3">
              {patterns.map((item, index) => (
                <div key={`${item.identity}-${item.component}-${index}`} className="rounded-lg bg-slate-900 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-white">{item.component}</p>
                    <span className={`rounded-full px-2 py-1 text-[10px] font-bold ${item.recurrence_confirmed ? 'bg-red-500/10 text-red-300' : 'bg-slate-700 text-slate-300'}`}>
                      {item.recurrence_confirmed ? 'RECURRENCE CONFIRMED' : 'REPEATED RECORDS'}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-slate-400">{item.pattern}</p>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    <p className="text-slate-400">Incidents: <strong className="text-white">{item.incident_count}</strong></p>
                    <p className="text-slate-400">Active: <strong className="text-white">{item.active_count}</strong></p>
                  </div>
                  {item.recovered_then_recurred_pairs?.map((pair) => (
                    <p key={`${pair.previous_incident_id}-${pair.next_incident_id}`} className="mt-2 text-[11px] text-amber-300">
                      Recurred after {pair.gap_hours} hours
                    </p>
                  ))}
                  <p className="mt-2 text-[11px] text-slate-500">First: {formatDate(item.first_seen)} · Last: {formatDate(item.last_seen)}</p>
                </div>
              ))}
            </div>
          ) : (
            <Empty>No repeated incident patterns found in this window.</Empty>
          )}
          <p className="text-[11px] text-slate-500">{v4?.recurrence?.method}</p>
        </Panel>
      </div>

      <Panel title="Service dependency exposure" subtitle="Services connected to servers with active incidents through discovered TARGETS topology relationships">
        {impacts.length ? (
          <div className="grid gap-3 md:grid-cols-2">
            {impacts.map((item, index) => (
              <div key={`${item.service_node}-${item.server_node}-${index}`} className="rounded-lg bg-slate-900 p-4">
                <div className="flex items-center gap-2">
                  <Network size={17} className="text-cyan-300" />
                  <p className="font-semibold text-white">{item.service}</p>
                </div>
                <p className="mt-2 text-xs text-slate-400">Connected server: {item.server || item.server_id}</p>
                <p className="mt-1 text-[11px] text-slate-500">{item.evidence}</p>
                <p className="mt-2 text-[11px] text-amber-300">Exposure indicated; service impact and causation are not confirmed.</p>
              </div>
            ))}
          </div>
        ) : (
          <Empty>No discovered service dependency edges currently match active affected servers.</Empty>
        )}
        <p className="text-[11px] text-slate-500">
          {v4?.service_impact?.active_affected_server_count ?? 0} active affected servers · {v4?.service_impact?.limitations?.join(' ') || ''}
        </p>
      </Panel>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Investigation recommendations" subtitle="Advisory actions from the existing recommendation engine">
          {recommendations.length ? (
            <div className="space-y-3">
              {recommendations.map((item, index) => (
                <div key={`${item.title}-${index}`} className="rounded-lg bg-slate-900 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-white">{item.title}</p>
                    <span className="text-[10px] font-bold text-amber-300">{item.priority}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{item.reason}</p>
                  {item.steps?.length > 0 && (
                    <ol className="mt-2 list-decimal space-y-1 pl-4 text-xs text-slate-300">
                      {item.steps.map((step, stepIndex) => <li key={stepIndex}>{step}</li>)}
                    </ol>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <Empty>No recommendations are currently available.</Empty>
          )}
        </Panel>

        <Panel title="Recommendation effectiveness" subtitle="Manually record outcomes; these do not automatically change incidents or execute remediation">
          <form onSubmit={saveOutcome} className="space-y-3">
            <label className="block text-xs text-slate-400">
              Recommendation
              <select value={outcomeKey} onChange={(event) => setOutcomeKey(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-white">
                <option value="">Select a recommendation</option>
                {recommendations.map((item, index) => (
                  <option key={`${item.title}-${index}`} value={item.title}>{item.title}</option>
                ))}
              </select>
            </label>
            <label className="block text-xs text-slate-400">
              Outcome
              <select value={outcome} onChange={(event) => setOutcome(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-white">
                {OUTCOMES.map((value) => <option key={value} value={value}>{value.replaceAll('_', ' ')}</option>)}
              </select>
            </label>
            <label className="block text-xs text-slate-400">
              Recorded by
              <input value={recordedBy} onChange={(event) => setRecordedBy(event.target.value)} maxLength={120} placeholder="Engineer or operator" className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-white" />
            </label>
            <label className="block text-xs text-slate-400">
              Notes
              <textarea value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={2000} rows={3} placeholder="What happened after this recommendation?" className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-white" />
            </label>
            <button type="submit" disabled={saving || !outcomeKey} className="cp-button w-full disabled:opacity-50">
              {saving ? 'Saving outcome...' : 'Save recommendation outcome'}
            </button>
            {actionMessage && <p role="status" className="text-xs text-cyan-300">{actionMessage}</p>}
          </form>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {OUTCOMES.map((value) => (
              <div key={value} className="rounded-lg bg-slate-900 p-3">
                <p className="text-[10px] text-slate-500">{value.replaceAll('_', ' ')}</p>
                <p className="mt-1 text-xl font-bold text-white">{outcomeSummary[value] || 0}</p>
              </div>
            ))}
          </div>

          {outcomes.length > 0 && (
            <div className="max-h-56 space-y-2 overflow-y-auto">
              {outcomes.slice(0, 20).map((item) => (
                <div key={item.outcome_id} className="rounded-lg bg-slate-900 p-3">
                  <div className="flex flex-wrap justify-between gap-2">
                    <p className="text-xs font-semibold text-white">{item.recommendation_key}</p>
                    <span className="text-[10px] font-bold text-cyan-300">{item.outcome}</span>
                  </div>
                  {item.notes && <p className="mt-1 text-xs text-slate-400">{item.notes}</p>}
                  <p className="mt-1 text-[10px] text-slate-600">{item.recorded_by || 'admin'} · {formatDate(item.created_at)}</p>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <Panel title="Operational intelligence limitations">
        <ul className="list-disc space-y-2 pl-5 text-xs leading-relaxed text-slate-400">
          {(v4?.limitations || []).map((item, index) => <li key={index}>{item}</li>)}
          <li>Service dependency edges indicate exposure, not confirmed impact or causation.</li>
          <li>Recommendations are advisory. No remediation is executed automatically.</li>
        </ul>
      </Panel>

      <p className="flex items-center gap-2 text-[11px] text-slate-600">
        <Clock size={13} /> Automatically refreshed every 30 seconds.
      </p>
    </div>
  )
}

export default OperationsIntelligence
