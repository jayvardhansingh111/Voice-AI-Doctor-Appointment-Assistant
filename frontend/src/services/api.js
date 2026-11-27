// All traffic goes through the Vite proxy (dev) or the same origin (prod).
// Set VITE_BACKEND_URL only if the API lives on another host. Never put secrets here.
const BASE = (import.meta.env.VITE_BACKEND_URL || '').replace(/\/$/, '')

export function wsUrl(path) {
  if (BASE) return BASE.replace(/^http/, 'ws') + path
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${window.location.host}${path}`
}

async function request(path, options) {
  let res
  try {
    res = await fetch(BASE + path, options)
  } catch {
    throw new Error('Cannot reach the server. Is the backend running on port 8000?')
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try { detail = (await res.json()).detail || detail } catch { /* keep default */ }
    throw new Error(detail)
  }
  return res.json()
}

export const api = {
  stats: () => request('/api/stats'),
  doctors: () => request('/api/doctors'),
  appointments: () => request('/api/appointments'),
  health: () => request('/api/health'),
  cancelAppointment: (id) => request(`/api/appointments/${id}/cancel`, { method: 'POST' }),
}
