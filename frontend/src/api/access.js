import http from './http'

export const listAccessRegistrations = (params) =>
  http.get('/access-registrations', { params })
export const createAccessRegistration = (data) =>
  http.post('/access-registrations', data)
export const reviewAccessRegistration = (id, data) =>
  http.post(`/access-registrations/${id}/review`, data)
export const cancelAccessRegistration = (id) =>
  http.post(`/access-registrations/${id}/cancel`)
export const checkinAccessRegistration = (id) =>
  http.post(`/access-registrations/${id}/checkin`)
export const checkoutAccessRegistration = (id) =>
  http.post(`/access-registrations/${id}/checkout`)
