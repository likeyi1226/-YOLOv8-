import http from './http'

export const listRules = (params) => http.get('/detect-rules', { params })
export const createRule = (data) => http.post('/detect-rules', data)
export const updateRule = (id, data) => http.put(`/detect-rules/${id}`, data)
export const deleteRule = (id) => http.delete(`/detect-rules/${id}`)
