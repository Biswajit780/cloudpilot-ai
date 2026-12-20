import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Bell, Search, Menu, LogOut, Wifi, WifiOff,
  LoaderCircle, CheckCheck, Check, X
} from 'lucide-react'

import {
  getNotifications,
  markNotificationRead,
  markAllNotificationsRead,
} from '../services/api'

function Header({
  title,
  onMobileMenu,
  onLogout,
  username,
  backendStatus = 'CONNECTING',
  onNavigate,
}) {
  const [isOpen, setIsOpen] = useState(false)
  const [notifications, setNotifications] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const panelRef = useRef(null)

  const refreshNotifications = useCallback(async () => {
    try {
      const result = await getNotifications()

      setNotifications(result.notifications || [])
      setUnreadCount(result.unread_count || 0)
      setError('')
    } catch {
      setError('Unable to load notifications.')
    }
  }, [])

  useEffect(() => {
    let timer

    const poll = async () => {
      if (document.visibilityState === 'visible') {
        await refreshNotifications()
      }

      timer = window.setTimeout(poll, 10000)
    }

    poll()

    return () => window.clearTimeout(timer)
  }, [refreshNotifications])

  useEffect(() => {
    if (!isOpen) return undefined

    function handleOutsideClick(event) {
      if (
        panelRef.current &&
        !panelRef.current.contains(event.target)
      ) {
        setIsOpen(false)
      }
    }

    function handleEscape(event) {
      if (event.key === 'Escape') {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handleOutsideClick)
    document.addEventListener('keydown', handleEscape)

    return () => {
      document.removeEventListener('mousedown', handleOutsideClick)
      document.removeEventListener('keydown', handleEscape)
    }
  }, [isOpen])

  const toggleNotifications = async () => {
    const nextOpen = !isOpen
    setIsOpen(nextOpen)

    if (nextOpen) {
      setLoading(true)
      await refreshNotifications()
      setLoading(false)
    }
  }

  const handleMarkRead = async (notificationId) => {
    try {
      await markNotificationRead(notificationId)
      await refreshNotifications()
    } catch {
      setError('Unable to update notification.')
    }
  }

  const handleMarkAllRead = async () => {
    try {
      await markAllNotificationsRead()
      await refreshNotifications()
    } catch {
      setError('Unable to mark notifications as read.')
    }
  }

  const severityClass = (severity) => {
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

  return (
    <header className="flex h-20 items-center justify-between border-b border-slate-800 bg-[#0b1424] px-5 md:px-8">
      <div className="flex items-center gap-3">
        <button
          onClick={onMobileMenu}
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 lg:hidden"
          aria-label="Open navigation"
        >
          <Menu size={21} />
        </button>

        <div>
          <h2 className="text-lg font-semibold text-white">{title}</h2>
          <p className="text-xs text-slate-500">
            CloudPilot AI / {title}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3 md:gap-5">
        <div className="hidden items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-400 sm:flex">
          <Search size={15} />
          <span>Search coming soon</span>
        </div>

        <div className="relative" ref={panelRef}>
          <button
            onClick={toggleNotifications}
            className="relative rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
            aria-label="Notifications"
            aria-expanded={isOpen}
            aria-haspopup="dialog"
          >
            <Bell size={19} />

            {unreadCount > 0 && (
              <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
                {unreadCount > 99 ? '99+' : unreadCount}
              </span>
            )}
          </button>

          {isOpen && (
            <div
              role="dialog"
              aria-label="Notification center"
              className="absolute right-0 z-50 mt-3 w-[min(360px,calc(100vw-2rem))] overflow-hidden rounded-xl border border-slate-700 bg-[#111d30] shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-slate-700 px-4 py-3">
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    Notifications
                  </h3>
                  <p className="text-xs text-slate-400">
                    {unreadCount} unread
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  {unreadCount > 0 && (
                    <button
                      onClick={handleMarkAllRead}
                      title="Mark all as read"
                      className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-cyan-400"
                    >
                      <CheckCheck size={17} />
                    </button>
                  )}

                  <button
                    onClick={() => setIsOpen(false)}
                    aria-label="Close notifications"
                    className="rounded-lg p-2 text-slate-400 hover:bg-slate-700 hover:text-white"
                  >
                    <X size={17} />
                  </button>
                </div>
              </div>

              {error && (
                <p role="alert" className="px-4 py-3 text-xs text-red-400">
                  {error}
                </p>
              )}

              <div className="max-h-[420px] overflow-y-auto">
                {loading ? (
                  <div className="flex justify-center py-10">
                    <LoaderCircle className="animate-spin text-cyan-400" />
                  </div>
                ) : notifications.length === 0 ? (
                  <div className="px-4 py-10 text-center">
                    <Bell className="mx-auto mb-3 text-slate-600" size={28} />
                    <p className="text-sm text-slate-300">
                      No notifications yet
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      New alerts will appear here.
                    </p>
                  </div>
                ) : (
                  notifications.map((notification) => (
                    <div
                      key={notification.notification_id}
                      className={`border-b border-slate-800 px-4 py-3 transition hover:bg-slate-800/50 ${
                        notification.is_read ? 'opacity-70' : 'bg-slate-800/20'
                      }`}
                    >
                      <div className="flex items-start gap-3">
                        <span
                          className={`mt-0.5 rounded-md border px-2 py-1 text-[10px] font-semibold ${severityClass(notification.severity)}`}
                        >
                          {notification.severity}
                        </span>

                        <div className="min-w-0 flex-1">
                          <button
                            onClick={() => {
                              setIsOpen(false)
                              if (!notification.is_read) {
                                markNotificationRead(
                                  notification.notification_id,
                                ).catch(() => {})
                              }
                              onNavigate?.(
                                notification.source_type === 'FORECAST_ALERT'
                                  ? 'Forecasting'
                                  : 'Incidents',
                              )
                            }}
                            className="text-left text-sm font-medium text-white hover:text-cyan-400"
                          >
                            {notification.title}
                          </button>

                          <p className="mt-1 break-words text-xs leading-5 text-slate-400">
                            {notification.message}
                          </p>

                          <p className="mt-2 text-[10px] text-slate-500">
                            {new Date(notification.created_at).toLocaleString()}
                          </p>
                        </div>

                        {!notification.is_read && (
                          <button
                            onClick={() => handleMarkRead(notification.notification_id)}
                            title="Mark as read"
                            aria-label="Mark notification as read"
                            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-700 hover:text-cyan-400"
                          >
                            <Check size={16} />
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>

              <div className="border-t border-slate-700 px-4 py-2">
                <button
                  onClick={() => {
                    setIsOpen(false)
                    onNavigate?.('Notification Center')
                  }}
                  className="w-full rounded-lg px-3 py-2 text-center text-xs font-semibold text-cyan-400 hover:bg-slate-800"
                >
                  Open Notification Center
                </button>
              </div>
            </div>
          )}
        </div>

        <div
          className="hidden items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-400 sm:flex"
          title={`Backend status: ${backendStatus}`}
          role="status"
          aria-live="polite"
        >
          {backendStatus === 'CONNECTED' ? (
            <Wifi size={15} className="text-green-400" />
          ) : backendStatus === 'DISCONNECTED' ? (
            <WifiOff size={15} className="text-red-400" />
          ) : (
            <LoaderCircle size={15} className="animate-spin text-amber-400" />
          )}

          <span className={`text-xs ${
            backendStatus === 'CONNECTED'
              ? 'text-green-400'
              : backendStatus === 'DISCONNECTED'
                ? 'text-red-400'
                : 'text-amber-400'
          }`}>
            API {backendStatus}
          </span>
        </div>

        {username && (
          <span className="hidden max-w-32 truncate text-xs text-slate-400 xl:block">
            {username}
          </span>
        )}

        <button
          onClick={onLogout}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-red-500/40 hover:bg-red-500/10 hover:text-red-400"
          aria-label="Log out"
          title="Log out"
        >
          <LogOut size={16} />
          <span className="hidden sm:inline">Logout</span>
        </button>
      </div>
    </header>
  )
}

export default Header