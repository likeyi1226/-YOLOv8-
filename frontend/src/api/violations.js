import http from './http'

export const listViolations = (params) => http.get('/violations', { params })
export const getViolation = (id) => http.get(`/violations/${id}`)
export const confirmViolation = (id, data) =>
  http.put(`/violations/${id}/confirm`, data)
export const ignoreViolation = (id, data) =>
  http.put(`/violations/${id}/ignore`, data)
