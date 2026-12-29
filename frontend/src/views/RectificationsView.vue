<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Search, View } from '@element-plus/icons-vue'
import { listLabs } from '@/api/labs'
import { listUsers } from '@/api/users'
import {
  assignRectification,
  getRectification,
  listRectifications,
  reviewRectification,
  startRectification,
  submitRectification,
} from '@/api/rectifications'
import { useAuthStore } from '@/stores/auth'
import {
  formatTime,
  getErrorMessage,
  rectificationActionLabels,
  rectificationStatusLabels,
  violationLabels,
} from '@/utils/format'

const auth = useAuthStore()
const isManager = computed(() => ['admin', 'lab_admin'].includes(auth.role))
const isStudent = computed(() => auth.role === 'student')
const pageTitle = computed(() => (isStudent.value ? '我的整改' : '整改复查'))
const pageDesc = computed(() =>
  isStudent.value
    ? '查看分配给我的整改单，填写整改措施并提交'
    : '指派责任人、跟踪整改进度并复核闭环',
)

const statusOptions = Object.entries(rectificationStatusLabels).map(
  ([value, label]) => ({ value, label }),
)
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const labs = ref([])
const students = ref([])
const filters = reactive({
  status: '',
  lab_id: '',
  page: 1,
  page_size: 10,
})
const manageableLabs = computed(() =>
  labs.value.filter(
    (lab) => auth.isAdmin || lab.manager_id === auth.user?.id,
  ),
)

const detailVisible = ref(false)
const detailLoading = ref(false)
const currentOrder = ref(null)
const saving = ref(false)
const assignForm = reactive({
  assignee_id: null,
  deadline: null,
})
const measures = ref('')
const reviewComment = ref('')

function statusTagType(status) {
  if (status === 'reviewed') return 'success'
  if (status === 'rectified') return ''
  if (status === 'processing') return 'primary'
  return 'warning'
}

function statusActive(order) {
  if (!order) return 0
  if (order.status === 'reviewed') return 4
  return { pending: 0, processing: 1, rectified: 2 }[order.status] ?? 0
}

function canActAsAssignee(order) {
  return Boolean(
    order &&
      (isManager.value || order.assignee_id === auth.user?.id),
  )
}

function logTimelineType(action) {
  if (action === 'review_pass' || action === 'create') return 'success'
  if (action === 'review_reject') return 'danger'
  return 'primary'
}

function toFormDateTime(value) {
  if (!value) return null
  return String(value).replace(' ', 'T').slice(0, 19)
}

function fillForms(order) {
  assignForm.assignee_id = order?.assignee_id ?? null
  assignForm.deadline = toFormDateTime(order?.deadline)
  measures.value = order?.measures || ''
  reviewComment.value = order?.review_comment || ''
}

function buildParams() {
  return {
    page: filters.page,
    page_size: filters.page_size,
    status: filters.status || undefined,
    lab_id: isManager.value ? filters.lab_id || undefined : undefined,
  }
}

async function load() {
  loading.value = true
  try {
    const { data } = await listRectifications(buildParams())
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载整改单失败'))
  } finally {
    loading.value = false
  }
}

function search() {
  filters.page = 1
  load()
}

function reset() {
  filters.status = ''
  filters.lab_id = ''
  filters.page = 1
  load()
}

async function loadReference() {
  if (!isManager.value) return
  try {
    const [labsRes, studentsRes] = await Promise.all([
      listLabs({ page: 1, page_size: 200 }),
      listUsers({ role: 'student', page: 1, page_size: 200 }),
    ])
    labs.value = labsRes.data.items
    students.value = studentsRes.data.items
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载实验室或学生列表失败'))
  }
}

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  currentOrder.value = row
  fillForms(row)
  try {
    const { data } = await getRectification(row.id)
    currentOrder.value = data
    fillForms(data)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载整改单详情失败'))
  } finally {
    detailLoading.value = false
  }
}

async function applyResult(data, message) {
  currentOrder.value = data
  fillForms(data)
  ElMessage.success(message)
  await load()
}

async function saveAssign() {
  if (!currentOrder.value) return
  if (!assignForm.assignee_id) {
    ElMessage.warning('请选择责任人')
    return
  }
  saving.value = true
  try {
    const { data } = await assignRectification(currentOrder.value.id, {
      assignee_id: assignForm.assignee_id,
      deadline: assignForm.deadline || null,
    })
    await applyResult(data, '责任人/截止时间已保存')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存指派失败'))
  } finally {
    saving.value = false
  }
}

async function startOrder() {
  if (!currentOrder.value) return
  saving.value = true
  try {
    const { data } = await startRectification(currentOrder.value.id, {})
    await applyResult(data, '已开始处理')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '开始处理失败'))
  } finally {
    saving.value = false
  }
}

async function submitOrder() {
  if (!currentOrder.value) return
  if (!measures.value.trim()) {
    ElMessage.warning('请填写整改措施')
    return
  }
  saving.value = true
  try {
    const { data } = await submitRectification(currentOrder.value.id, {
      measures: measures.value.trim(),
    })
    await applyResult(data, '整改措施已提交，等待管理员复核')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '提交整改失败'))
  } finally {
    saving.value = false
  }
}

async function reviewOrder(approved) {
  if (!currentOrder.value) return
  saving.value = true
  try {
    const { data } = await reviewRectification(currentOrder.value.id, {
      approved,
      comment: reviewComment.value || null,
    })
    await applyResult(
      data,
      approved ? '复核通过，整改闭环完成' : '已驳回，退回责任人重新整改',
    )
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '复核失败'))
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadReference()
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>{{ pageTitle }}</h2>
        <p>{{ pageDesc }}</p>
      </div>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent="search">
        <el-form-item label="状态">
          <el-select
            v-model="filters.status"
            placeholder="全部状态"
            clearable
            style="width: 150px"
          >
            <el-option
              v-for="item in statusOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="isManager" label="实验室">
          <el-select
            v-model="filters.lab_id"
            placeholder="全部实验室"
            clearable
            style="width: 200px"
          >
            <el-option
              v-for="lab in manageableLabs"
              :key="lab.id"
              :label="lab.name"
              :value="lab.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" @click="search">查询</el-button>
          <el-button :icon="Refresh" @click="reset">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="table-card" shadow="never">
      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="整改单号" min-width="180">
          <template #default="{ row }">
            <span class="order-no">{{ row.order_no }}</span>
          </template>
        </el-table-column>
        <el-table-column label="违规类型" min-width="140">
          <template #default="{ row }">
            <el-tag
              :type="row.violation_type === 'intrusion' ? 'danger' : 'warning'"
              effect="light"
              round
            >
              {{ violationLabels[row.violation_type] || row.violation_type }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="实验室" min-width="150">
          <template #default="{ row }">{{ row.lab_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="责任人" min-width="110">
          <template #default="{ row }">{{ row.assignee_name || '未指派' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" effect="light" round>
              {{ rectificationStatusLabels[row.status] || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="截止时间" min-width="175">
          <template #default="{ row }">
            <span>{{ formatTime(row.deadline) }}</span>
            <el-tag
              v-if="row.overdue"
              size="small"
              type="danger"
              effect="light"
              class="overdue-tag"
            >
              已超期
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="165">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :icon="View" @click="openDetail(row)">
              查看 / 处理
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination-wrap">
        <el-pagination
          v-model:current-page="filters.page"
          v-model:page-size="filters.page_size"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="search"
        />
      </div>
    </el-card>

    <el-dialog v-model="detailVisible" title="整改单详情" width="920px">
      <div v-loading="detailLoading">
        <template v-if="currentOrder">
          <div class="order-head">
            <span class="order-no">{{ currentOrder.order_no }}</span>
            <el-tag
              :type="statusTagType(currentOrder.status)"
              effect="light"
              round
            >
              {{ rectificationStatusLabels[currentOrder.status] || currentOrder.status }}
            </el-tag>
            <el-tag
              v-if="currentOrder.overdue"
              type="danger"
              effect="light"
              round
            >
              已超期
            </el-tag>
          </div>

          <el-steps
            :active="statusActive(currentOrder)"
            finish-status="success"
            align-center
            class="order-steps"
          >
            <el-step title="待处理" />
            <el-step title="处理中" />
            <el-step title="已整改" />
            <el-step title="复核通过" />
          </el-steps>

          <el-descriptions :column="2" border>
            <el-descriptions-item label="违规类型">
              {{ violationLabels[currentOrder.violation_type] || currentOrder.violation_type }}
            </el-descriptions-item>
            <el-descriptions-item label="实验室">
              {{ currentOrder.lab_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="摄像头">
              {{ currentOrder.camera_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="违规发生时间">
              {{ formatTime(currentOrder.occurred_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="责任人">
              {{ currentOrder.assignee_name || '未指派' }}
            </el-descriptions-item>
            <el-descriptions-item label="截止时间">
              {{ formatTime(currentOrder.deadline) }}
            </el-descriptions-item>
            <el-descriptions-item label="违规备注" :span="2">
              {{
                currentOrder.violation_remark || '—'
              }}
            </el-descriptions-item>
            <el-descriptions-item label="整改措施" :span="2">
              {{ currentOrder.measures || '尚未提交' }}
            </el-descriptions-item>
            <el-descriptions-item label="复核意见" :span="2">
              {{ currentOrder.review_comment || '—' }}
            </el-descriptions-item>
          </el-descriptions>

          <div v-if="currentOrder.snapshot_url" class="evidence-block">
            <div class="action-title">违规抓拍证据</div>
            <el-image
              :src="currentOrder.snapshot_url"
              :preview-src-list="[currentOrder.snapshot_url]"
              fit="contain"
              preview-teleported
              class="evidence-image"
            />
          </div>

          <div
            v-if="isManager && ['pending', 'processing'].includes(currentOrder.status)"
            class="action-block"
          >
            <div class="action-title">指派责任人 / 截止时间</div>
            <el-form label-width="90px">
              <el-form-item label="责任人">
                <el-select
                  v-model="assignForm.assignee_id"
                  filterable
                  clearable
                  placeholder="请选择责任人（学生）"
                  style="width: 100%"
                >
                  <el-option
                    v-for="student in students"
                    :key="student.id"
                    :label="`${student.real_name}（${student.username}${student.student_no ? ' / ' + student.student_no : ''}）`"
                    :value="student.id"
                  />
                </el-select>
              </el-form-item>
              <el-form-item label="截止时间">
                <el-date-picker
                  v-model="assignForm.deadline"
                  type="datetime"
                  value-format="YYYY-MM-DDTHH:mm:ss"
                  placeholder="选择截止时间"
                  style="width: 100%"
                />
              </el-form-item>
            </el-form>
            <div class="action-buttons">
              <el-button type="primary" :loading="saving" @click="saveAssign">
                保存指派
              </el-button>
            </div>
          </div>

          <div
            v-if="currentOrder.status === 'pending' && canActAsAssignee(currentOrder)"
            class="action-block"
          >
            <div class="action-title">开始处理</div>
            <p class="action-hint">
              开始处理后，由责任人填写整改措施并提交。
            </p>
            <div class="action-buttons">
              <el-button
                type="primary"
                :loading="saving"
                :disabled="!currentOrder.assignee_id"
                @click="startOrder"
              >
                开始处理
              </el-button>
            </div>
          </div>

          <div
            v-if="currentOrder.status === 'processing' && canActAsAssignee(currentOrder)"
            class="action-block"
          >
            <div class="action-title">提交整改</div>
            <el-form label-width="90px">
              <el-form-item label="整改措施">
                <el-input
                  v-model="measures"
                  type="textarea"
                  :rows="3"
                  placeholder="请填写具体整改措施，例如：已佩戴护目镜并重新学习安全规范"
                />
              </el-form-item>
            </el-form>
            <div class="action-buttons">
              <el-button type="primary" :loading="saving" @click="submitOrder">
                提交整改
              </el-button>
            </div>
          </div>

          <div
            v-if="currentOrder.status === 'rectified' && isManager"
            class="action-block review-block"
          >
            <div class="action-title">复核整改</div>
            <el-form label-width="90px">
              <el-form-item label="复核意见">
                <el-input
                  v-model="reviewComment"
                  type="textarea"
                  :rows="2"
                  placeholder="复核意见（驳回时建议填写原因）"
                />
              </el-form-item>
            </el-form>
            <div class="action-buttons">
              <el-button
                type="warning"
                plain
                :loading="saving"
                @click="reviewOrder(false)"
              >
                驳回重改
              </el-button>
              <el-button
                type="primary"
                :loading="saving"
                @click="reviewOrder(true)"
              >
                复核通过
              </el-button>
            </div>
          </div>

          <el-alert
            v-if="currentOrder.status === 'rectified' && !isManager"
            type="success"
            :closable="false"
            title="整改已提交，等待管理员复核。"
          />
          <el-alert
            v-if="currentOrder.status === 'reviewed'"
            type="success"
            :closable="false"
            title="复核通过，整改闭环完成。"
          />

          <div class="timeline-block">
            <div class="action-title">操作记录</div>
            <el-timeline v-if="currentOrder.logs?.length">
              <el-timeline-item
                v-for="log in currentOrder.logs"
                :key="log.id"
                :timestamp="formatTime(log.created_at)"
                :type="logTimelineType(log.action)"
              >
                <strong>
                  {{ rectificationActionLabels[log.action] || log.action }}
                </strong>
                <span v-if="log.operator_name"> · {{ log.operator_name }}</span>
                <div class="log-status">
                  {{ rectificationStatusLabels[log.from_status] || '—' }} →
                  {{ rectificationStatusLabels[log.to_status] || log.to_status }}
                </div>
                <div v-if="log.remark" class="log-remark">{{ log.remark }}</div>
              </el-timeline-item>
            </el-timeline>
          </div>
        </template>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.order-no {
  font-family: Consolas, "Courier New", monospace;
  color: #31445f;
  font-size: 13px;
}

.overdue-tag {
  margin-left: 6px;
}

.order-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
}

.order-steps {
  margin-bottom: 22px;
}

.evidence-block {
  margin-top: 18px;
}

.evidence-image {
  width: 100%;
  max-height: 300px;
  border-radius: 10px;
  background: #0b1b2b;
}

.action-block {
  margin-top: 18px;
  padding: 16px;
  border-radius: 12px;
  background: #f7f9fc;
}

.review-block {
  background: #fffaf0;
}

.action-title {
  margin-bottom: 12px;
  color: #31445f;
  font-size: 14px;
  font-weight: 600;
}

.action-hint {
  margin: 0 0 12px;
  color: #7b8aa0;
  font-size: 12px;
}

.action-buttons {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.timeline-block {
  margin-top: 22px;
}

.log-status {
  margin-top: 4px;
  color: #7b8aa0;
  font-size: 12px;
}

.log-remark {
  margin-top: 4px;
  color: #5d6e86;
  font-size: 12px;
  line-height: 1.6;
}
</style>
