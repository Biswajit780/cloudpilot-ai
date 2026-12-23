import { useEffect, useState } from 'react'
import { getHealth } from '../services/api'

const CHECK_INTERVAL = 10000

export default function useBackendConnection(enabled = true) {
  const [status, setStatus] = useState('CONNECTING')

  useEffect(() => {
    if (!enabled) {
      return undefined
    }

    let cancelled = false
    let timer = null
    let checking = false

    async function checkConnection() {
      if (cancelled || document.hidden || checking) return

      checking = true

      try {
        await getHealth()

        if (!cancelled) {
          setStatus('CONNECTED')
        }
      } catch {
        if (!cancelled) {
          setStatus('DISCONNECTED')
        }
      } finally {
        checking = false

        if (!cancelled && !document.hidden) {
          timer = setTimeout(checkConnection, CHECK_INTERVAL)
        }
      }
    }

    function handleVisibilityChange() {
      clearTimeout(timer)

      if (!document.hidden) {
        checkConnection()
      }
    }

    function handleOnline() {
      checkConnection()
    }

    function handleOffline() {
      clearTimeout(timer)
      setStatus('DISCONNECTED')
    }

    document.addEventListener('visibilitychange', handleVisibilityChange)
    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)

    checkConnection()

    return () => {
      cancelled = true
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', handleVisibilityChange)
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
    }
  }, [enabled])

  return status
}
