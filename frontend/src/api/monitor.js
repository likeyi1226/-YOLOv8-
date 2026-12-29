import axios from 'axios'

const aiHttp = axios.create({
  baseURL: '/ai',
  timeout: 20000,
})

export const startMonitor = (payload) => aiHttp.post('/monitor/start', payload)
export const stopMonitor = (cameraId) => aiHttp.post(`/monitor/stop/${cameraId}`)
export const getMonitorStatus = (cameraId) =>
  aiHttp.get(`/monitor/status/${cameraId}`)
export const getMonitorEvents = (cameraId) =>
  aiHttp.get(`/monitor/events/${cameraId}`)

export function monitorStreamUrl(cameraId, key) {
  return `/ai/monitor/stream/${cameraId}?t=${key}`
}

export function monitorSnapshotUrl(cameraId) {
  return `/ai/monitor/snapshot/${cameraId}?t=${Date.now()}`
}
