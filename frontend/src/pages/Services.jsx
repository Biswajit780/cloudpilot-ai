import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Globe,
  History,
  LoaderCircle,
  Pencil,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  WifiOff,
  X,
} from 'lucide-react'

import {
  getServices,
  createService,
  updateService,
  deleteService,
  checkService,
  getServiceHistory,
  getServiceIncidents,
  getServiceIncidentTimeline,
} from '../services/api'

const inputClass =
  'mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white outline-none focus:border-cyan-500'

function StatusBadge({ status }) {
  const styles = {
    UP: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    DOWN: 'border-red-500/20 bg-red-500/10 text-red-400',
    UNKNOWN: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
    ACTIVE: 'border-red-500/20 bg-red-500/10 text-red-400',
    RECOVERED: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
    RESOLVED: 'border-cyan-500/20 bg-cyan-500/10 text-cyan-400',
  }

  const value = status || 'UNKNOWN'

  return (
    <span className={`inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${styles[value] || styles.UNKNOWN}`}>
      {value}
    </span>
  )
}

function formatDate(value) {
  if (!value) return 'Never'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

function formatLatency(value) {
  if (value === null || value === undefined) return '—'
  return `${Number(value).toFixed(1)} ms`
}

const emptyForm = {
  name: '',
  url: '',
  interval_seconds: 60,
  timeout_seconds: 10,
  expected_status_code: 200,
}

function ServiceForm({ initial, onSave, onClose, saving }) {
  const [form, setForm] = useState(initial || emptyForm)
  const [error, setError] = useState('')

  function change(field, value) {
    setForm((current) => ({ ...current, [field]: value }))
  }

  async function submit(event) {
    event.preventDefault()
    setError('')

    try {
      await onSave({
        ...form,
        interval_seconds: Number(form.interval_seconds),
        timeout_seconds: Number(form.timeout_seconds),
        expected_status_code: Number(form.expected_status_code),
      })
    } catch (err) {
      setError(err.message || 'Unable to save service.')
    }
  }

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center overflow-y-auto bg-black/70 p-4">
      <form
        onSubmit={submit}
        className="my-auto w-full max-w-xl rounded-2xl border border-slate-700 bg-[#0b1424] p-6 shadow-2xl"
      >
        <div className="mb-6 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-white">
              {initial?.service_id ? 'Edit monitored service' : 'Add monitored service'}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Configure an HTTP or HTTPS availability check.
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white" aria-label="Close form">
            <X size={19} />
          </button>
        </div>

        <div className="space-y-4">
          <label className="block text-xs text-slate-400">
            Service name
            <input required maxLength={100} value={form.name} onChange={(e) => change('name', e.target.value)} placeholder="Production API" className={inputClass} />
          </label>

          <label className="block text-xs text-slate-400">
            Service URL
            <input required type="url" maxLength={2048} value={form.url} onChange={(e) => change('url', e.target.value)} placeholder="https://example.com/health" className={inputClass} />
          </label>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <label className="block text-xs text-slate-400">
              Check interval (seconds)
              <input required type="number" min="30" max="3600" value={form.interval_seconds} onChange={(e) => change('interval_seconds', e.target.value)} className={inputClass} />
            </label>

            <label className="block text-xs text-slate-400">
              Timeout (seconds)
              <input required type="number" min="1" max="30" step="0.5" value={form.timeout_seconds} onChange={(e) => change('timeout_seconds', e.target.value)} className={inputClass} />
            </label>

            <label className="block text-xs text-slate-400">
              Expected HTTP status
              <input required type="number" min="100" max="599" value={form.expected_status_code} onChange={(e) => change('expected_status_code', e.target.value)} className={inputClass} />
            </label>
          </div>
        </div>

        {error && (
          <div role="alert" className="mt-4 rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2 text-sm text-red-400">
            {error}
          </div>
        )}

        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800">
            Cancel
          </button>
          <button disabled={saving} type="submit" className="flex items-center gap-2 rounded-lg bg-cyan-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50">
            {saving && <LoaderCircle size={15} className="animate-spin" />}
            Save service
          </button>
        </div>
      </form>
    </div>
  )
}

function ServiceCard({ service, onEdit, onDelete, onCheck, onToggle, checking }) {
  return (
    <article className="cp-card min-w-0 p-5">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <div className="rounded-xl bg-blue-500/10 p-3 text-blue-400">
            <Globe size={22} />
          </div>
          <div className="min-w-0">
            <h3 className="truncate font-semibold text-white">{service.name}</h3>
            <p className="mt-1 truncate text-xs text-slate-500" title={service.url}>{service.url}</p>
          </div>
        </div>
        <StatusBadge status={service.last_status} />
      </div>

      <div className="mb-5 grid grid-cols-2 gap-3">
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
          <p className="text-xs text-slate-500">Response time</p>
          <p className="mt-1 font-semibold text-white">{formatLatency(service.last_response_time_ms)}</p>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
          <p className="text-xs text-slate-500">Last checked</p>
          <p className="mt-1 text-sm font-semibold text-white">{service.last_checked_at ? formatDate(service.last_checked_at) : 'Not checked'}</p>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
          <p className="text-xs text-slate-500">Check interval</p>
          <p className="mt-1 font-semibold text-white">{service.interval_seconds}s</p>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
          <p className="text-xs text-slate-500">Expected status</p>
          <p className="mt-1 font-semibold text-white">{service.expected_status_code}</p>
        </div>
      </div>

      <div className="mb-4 flex items-center justify-between text-xs">
        <span className="text-slate-400">
          {service.enabled ? 'Monitoring enabled' : 'Monitoring disabled'}
        </span>
        <button
          type="button"
          onClick={() => onToggle(service)}
          className={`rounded-full px-3 py-1 font-semibold ${service.enabled ? 'bg-emerald-500/10 text-emerald-400' : 'bg-slate-700 text-slate-300'}`}
        >
          {service.enabled ? 'Disable' : 'Enable'}
        </button>
      </div>

      <div className="flex flex-wrap gap-2 border-t border-slate-800 pt-4">
        <button type="button" disabled={!service.enabled || checking} onClick={() => onCheck(service)} className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-400 hover:bg-cyan-500/20 disabled:opacity-40">
          {checking ? <LoaderCircle size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Check now
        </button>
        <button type="button" onClick={() => onEdit(service)} title="Edit service" className="rounded-lg border border-slate-700 p-2 text-slate-400 hover:bg-slate-800 hover:text-white">
          <Pencil size={15} />
        </button>
        <button type="button" onClick={() => onDelete(service)} title="Delete service" className="rounded-lg border border-red-500/20 p-2 text-red-400 hover:bg-red-500/10">
          <Trash2 size={15} />
        </button>
      </div>
    </article>
  )
}

function Services() {
  const [services, setServices] = useState([])
  const [incidents, setIncidents] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [saving, setSaving] = useState(false)
  const [checkingId, setCheckingId] = useState(null)
  const [historyService, setHistoryService] = useState(null)
  const [history, setHistory] = useState([])
  const [timeline, setTimeline] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setRefreshing(true)

    try {
      const [serviceData, incidentData] = await Promise.all([
        getServices(),
        getServiceIncidents(),
      ])

      setServices(serviceData.services || [])
      setIncidents(incidentData.incidents || [])
      setError('')
    } catch (err) {
      setError(err.message || 'Unable to load service monitoring data.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    const initialLoad = setTimeout(() => loadData(), 0)
    const refreshTimer = setInterval(() => loadData(true), 30000)

    return () => {
      clearTimeout(initialLoad)
      clearInterval(refreshTimer)
    }
  }, [loadData])

  async function saveService(data) {
    setSaving(true)

    try {
      if (editing?.service_id) {
        await updateService(editing.service_id, data)
      } else {
        await createService(data)
      }

      setFormOpen(false)
      setEditing(null)
      await loadData(true)
    } finally {
      setSaving(false)
    }
  }

  async function toggleService(service) {
    try {
      await updateService(service.service_id, { enabled: !service.enabled })
      await loadData(true)
    } catch (err) {
      setError(err.message || 'Unable to update monitoring state.')
    }
  }

  async function removeService(service) {
    if (!window.confirm(`Delete "${service.name}" and its monitoring history?`)) return

    try {
      await deleteService(service.service_id)

      if (historyService?.service_id === service.service_id) {
        setHistoryService(null)
        setHistory([])
      }

      await loadData(true)
    } catch (err) {
      setError(err.message || 'Unable to delete service.')
    }
  }

  async function runCheck(service) {
    setCheckingId(service.service_id)
    setError('')

    try {
      const result = await checkService(service.service_id)
      await loadData(true)

      if (result.action === 'CREATED') {
        setError('An outage incident was created after consecutive failed checks.')
      }
    } catch (err) {
      setError(err.message || 'Manual health check failed.')
    } finally {
      setCheckingId(null)
    }
  }

  async function openHistory(service) {
    setHistoryService(service)
    setTimeline(null)
    setDetailError('')
    setDetailLoading(true)

    try {
      const data = await getServiceHistory(service.service_id, 50)
      setHistory(data.history || [])
    } catch (err) {
      setDetailError(err.message || 'Unable to load health history.')
    } finally {
      setDetailLoading(false)
    }
  }

  async function openTimeline(incident) {
    setTimeline({ loading: true, incident })
    setDetailError('')

    try {
      const data = await getServiceIncidentTimeline(incident.incident_id)
      setTimeline({ ...data, loading: false })
    } catch (err) {
      setTimeline(null)
      setDetailError(err.message || 'Unable to load incident timeline.')
    }
  }

  const upCount = services.filter((item) => item.last_status === 'UP').length
  const downCount = services.filter((item) => item.last_status === 'DOWN').length
  const enabledCount = services.filter((item) => Boolean(item.enabled)).length
  const activeCount = incidents.filter((item) => item.status === 'ACTIVE').length

  if (loading) {
    return (
      <div className="cp-card flex min-h-64 items-center justify-center text-slate-400">
        <LoaderCircle size={22} className="mr-3 animate-spin text-cyan-400" />
        Loading service monitoring...
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-2xl font-bold text-white">Service Monitoring</h2>
          <p className="mt-1 text-sm text-slate-400">
            HTTP/HTTPS availability, response time and outage tracking.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => loadData()} disabled={refreshing} className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2.5 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50">
            <RefreshCw size={15} className={refreshing ? 'animate-spin' : ''} />
            Refresh
          </button>
          <button type="button" onClick={() => { setEditing(null); setFormOpen(true) }} className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400">
            <Plus size={17} />
            Add service
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-lg border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-300">
          <AlertTriangle size={17} className="mt-0.5 shrink-0" />
          <span>{error}</span>
          <button type="button" onClick={() => setError('')} className="ml-auto" aria-label="Dismiss message"><X size={16} /></button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {[
          { label: 'Total services', value: services.length, icon: Globe, color: 'text-cyan-400' },
          { label: 'Available', value: upCount, icon: CheckCircle2, color: 'text-emerald-400' },
          { label: 'Unavailable', value: downCount, icon: WifiOff, color: 'text-red-400' },
          { label: 'Active incidents', value: activeCount, icon: ShieldAlert, color: 'text-amber-400' },
        ].map((item) => {
          const Icon = item.icon
          return (
            <div key={item.label} className="cp-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400">{item.label}</span>
                <Icon size={19} className={item.color} />
              </div>
              <p className="mt-3 text-2xl font-bold text-white">{item.value}</p>
            </div>
          )
        })}
      </div>

      <section>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-semibold text-white">Monitored services</h3>
          <span className="text-xs text-slate-500">{enabledCount} enabled</span>
        </div>

        {services.length === 0 ? (
          <div className="cp-card flex min-h-64 flex-col items-center justify-center p-8 text-center">
            <Globe size={34} className="mb-4 text-slate-500" />
            <h3 className="font-semibold text-white">No services registered</h3>
            <p className="mt-2 max-w-sm text-sm text-slate-400">
              Add an HTTP or HTTPS endpoint to start monitoring availability and response time.
            </p>
            <button type="button" onClick={() => { setEditing(null); setFormOpen(true) }} className="mt-5 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950">
              Add your first service
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            {services.map((service) => (
              <div key={service.service_id}>
                <ServiceCard
                  service={service}
                  checking={checkingId === service.service_id}
                  onEdit={(item) => {
                    setEditing(item)
                    setFormOpen(true)
                  }}
                  onDelete={removeService}
                  onCheck={runCheck}
                  onToggle={toggleService}
                />
                <button type="button" onClick={() => openHistory(service)} className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg border border-slate-800 py-2 text-xs text-slate-400 hover:border-cyan-500/30 hover:text-cyan-400">
                  <History size={14} />
                  View health history
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="cp-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-800 p-5">
          <div>
            <h3 className="font-semibold text-white">Service incidents</h3>
            <p className="mt-1 text-xs text-slate-500">Outage detection and recovery timeline</p>
          </div>
          <ShieldAlert size={20} className="text-amber-400" />
        </div>

        {incidents.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No service incidents recorded.
          </div>
        ) : (
          <div className="divide-y divide-slate-800">
            {incidents.map((incident) => (
              <div key={incident.incident_id} className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-white">{incident.service_name}</span>
                    <StatusBadge status={incident.status} />
                    <span className="text-xs text-slate-500">{incident.severity}</span>
                  </div>
                  <p className="mt-1 text-sm text-slate-400">{incident.message}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Started: {formatDate(incident.first_observed)}
                    {incident.resolved_at ? ` · Resolved: ${formatDate(incident.resolved_at)}` : ''}
                  </p>
                </div>
                <button type="button" onClick={() => openTimeline(incident)} className="shrink-0 rounded-lg border border-slate-700 px-3 py-2 text-xs font-semibold text-cyan-400 hover:bg-slate-800">
                  View timeline
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <Activity size={14} />
        <span>Background checks run according to each service's configured interval.</span>
        <span>·</span>
        <span>Enabled services: {enabledCount}</span>
      </div>

      {formOpen && (
        <ServiceForm
          initial={editing}
          saving={saving}
          onClose={() => { setFormOpen(false); setEditing(null) }}
          onSave={saveService}
        />
      )}

      {(historyService || timeline) && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-black/70 p-4">
          <div className="my-auto max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-700 bg-[#0b1424]">
            <div className="sticky top-0 flex items-center justify-between border-b border-slate-800 bg-[#0b1424] p-5">
              <div>
                <h3 className="font-semibold text-white">
                  {historyService ? `Health history · ${historyService.name}` : 'Incident timeline'}
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  {historyService ? 'Recent HTTP availability checks' : 'Chronological incident events'}
                </p>
              </div>
              <button type="button" onClick={() => { setHistoryService(null); setTimeline(null); setDetailError('') }} className="rounded-lg p-2 text-slate-400 hover:bg-slate-800" aria-label="Close details">
                <X size={19} />
              </button>
            </div>

            <div className="p-5">
              {detailLoading || timeline?.loading ? (
                <div className="flex justify-center py-12 text-slate-400">
                  <LoaderCircle size={22} className="animate-spin" />
                </div>
              ) : detailError ? (
                <p role="alert" className="text-sm text-red-400">{detailError}</p>
              ) : historyService ? (
                history.length === 0 ? (
                  <p className="py-8 text-center text-sm text-slate-500">No health checks recorded yet.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[600px] text-left text-sm">
                      <thead className="text-xs uppercase text-slate-500">
                        <tr>
                          <th className="pb-3 pr-4">Checked at</th>
                          <th className="pb-3 pr-4">Status</th>
                          <th className="pb-3 pr-4">HTTP code</th>
                          <th className="pb-3 pr-4">Latency</th>
                          <th className="pb-3">Error</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800">
                        {history.map((item) => (
                          <tr key={item.check_id}>
                            <td className="py-3 pr-4 text-xs text-slate-400">{formatDate(item.checked_at)}</td>
                            <td className="py-3 pr-4"><StatusBadge status={item.status} /></td>
                            <td className="py-3 pr-4 text-slate-300">{item.http_status_code ?? '—'}</td>
                            <td className="py-3 pr-4 text-slate-300">{formatLatency(item.response_time_ms)}</td>
                            <td className="max-w-48 truncate py-3 text-xs text-red-400" title={item.error_message || ''}>{item.error_message || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )
              ) : timeline ? (
                <div>
                  <div className="mb-5 rounded-lg border border-slate-800 bg-slate-900/50 p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={timeline.incident?.status} />
                      <span className="text-xs text-slate-500">{timeline.incident?.severity}</span>
                    </div>
                    <p className="mt-2 text-sm text-white">{timeline.incident?.message}</p>
                    <p className="mt-2 text-xs text-slate-500">
                      First observed: {formatDate(timeline.incident?.first_observed)}
                    </p>
                  </div>

                  <div className="space-y-4">
                    {(timeline.events || []).map((event) => (
                      <div key={event.event_id} className="flex gap-3">
                        <div className="mt-1 rounded-full bg-cyan-500/10 p-2 text-cyan-400">
                          <Clock size={14} />
                        </div>
                        <div>
                          <p className="text-sm font-semibold text-white">{event.event_type}</p>
                          <p className="mt-1 text-sm text-slate-400">{event.message}</p>
                          <p className="mt-1 text-xs text-slate-500">{formatDate(event.created_at)}</p>
                        </div>
                      </div>
                    ))}
                    {timeline.events?.length === 0 && (
                      <p className="text-sm text-slate-500">No timeline events found.</p>
                    )}
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default Services
