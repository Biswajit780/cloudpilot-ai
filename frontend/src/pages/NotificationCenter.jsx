import { useCallback, useEffect, useState } from 'react'
import {
  Check, CheckCheck, Trash2, RefreshCw,
  LoaderCircle, AlertTriangle, Settings, ChevronDown,
} from 'lucide-react'

import CloudPilotEmptyState from '../components/CloudPilotEmptyState'

import {
  getNotifications,
  getNotificationPreferences,
  updateNotificationPreferences,
  markNotificationRead,
  markAllNotificationsRead,
  deleteNotification,
  clearReadNotifications,
} from '../services/api'

const PAGE_SIZE = 20

const SEVERITIES = [
  'CRITICAL', 'HIGH', 'MEDIUM', 'WARNING', 'INFO', 'LOW',
]

const SOURCES = [
  { value: '', label: 'All sources' },
  { value: 'SERVER_INCIDENT', label: 'Server incidents' },
  { value: 'FORECAST_ALERT', label: 'Forecast alerts' },
  { value: 'SERVICE_INCIDENT', label: 'Service incidents' },
]

function severityClass(severity) {
  switch (severity) {
    case 'CRITICAL':
      return 'border-red-500/30 bg-red-500/10 text-red-400'
    case 'HIGH':
      return 'border-orange-500/30 bg-orange-500/10 text-orange-400'
    case 'MEDIUM':
    case 'WARNING':
      return 'border-amber-500/30 bg-amber-500/10 text-amber-400'
    default:
      return 'border-cyan-500/30 bg-cyan-500/10 text-cyan-400'
  }
}

function NotificationCenter({ onNavigate }) {
  const [notifications, setNotifications] = useState([])
  const [preferences, setPreferences] = useState(SEVERITIES)
  const [unreadCount, setUnreadCount] = useState(0)
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [hasMore, setHasMore] = useState(false)
  const [severity, setSeverity] = useState('')
  const [sourceType, setSourceType] = useState('')
  const [readStatus, setReadStatus] = useState('all')
  const [showPreferences, setShowPreferences] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const loadNotifications = useCallback(async (
    nextOffset = 0,
    append = false,
  ) => {
    setLoading(true)
    setError('')

    try {
      const result = await getNotifications({
        limit: PAGE_SIZE,
        offset: nextOffset,
        unreadOnly: readStatus === 'unread',
        readOnly: readStatus === 'read',
        severity,
        sourceType,
      })

      setError('')
      setNotifications((current) =>
        append
          ? [...current, ...(result.notifications || [])]
          : result.notifications || [],
      )
      setUnreadCount(result.unread_count || 0)
      setTotal(result.total || 0)
      setHasMore(Boolean(result.has_more))
      setOffset(nextOffset + (result.notifications || []).length)
    } catch (err) {
      setError(err.message || 'Unable to load notifications.')
    } finally {
      setLoading(false)
    }
  }, [readStatus, severity, sourceType])


  useEffect(() => {
    let cancelled = false

    async function fetchNotifications() {
      try {
        const result = await getNotifications({
          limit: PAGE_SIZE,
          offset: 0,
          unreadOnly: readStatus === 'unread',
          readOnly: readStatus === 'read',
          severity,
          sourceType,
        })

        if (cancelled) return

        setError('')
        setNotifications(result.notifications || [])
        setUnreadCount(result.unread_count || 0)
        setTotal(result.total || 0)
        setHasMore(Boolean(result.has_more))
        setOffset((result.notifications || []).length)
      } catch (err) {
        if (!cancelled) {
          setError(err.message || 'Unable to load notifications.')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    fetchNotifications()

    return () => {
      cancelled = true
    }
  }, [readStatus, severity, sourceType])

  useEffect(() => {
    let cancelled = false

    async function fetchPreferences() {
      try {
        const result = await getNotificationPreferences()

        if (!cancelled) {
          setPreferences(result.enabled_severities || SEVERITIES)
        }
      } catch {
        if (!cancelled) {
          setError('Unable to load notification preferences.')
        }
      }
    }

    fetchPreferences()

    return () => {
      cancelled = true
    }
  }, [])

  async function handleMarkRead(id) {
    try {
      await markNotificationRead(id)
      await loadNotifications(0, false)
    } catch {
      setError('Unable to mark notification as read.')
    }
  }

  async function handleMarkAllRead() {
    try {
      await markAllNotificationsRead()
      await loadNotifications(0, false)
    } catch {
      setError('Unable to mark notifications as read.')
    }
  }

  async function handleDelete(id) {
    try {
      await deleteNotification(id)
      await loadNotifications(0, false)
    } catch {
      setError('Unable to delete notification.')
    }
  }

  async function handleClearRead() {
    if (!window.confirm('Delete all read notifications?')) return

    try {
      await clearReadNotifications()
      await loadNotifications(0, false)
    } catch {
      setError('Unable to clear read notifications.')
    }
  }

  async function handleSavePreferences() {
    setSaving(true)
    setError('')

    try {
      const result = await updateNotificationPreferences(preferences)
      setPreferences(result.enabled_severities || preferences)
      await loadNotifications(0, false)
    } catch (err) {
      setError(err.message || 'Unable to save preferences.')
    } finally {
      setSaving(false)
    }
  }

  function togglePreference(value) {
    setPreferences((current) => {
      if (current.includes(value)) {
        if (current.length === 1) return current
        return current.filter((item) => item !== value)
      }

      return [...current, value]
    })
  }

  function navigateToNotification(notification) {
    const page = notification.source_type === 'FORECAST_ALERT'
      ? 'Forecasting'
      : 'Incidents'

    if (!notification.is_read) {
      markNotificationRead(notification.notification_id).catch(() => {})
    }

    onNavigate?.(page)
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">
            Notification Center
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Monitor and manage infrastructure alerts.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => loadNotifications(0, false)}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw size={15} />
            Refresh
          </button>

          <button
            onClick={() => setShowPreferences((value) => !value)}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800"
          >
            <Settings size={15} />
            Preferences
            <ChevronDown size={14} />
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="cp-card">
          <p className="text-xs text-slate-400">Total matching notifications</p>
          <p className="mt-2 text-2xl font-bold text-white">{total}</p>
        </div>
        <div className="cp-card">
          <p className="text-xs text-slate-400">Unread notifications</p>
          <p className="mt-2 text-2xl font-bold text-cyan-400">
            {unreadCount}
          </p>
        </div>
        <div className="cp-card">
          <p className="text-xs text-slate-400">Displayed</p>
          <p className="mt-2 text-2xl font-bold text-white">
            {notifications.length}
          </p>
        </div>
      </div>

      {showPreferences && (
        <div className="cp-card space-y-4">
          <h3 className="font-semibold text-white">
            Severity preferences
          </h3>
          <p className="text-xs text-slate-400">
            Select which severity levels appear in your notification lists.
            Notifications remain stored even when a severity is disabled.
          </p>

          <div className="flex flex-wrap gap-3">
            {SEVERITIES.map((item) => (
              <label
                key={item}
                className="flex cursor-pointer items-center gap-2 text-sm text-slate-300"
              >
                <input
                  type="checkbox"
                  checked={preferences.includes(item)}
                  onChange={() => togglePreference(item)}
                  className="accent-cyan-500"
                />
                {item}
              </label>
            ))}
          </div>

          <button
            onClick={handleSavePreferences}
            disabled={saving}
            className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Save preferences'}
          </button>
        </div>
      )}

      <div className="cp-card flex flex-wrap items-end gap-4">
        <label className="min-w-36 flex-1">
          <span className="mb-2 block text-xs text-slate-400">Severity</span>
          <select
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
          >
            <option value="">All severities</option>
            {SEVERITIES.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>

        <label className="min-w-40 flex-1">
          <span className="mb-2 block text-xs text-slate-400">Source</span>
          <select
            value={sourceType}
            onChange={(event) => setSourceType(event.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
          >
            {SOURCES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>

        <label className="min-w-36 flex-1">
          <span className="mb-2 block text-xs text-slate-400">Read status</span>
          <select
            value={readStatus}
            onChange={(event) => setReadStatus(event.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
          >
            <option value="all">All notifications</option>
            <option value="unread">Unread only</option>
            <option value="read">Read only</option>
          </select>
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-400">
          {notifications.length} of {total} matching notifications
        </p>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleMarkAllRead}
            disabled={unreadCount === 0}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40"
          >
            <CheckCheck size={15} />
            Mark all read
          </button>

          <button
            onClick={handleClearRead}
            className="flex items-center gap-2 rounded-lg border border-red-500/30 px-3 py-2 text-xs text-red-400 hover:bg-red-500/10"
          >
            <Trash2 size={15} />
            Clear read
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-400">
          {error}
        </div>
      )}

      <div className="space-y-3">
        {loading && notifications.length === 0 ? (
          <div className="cp-card flex items-center justify-center py-12 text-slate-400">
            <LoaderCircle className="mr-3 animate-spin" size={20} />
            Loading notifications...
          </div>
        ) : notifications.length === 0 ? (
          error ? (
            <CloudPilotEmptyState
              variant="empty"
              title="Unable to load notifications"
              description={error}
              actionLabel="Retry"
              onAction={() => loadNotifications(0, false)}
            />
          ) : (
            <CloudPilotEmptyState
              variant="filtered"
              title="No matching notifications"
              description="Try changing the filters or severity preferences."
            />
          )
        ) : (
          notifications.map((notification) => (
            <article
              key={notification.notification_id}
              className={`cp-card flex flex-wrap items-start gap-4 ${
                notification.is_read ? 'opacity-70' : ''
              }`}
            >
              <span className={`rounded-md border px-2 py-1 text-[10px] font-bold ${severityClass(notification.severity)}`}>
                {notification.severity}
              </span>

              <button
                onClick={() => navigateToNotification(notification)}
                className="min-w-0 flex-1 text-left"
              >
                <h3 className="text-sm font-semibold text-white">
                  {notification.title}
                </h3>
                <p className="mt-1 break-words text-sm leading-6 text-slate-400">
                  {notification.message}
                </p>
                <p className="mt-2 text-xs text-slate-500">
                  {notification.source_type.replaceAll('_', ' ')}
                  {' · '}
                  {new Date(notification.created_at).toLocaleString()}
                </p>
              </button>

              <div className="flex gap-1">
                {!notification.is_read && (
                  <button
                    onClick={() => handleMarkRead(notification.notification_id)}
                    title="Mark as read"
                    aria-label="Mark notification as read"
                    className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-cyan-400"
                  >
                    <Check size={17} />
                  </button>
                )}

                <button
                  onClick={() => handleDelete(notification.notification_id)}
                  title="Delete notification"
                  aria-label="Delete notification"
                  className="rounded-lg p-2 text-slate-400 hover:bg-red-500/10 hover:text-red-400"
                >
                  <Trash2 size={17} />
                </button>
              </div>
            </article>
          ))
        )}
      </div>

      {hasMore && (
        <div className="flex justify-center">
          <button
            onClick={() => loadNotifications(offset, true)}
            disabled={loading}
            className="rounded-lg border border-slate-700 px-5 py-2.5 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
          >
            {loading ? 'Loading...' : 'Load more notifications'}
          </button>
        </div>
      )}

      {loading && notifications.length > 0 && (
        <p className="text-center text-xs text-slate-500">
          Loading...
        </p>
      )}

      <div className="flex items-center justify-center gap-2 text-xs text-slate-500">
        <AlertTriangle size={13} />
        Notification history is retained for up to 90 days.
      </div>
    </section>
  )
}

export default NotificationCenter
