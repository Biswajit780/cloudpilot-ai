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