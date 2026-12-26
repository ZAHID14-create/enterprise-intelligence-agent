const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

export function buildApiUrl(path) {
  return `${API_BASE}${path}`
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  const resp = await fetch(buildApiUrl(path), { ...options, headers })
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`
    try {
      const err = await resp.json()
      if (err?.detail) detail = err.detail
    } catch {
      // keep default message
    }
    throw new Error(detail)
  }
  return resp.json()
}

export const api = {
  getHealth: () => request('/api/health'),
  getOverview: () => request('/api/overview'),
  getSqlSchema: () => request('/api/database/schema'),

  startResearch: (payload) =>
    request('/api/research/start', { method: 'POST', body: JSON.stringify(payload) }),
  getResearch: (id) => request(`/api/research/${encodeURIComponent(id)}`),
  cancelResearch: (id) =>
    request(`/api/research/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  getHistory: (limit = 50) => request(`/api/research/history?limit=${limit}`),
  getPdfExportUrl: (id) => buildApiUrl(`/api/research/${encodeURIComponent(id)}/export/pdf`),

  uploadDocument: (file) => {
    const form = new FormData()
    form.append('file', file)
    return request('/api/documents/upload', { method: 'POST', body: form })
  },
  listDocuments: () => request('/api/documents'),
  deleteDocument: (id) =>
    request(`/api/documents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  searchKnowledge: (payload) =>
    request('/api/knowledge/search', { method: 'POST', body: JSON.stringify(payload) }),

  runEvaluation: (payload = { use_ragas_if_available: true }) =>
    request('/api/evaluation/run', { method: 'POST', body: JSON.stringify(payload) }),
  listEvaluations: (limit = 25) => request(`/api/evaluation/results?limit=${limit}`),

  getSettings: () => request('/api/settings'),
  updateSettings: (payload) =>
    request('/api/settings', { method: 'PUT', body: JSON.stringify(payload) }),
}

/**
 * Subscribe to structured SSE events for a research investigation.
 * Returns a cleanup function that closes the EventSource connection.
 */
export function subscribeResearchStream(researchId, onEvent, onError, onEnd) {
  const es = new EventSource(buildApiUrl(`/api/research/${encodeURIComponent(researchId)}/stream`))
  const eventTypes = [
    'plan_created',
    'task_started',
    'tool_selected',
    'tool_completed',
    'observation_received',
    'verification_completed',
    'task_completed',
    'report_generated',
    'research_completed',
    'research_failed',
    'error',
  ]

  for (const type of eventTypes) {
    es.addEventListener(type, (evt) => {
      try {
        const parsed = JSON.parse(evt.data)
        onEvent(type, parsed)
      } catch {
        // ignore malformed frame
      }
    })
  }

  es.addEventListener('stream_end', () => {
    es.close()
    if (onEnd) onEnd()
  })

  es.onerror = (err) => {
    if (es.readyState === EventSource.CLOSED) return
    if (onError) onError(err)
  }

  return () => es.close()
}
