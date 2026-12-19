const API_BASE_URL = '/api'

async function requestJSON(endpoint, options = {}) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  })

  if (!response.ok) {
    throw new Error(
      `API request failed: ${response.status} ${response.statusText}`,
    )
  }

  return response.json()
}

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
export function getIncidents() {
  return requestJSON('/incidents')
}

export function acknowledgeIncident(incidentId, acknowledgedBy) {
  return requestJSON(
    `/incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'PUT',
      body: JSON.stringify({
        acknowledged_by: acknowledgedBy,
      }),
    },
  )
}

export function reopenIncident(incidentId) {
  return requestJSON(
    `/incidents/${encodeURIComponent(incidentId)}/acknowledgment`,
    {
      method: 'DELETE',
    },
  )
}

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
    {
      method: 'POST',
    },
  )
}

export async function getServerIncidentCorrelations() {
  return requestJSON('/server-incidents/correlations')
}

export function acknowledgeServerIncident(incidentId, acknowledgedBy) {
  return requestJSON(
    `/server-incidents/${encodeURIComponent(incidentId)}/acknowledge`,
    {
      method: 'PUT',
      body: JSON.stringify({
        acknowledged_by: acknowledgedBy,
      }),
    },
  )
}

export function reopenServerIncident(incidentId) {
  return requestJSON(
    `/server-incidents/${encodeURIComponent(incidentId)}/acknowledgment`,
    {
      method: 'DELETE',
    },
  )
}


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
      body: JSON.stringify({
        acknowledged_by: acknowledgedBy,
      }),
    },
  )
}
