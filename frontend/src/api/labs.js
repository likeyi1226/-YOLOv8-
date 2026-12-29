import http from './http'

export const listLabs = (params) => http.get('/labs', { params })
export const createLab = (data) => http.post('/labs', data)
export const updateLab = (id, data) => http.put(`/labs/${id}`, data)
export const disableLab = (id) => http.delete(`/labs/${id}`)
