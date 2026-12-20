const API_BASE_URL = '/api'

function getCookie(name) {
  const prefix = `${name}=`
  const cookie = document.cookie
    .split('; ')
    .find((item) => item.startsWith(prefix))

  return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : null
}

async function requestJSON(endpoint, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  }

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrfToken = getCookie('cp_csrf')

    if (csrfToken) {
      headers['X-CSRF-Token'] = csrfToken
    }
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    method,
    credentials: 'include',
    headers,
  })

  if (!response.ok) {
    let message = `API request failed: ${response.status} ${response.statusText}`

    try {
      const error = await response.json()
      message = error.detail || message
    } catch {
      // Keep the default error message.
    }

    const apiError = new Error(message)
    apiError.status = response.status
    throw apiError
  }

  if (response.status === 204) {
    return null
  }

  return response.json()
}

// Authentication
export function loginAdmin(username, password) {
  return requestJSON('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

export function getAdminSession() {
  return requestJSON('/auth/me')
}

export function logoutAdmin() {
  return requestJSON('/auth/logout', {
    method: 'POST',
  })
}

// General
export function getHealth() {
  return requestJSON('/health')
}

export function getMetrics() {
  return requestJSON('/metrics')
}

export function getLogSummary() {
  return requestJSON('/logs/summary')
}

export function getRecentLogs(limit = 50) {
  return requestJSON(`/logs/recent?limit=${limit}`)
}

export function analyzeLogs() {
  return requestJSON('/logs/analyze', {
    method: 'POST',
  })
}

// Incidents
export function getIncidents() {
  return requestJSON('/incidents')
}

export function acknowledgeIncident(incidentId, acknowledgedBy) {
  return requestJSON(
    `/incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'PUT',
      body: JSON.stringify({ acknowledged_by: acknowledgedBy }),
    },
  )
}

export function reopenIncident(incidentId) {
  return requestJSON(
    `/incidents/${encodeURIComponent(incidentId)}/acknowledgment`,
    { method: 'DELETE' },
  )
}

// Servers
export function getServers() {
  return requestJSON('/servers')
}

export function updateServerMetadata(serverId, metadata) {
  return requestJSON(
    `/servers/${encodeURIComponent(serverId)}/metadata`,
    {
      method: 'PUT',
      body: JSON.stringify(metadata),
    },
  )
}

export function getServerMetrics(serverId, limit = 50) {
  return requestJSON(
    `/servers/${encodeURIComponent(serverId)}/metrics?limit=${limit}`,
  )
}

export function getServerInfrastructure(serverId) {
  return requestJSON(
    `/servers/${encodeURIComponent(serverId)}/infrastructure`,
  )
}

export function getServerNetworkTraffic(serverId, limit = 100) {
  return requestJSON(
    `/servers/${encodeURIComponent(serverId)}/network-traffic?limit=${limit}`,
  )
}

export function getServerNetworkDiagnostics(serverId, limit = 100) {
  return requestJSON(
    `/servers/${encodeURIComponent(serverId)}/network-diagnostics?limit=${limit}`,
  )
}

export function getServerPrediction(serverId) {
  return requestJSON(
    `/servers/${encodeURIComponent(serverId)}/prediction`,
  )
}

export function getServerIncidents() {
  return requestJSON('/server-incidents')
}

export function analyzeServerIncident(incidentId) {
  return requestJSON(
    `/server-incidents/${encodeURIComponent(incidentId)}/analyze`,
    { method: 'POST' },
  )
}

export function getServerIncidentCorrelations() {
  return requestJSON('/server-incidents/correlations')
}

export function acknowledgeServerIncident(incidentId, acknowledgedBy) {
  return requestJSON(
    `/server-incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'PUT',
      body: JSON.stringify({ acknowledged_by: acknowledgedBy }),
    },
  )
}

export function reopenServerIncident(incidentId) {
  return requestJSON(
    `/server-incidents/${encodeURIComponent(incidentId)}/acknowledgment`,
    { method: 'DELETE' },
  )
}

// Forecasting
export function getForecastSummary() {
  return requestJSON('/forecast/summary')
}

export function getForecastHistory(serverId = null, hours = 24) {
  const params = new URLSearchParams({ hours: String(hours) })

  if (serverId) {
    params.set('server_id', serverId)
  }

  return requestJSON(`/forecast/history?${params.toString()}`)
}

export function getForecastAlerts(status = null) {
  const params = new URLSearchParams()

  if (status) {
    params.set('status', status)
  }

  const query = params.toString()
  return requestJSON(`/forecast/alerts${query ? `?${query}` : ''}`)
}

export function acknowledgeForecastAlert(alertId, acknowledgedBy) {
  return requestJSON(
    `/forecast/alerts/${encodeURIComponent(alertId)}/acknowledge`,
    {
      method: 'PUT',
      body: JSON.stringify({ acknowledged_by: acknowledgedBy }),
    },
  )
}


// Service availability monitoring
export function getServices(enabledOnly = false) {
  const params = new URLSearchParams()
  if (enabledOnly) params.set('enabled_only', 'true')
  const query = params.toString()
  return requestJSON(`/services${query ? `?${query}` : ''}`)
}

export function createService(data) {
  return requestJSON('/services', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export function updateService(serviceId, data) {
  return requestJSON(`/services/${encodeURIComponent(serviceId)}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

export function deleteService(serviceId) {
  return requestJSON(`/services/${encodeURIComponent(serviceId)}`, {
    method: 'DELETE',
  })
}

export function checkService(serviceId) {
  return requestJSON(`/services/${encodeURIComponent(serviceId)}/check`, {
    method: 'POST',
  })
}

export function getServiceHistory(serviceId, limit = 50) {
  const params = new URLSearchParams({ limit: String(limit) })
  return requestJSON(
    `/services/${encodeURIComponent(serviceId)}/history?${params.toString()}`,
  )
}

export function getServiceIncidents(activeOnly = false) {
  const params = new URLSearchParams()
  if (activeOnly) params.set('active_only', 'true')
  const query = params.toString()
  return requestJSON(`/services/incidents${query ? `?${query}` : ''}`)
}

export function getServiceIncidentTimeline(incidentId) {
  return requestJSON(
    `/services/incidents/${encodeURIComponent(incidentId)}/timeline`,
  )
}
// Notifications
export function getNotifications({
  limit = 50,
  offset = 0,
  unreadOnly = false,
  readOnly = false,
  severity = '',
  sourceType = '',
} = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
    unread_only: String(unreadOnly),
    read_only: String(readOnly),
  })

  if (severity) params.set('severity', severity)
  if (sourceType) params.set('source_type', sourceType)

  return requestJSON(`/notifications?${params.toString()}`)
}

export function getNotificationPreferences() {
  return requestJSON('/notifications/preferences')
}

export function updateNotificationPreferences(enabledSeverities) {
  return requestJSON('/notifications/preferences', {
    method: 'PUT',
    body: JSON.stringify({
      enabled_severities: enabledSeverities,
    }),
  })
}

export function markNotificationRead(notificationId) {
  return requestJSON(
    `/notifications/${encodeURIComponent(notificationId)}/read`,
    { method: 'POST' },
  )
}

export function markAllNotificationsRead() {
  return requestJSON('/notifications/read-all', {
    method: 'POST',
  })
}

export function deleteNotification(notificationId) {
  return requestJSON(
    `/notifications/${encodeURIComponent(notificationId)}`,
    { method: 'DELETE' },
  )
}

export function clearReadNotifications() {
  return requestJSON('/notifications/read', {
    method: 'DELETE',
  })
}