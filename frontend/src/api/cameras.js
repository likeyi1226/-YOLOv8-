import http from './http'

export const listCameras = (params) => http.get('/cameras', { params })
export const createCamera = (data) => http.post('/cameras', data)
export const updateCamera = (id, data) => http.put(`/cameras/${id}`, data)
export const deleteCamera = (id) => http.delete(`/cameras/${id}`)
