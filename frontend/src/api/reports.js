import http from './http'

export const getReportDashboard = (params) =>
  http.get('/reports/dashboard', { params })

export const downloadReport = (kind, params) =>
  http.get(`/reports/export/${kind}`, {
    params,
    responseType: 'blob',
    timeout: 60000,
  })
