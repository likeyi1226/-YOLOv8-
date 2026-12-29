import http from './http'

export const listPointRules = () => http.get('/points/rules')
export const updatePointRule = (id, data) =>
  http.put(`/points/rules/${id}`, data)
export const listStudentPoints = (params) =>
  http.get('/points/students', { params })
export const getPointsSummary = () => http.get('/points/summary')
export const listPointLedger = (params) =>
  http.get('/points/ledger', { params })
export const getMyPoints = () => http.get('/points/me')
export const settleOverduePoints = () => http.post('/points/settle-overdue')
