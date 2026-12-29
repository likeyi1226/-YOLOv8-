import http from './http'

export const listRectifications = (params) =>
  http.get('/rectifications', { params })
export const getRectification = (id) => http.get(`/rectifications/${id}`)
export const assignRectification = (id, data) =>
  http.put(`/rectifications/${id}/assign`, data)
export const startRectification = (id, data = {}) =>
  http.post(`/rectifications/${id}/start`, data)
export const submitRectification = (id, data) =>
  http.post(`/rectifications/${id}/submit`, data)
export const reviewRectification = (id, data) =>
  http.post(`/rectifications/${id}/review`, data)
