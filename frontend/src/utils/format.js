export const roleLabels = {
  admin: '系统管理员',
  lab_admin: '实验室管理员',
  student: '学生',
}

export const ppeOptions = [
  { value: 'goggles', label: '护目镜' },
  { value: 'glove', label: '手套' },
  { value: 'mask', label: '口罩' },
  { value: 'shoes', label: '防护鞋' },
  { value: 'helmet', label: '安全帽' },
  { value: 'coat', label: '实验服' },
]

export const ppeLabelMap = Object.fromEntries(
  ppeOptions.map((item) => [item.value, item.label]),
)

export function formatTime(value) {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 19)
}

export function toTimeString(value) {
  if (!value) return '08:00:00'
  const text = String(value)
  return text.length === 5 ? `${text}:00` : text.slice(0, 8)
}

export function getErrorMessage(error, fallback = '操作失败，请稍后重试') {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || '参数校验失败').join('；')
  }
  return error?.message || fallback
}
