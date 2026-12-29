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

export const violationLabels = {
  intrusion: '危险区域入侵',
  no_goggles: '未佩戴护目镜',
  no_glove: '未佩戴手套',
  no_mask: '未佩戴口罩',
  no_shoes: '未穿防护鞋',
  no_helmet: '未佩戴安全帽',
  no_coat: '未穿实验服',
  unauthorized_entry: '未登记进入实验室',
}

export const violationStatusLabels = {
  pending: '待确认',
  confirmed: '已确认',
  ignored: '已忽略',
}

export const sourceLabels = {
  ppe: '穿戴检测',
  intrusion: '危险区域入侵',
  access: '准入异常',
}

export const rectificationStatusLabels = {
  pending: '待处理',
  processing: '处理中',
  rectified: '已整改',
  reviewed: '复核通过',
}

export const rectificationActionLabels = {
  create: '创建整改单',
  assign: '指派责任人',
  update_deadline: '调整截止时间',
  start: '开始处理',
  rectify: '提交整改',
  review_pass: '复核通过',
  review_reject: '复核驳回',
}

export const accessStatusLabels = {
  pending: '待审批',
  approved: '已通过',
  rejected: '已驳回',
  cancelled: '已取消',
  checked_in: '已签到',
  checked_out: '已签退',
}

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
