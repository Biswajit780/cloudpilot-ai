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

export function verifyMfaLogin(challengeToken, code) {
  return requestJSON('/auth/mfa/verify', {
    method: 'POST',
    body: JSON.stringify({
      challenge_token: challengeToken,
      code,
    }),
  })
}

export function getMfaStatus() {
  return requestJSON('/auth/mfa/status')
}

export function getAdminSession() {
  return requestJSON('/auth/me')
}

export function logoutAdmin() {
  return requestJSON('/auth/logout', {
    method: 'POST',
  })
}

export function loginGuest(accessKey) {
  return requestJSON('/auth/guest-login', {
    method: 'POST',
    body: JSON.stringify({ access_key: accessKey }),
  })
}

export function getGuests() {
  return requestJSON('/admin/guests')
}

export function createGuest(data) {
  return requestJSON('/admin/guests', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export function updateGuest(guestId, data) {
  return requestJSON(`/admin/guests/${encodeURIComponent(guestId)}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

export function revokeGuest(guestId) {
  return requestJSON(`/admin/guests/${encodeURIComponent(guestId)}/revoke`, {
    method: 'POST',
  })
}

export function regenerateGuestKey(guestId) {
  return requestJSON(`/admin/guests/${encodeURIComponent(guestId)}/regenerate-key`, {
    method: 'POST',
  })
}

export function getSessionSettings() {
  return requestJSON('/auth/session-settings')
}

export function updateSessionSettings(durationHours) {
  return requestJSON('/auth/session-settings', {
    method: 'PUT',
    body: JSON.stringify({ duration_hours: durationHours }),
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

export function getFleetCapacityIntelligence() {
  return requestJSON('/fleet/capacity-intelligence')
}

export function getServers() {
  return requestJSON('/servers')
}

export function getServerAvailabilityIntelligence() {
  return requestJSON('/servers/availability-intelligence')
}

export function getServerReliabilityIntelligence(slaTarget = 99.9) {
  return requestJSON(
    `/servers/reliability-intelligence?sla_target=${encodeURIComponent(slaTarget)}`,
  )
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
// Production observability
export function getObservabilitySummary() {
  return requestJSON('/observability/summary')
}

export function getSecurityAuditEvents(limit = 100, filters = {}) {
  if (typeof limit === 'object' && limit !== null) {
    filters = limit
    limit = 100
  }

  const params = new URLSearchParams({ limit: String(limit) })

  if (filters.event_type) params.set('event_type', filters.event_type)
  if (filters.outcome) params.set('outcome', filters.outcome)
  if (filters.severity) params.set('severity', filters.severity)
  if (filters.actor) params.set('actor', filters.actor.trim())

  return requestJSON(`/security/audit-events?${params.toString()}`)
}

export function searchCloudPilot(query) {
  const params = new URLSearchParams({ q: query })
  return requestJSON(`/search?${params.toString()}`)
}

// Infrastructure intelligence
export function getInfrastructureSummary() {
  return requestJSON('/infrastructure/summary')
}

export function getInfrastructureComponents(serverId = null, componentType = null) {
  const params = new URLSearchParams()
  if (serverId) params.set('server_id', serverId)
  if (componentType) params.set('component_type', componentType)
  const query = params.toString()
  return requestJSON(`/infrastructure/components${query ? `?${query}` : ''}`)
}

export function getInfrastructureChanges(limit = 100) {
  return requestJSON(`/infrastructure/changes?limit=${limit}`)
}

export function getInfrastructureTopology() {
  return requestJSON('/infrastructure/topology')
}


export function getInfrastructureDrift() {
  return requestJSON('/infrastructure/drift')
}

export function getInfrastructureHealth() {
  return requestJSON('/infrastructure/health')
}

export function getInfrastructureImpact(windowMinutes = 15) {
  return requestJSON(`/infrastructure/impact?window_minutes=${windowMinutes}`)
}

export function getInfrastructureBlastRadius(componentId, maxDepth = 4) {
  return requestJSON(
    `/infrastructure/blast-radius/${encodeURIComponent(componentId)}?max_depth=${maxDepth}`,
  )
}

// Container observability
export function getContainerSnapshots() {
  return requestJSON('/observability/containers')
}

export function getContainerDetail(containerId, serverId = null) {
  const params = new URLSearchParams()
  if (serverId) params.set('server_id', serverId)
  const query = params.toString()
  return requestJSON(
    `/observability/containers/${encodeURIComponent(containerId)}${query ? `?${query}` : ''}`,
  )
}

export function getContainerHistory(containerId, serverId = null, hours = 24) {
  const params = new URLSearchParams({ hours: String(hours) })
  if (serverId) params.set('server_id', serverId)
  return requestJSON(
    `/observability/containers/${encodeURIComponent(containerId)}/history?${params.toString()}`,
  )
}

export function getContainerIncidents(status = null, serverId = null) {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  if (serverId) params.set('server_id', serverId)
  const query = params.toString()
  return requestJSON(`/observability/container-incidents${query ? `?${query}` : ''}`)
}

export function acknowledgeContainerIncident(incidentId, acknowledgedBy) {
  return requestJSON(
    `/observability/container-incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'PUT',
      body: JSON.stringify({ acknowledged_by: acknowledgedBy }),
    },
  )
}

export function reopenContainerIncident(incidentId) {
  return requestJSON(
    `/observability/container-incidents/${encodeURIComponent(incidentId)}/acknowledgment`,
    { method: 'DELETE' },
  )
}

export function getContainerForecasts(serverId = null, hours = 24) {
  const params = new URLSearchParams({ hours: String(hours) })
  if (serverId) params.set('server_id', serverId)
  return requestJSON(`/observability/container-forecasts?${params.toString()}`)
}

export function getContainerCorrelations(windowMinutes = 15) {
  return requestJSON(
    `/observability/container-correlations?window_minutes=${windowMinutes}`,
  )
}


export function getOperationsIntelligence() {
  return requestJSON('/operations/intelligence')
}

export function getOperationsIntelligenceV4() {
  return requestJSON('/operations/intelligence/v4')
}

export function recordOperationsRecommendationOutcome(payload) {
  return requestJSON('/operations/intelligence/v4/recommendation-outcomes', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}


// User and Access Management
export function getRbacUsers() {
  return requestJSON('/admin/users')
}

export function createRbacUser(data) {
  return requestJSON('/admin/users', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export function deleteRbacUser(userId) {
  return requestJSON(`/admin/users/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
  })
}

export function updateRbacUser(userId, data) {
  return requestJSON(`/admin/users/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

export function setRbacUserStatus(userId, active) {
  return requestJSON(`/admin/users/${encodeURIComponent(userId)}/status`, {
    method: 'PUT',
    body: JSON.stringify({ active }),
  })
}

export function resetRbacUserPassword(userId, newPassword) {
  return requestJSON(`/admin/users/${encodeURIComponent(userId)}/reset-password`, {
    method: 'POST',
    body: JSON.stringify({ new_password: newPassword }),
  })
}

export function revokeRbacUserSessions(userId) {
  return requestJSON(`/admin/users/${encodeURIComponent(userId)}/sessions`, {
    method: 'DELETE',
  })
}

export function getRbacUserAuditEvents(userId) {
  return requestJSON(`/admin/users/${encodeURIComponent(userId)}/audit-events`)
}

// Recycle Bin — Super Admin operations
export function getRecycleBin() {
  return requestJSON('/admin/recycle-bin')
}

export function restoreRecycleBinUser(userId) {
  return requestJSON(`/admin/recycle-bin/users/${encodeURIComponent(userId)}/restore`, {
    method: 'POST',
  })
}

export function restoreRecycleBinGroup(groupId) {
  return requestJSON(`/admin/recycle-bin/groups/${encodeURIComponent(groupId)}/restore`, {
    method: 'POST',
  })
}

export function purgeRecycleBinUser(userId) {
  return requestJSON(`/admin/recycle-bin/users/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
  })
}

export function purgeRecycleBinGroup(groupId) {
  return requestJSON(`/admin/recycle-bin/groups/${encodeURIComponent(groupId)}`, {
    method: 'DELETE',
  })
}

// RBAC Groups
export function getRbacGroups() {
  return requestJSON('/admin/groups')
}

export function getRbacGroup(groupId) {
  return requestJSON(`/admin/groups/${encodeURIComponent(groupId)}`)
}

export function createRbacGroup(data) {
  return requestJSON('/admin/groups', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export function updateRbacGroup(groupId, data) {
  return requestJSON(`/admin/groups/${encodeURIComponent(groupId)}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
}

export function setRbacGroupStatus(groupId, active) {
  return requestJSON(`/admin/groups/${encodeURIComponent(groupId)}/status`, {
    method: 'PUT',
    body: JSON.stringify({ active }),
  })
}

export function deleteRbacGroup(groupId) {
  return requestJSON(`/admin/groups/${encodeURIComponent(groupId)}`, {
    method: 'DELETE',
  })
}

export function addRbacGroupMember(groupId, userId) {
  return requestJSON(`/admin/groups/${encodeURIComponent(groupId)}/members`, {
    method: 'POST',
    body: JSON.stringify({ user_id: userId }),
  })
}

export function removeRbacGroupMember(groupId, userId) {
  return requestJSON(
    `/admin/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(userId)}`,
    { method: 'DELETE' },
  )
}

// Account security
export function changeOwnPassword(currentPassword, newPassword) {
  return requestJSON('/auth/change-password', {
    method: 'POST',
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  })
}


export function startMfaEnrollment() {
  return requestJSON('/auth/mfa/enroll', {
    method: 'POST',
  })
}

export function confirmMfaEnrollment(code) {
  return requestJSON('/auth/mfa/confirm', {
    method: 'POST',
    body: JSON.stringify({ code }),
  })
}

export function getMfaEnforcement() {
  return requestJSON('/auth/mfa/enforcement')
}

export function updateMfaEnforcement(enabled) {
  return requestJSON('/auth/mfa/enforcement', {
    method: 'PUT',
    body: JSON.stringify({ enabled }),
  })
}
