<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search, View } from '@element-plus/icons-vue'
import { listLabs } from '@/api/labs'
import { listUsers } from '@/api/users'
import {
  confirmViolation,
  getViolation,
  ignoreViolation,
  listViolations,
} from '@/api/violations'
import { useAuthStore } from '@/stores/auth'
import {
  formatTime,
  getErrorMessage,
  sourceLabels,
  violationLabels,
  violationStatusLabels,
} from '@/utils/format'

const auth = useAuthStore()

const typeOptions = Object.entries(violationLabels).map(([value, label]) => ({
  value,
  label,
}))
const statusOptions = Object.entries(violationStatusLabels).map(
  ([value, label]) => ({ value, label }),
)

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const labs = ref([])
const students = ref([])
const filters = reactive({
  status: '',
  type: '',
  lab_id: '',
  dateRange: null,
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
const currentViolation = ref(null)
const saving = ref(false)
const actionForm = reactive({
  user_id: null,
  remark: '',
})

function statusTagType(status) {
  if (status === 'confirmed') return 'success'
  if (status === 'ignored') return 'info'
  return 'warning'
}

function buildParams() {
  const params = {
    page: filters.page,
    page_size: filters.page_size,
    status: filters.status || undefined,
    type: filters.type || undefined,
    lab_id: filters.lab_id || undefined,
  }
  if (Array.isArray(filters.dateRange) && filters.dateRange.length === 2) {
    params.start_time = filters.dateRange[0]
    params.end_time = filters.dateRange[1]
  }
  return params
}

async function load() {
  loading.value = true
  try {
    const { data } = await listViolations(buildParams())
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载违规记录失败'))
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
  filters.type = ''
  filters.lab_id = ''
  filters.dateRange = null
  filters.page = 1
  load()
}

async function loadReferenceData() {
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

function fillActionForm(record) {
  actionForm.user_id = record?.user_id ?? null
  actionForm.remark = record?.remark || ''
}

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  currentViolation.value = row
  fillActionForm(row)
  try {
    const { data } = await getViolation(row.id)
    currentViolation.value = data
    fillActionForm(data)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载违规详情失败'))
  } finally {
    detailLoading.value = false
  }
}

async function confirmCurrent() {
  const record = currentViolation.value
  if (!record) return
  if (!actionForm.user_id && record.status === 'pending') {
    ElMessage.warning('请选择责任人（学生）后再确认')
    return
  }
  saving.value = true
  try {
    const { data } = await confirmViolation(record.id, {
      user_id: actionForm.user_id,
      remark: actionForm.remark || null,
    })
    currentViolation.value = data
    fillActionForm(data)
    ElMessage.success(
      record.status === 'confirmed' ? '违规记录已更新' : '违规已确认并绑定责任人',
    )
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '确认违规失败'))
  } finally {
    saving.value = false
  }
}

async function ignoreCurrent() {
  const record = currentViolation.value
  if (!record) return
  try {
    await ElMessageBox.confirm(
      '确定忽略这条违规记录吗？忽略后不能再确认。',
      '忽略确认',
      { type: 'warning', confirmButtonText: '忽略', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  saving.value = true
  try {
    const { data } = await ignoreViolation(record.id, {
      remark: actionForm.remark || null,
    })
    currentViolation.value = data
    fillActionForm(data)
    ElMessage.success('违规记录已忽略')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '忽略违规失败'))
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadReferenceData()
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>违规记录</h2>
        <p>AI 检测到的穿戴违规与危险区域入侵会自动抓拍入库；请人工确认并绑定责任人</p>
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
            style="width: 130px"
          >
            <el-option
              v-for="item in statusOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="违规类型">
          <el-select
            v-model="filters.type"
            placeholder="全部类型"
            clearable
            style="width: 160px"
          >
            <el-option
              v-for="item in typeOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="实验室">
          <el-select
            v-model="filters.lab_id"
            placeholder="全部实验室"
            clearable
            style="width: 190px"
          >
            <el-option
              v-for="lab in manageableLabs"
              :key="lab.id"
              :label="lab.name"
              :value="lab.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="时间">
          <el-date-picker
            v-model="filters.dateRange"
            type="datetimerange"
            range-separator="至"
            start-placeholder="开始时间"
            end-placeholder="结束时间"
            value-format="YYYY-MM-DDTHH:mm:ss"
            style="width: 360px"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" @click="search">查询</el-button>
          <el-button :icon="Refresh" @click="reset">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="table-card" shadow="never">
      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="抓拍" width="116">
          <template #default="{ row }">
            <el-image
              v-if="row.snapshot_url"
              :src="row.snapshot_url"
              :preview-src-list="[row.snapshot_url]"
              fit="cover"
              preview-teleported
              class="thumb"
            />
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="发生时间" min-width="165">
          <template #default="{ row }">{{ formatTime(row.occurred_at) }}</template>
        </el-table-column>
        <el-table-column label="实验室" min-width="150">
          <template #default="{ row }">{{ row.lab_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="摄像头" min-width="140">
          <template #default="{ row }">{{ row.camera_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="违规类型" min-width="140">
          <template #default="{ row }">
            <el-tag
              :type="row.type === 'intrusion' ? 'danger' : 'warning'"
              effect="light"
              round
            >
              {{ violationLabels[row.type] || row.type }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="来源" min-width="120">
          <template #default="{ row }">
            {{ sourceLabels[row.source] || row.source }}
          </template>
        </el-table-column>
        <el-table-column label="置信度" width="90">
          <template #default="{ row }">
            {{ row.confidence != null ? `${Math.round(row.confidence * 100)}%` : '—' }}
          </template>
        </el-table-column>
        <el-table-column label="责任人" min-width="110">
          <template #default="{ row }">{{ row.user_name || '未指派' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="96">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" effect="light" round>
              {{ violationStatusLabels[row.status] || row.status }}
            </el-tag>
          </template>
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

    <el-dialog
      v-model="detailVisible"
      title="违规记录详情"
      width="900px"
      class="violation-dialog"
    >
      <div v-loading="detailLoading">
        <template v-if="currentViolation">
          <div class="evidence-wrap">
            <el-image
              v-if="currentViolation.snapshot_url"
              :src="currentViolation.snapshot_url"
              :preview-src-list="[currentViolation.snapshot_url]"
              fit="contain"
              preview-teleported
              class="detail-image"
            />
            <el-empty
              v-else
              description="该违规记录没有抓拍截图"
              :image-size="70"
            />
          </div>

          <el-descriptions :column="2" border class="detail-info">
            <el-descriptions-item label="发生时间">
              {{ formatTime(currentViolation.occurred_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag
                :type="statusTagType(currentViolation.status)"
                effect="light"
                round
              >
                {{
                  violationStatusLabels[currentViolation.status] ||
                  currentViolation.status
                }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="实验室">
              {{ currentViolation.lab_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="摄像头">
              {{ currentViolation.camera_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="违规类型">
              {{ violationLabels[currentViolation.type] || currentViolation.type }}
            </el-descriptions-item>
            <el-descriptions-item label="检测来源">
              {{ sourceLabels[currentViolation.source] || currentViolation.source }}
            </el-descriptions-item>
            <el-descriptions-item label="置信度">
              {{
                currentViolation.confidence != null
                  ? `${Math.round(currentViolation.confidence * 100)}%`
                  : '—'
              }}
            </el-descriptions-item>
            <el-descriptions-item label="责任人">
              {{ currentViolation.user_name || '未指派' }}
            </el-descriptions-item>
            <el-descriptions-item label="确认人">
              {{ currentViolation.confirmer_name || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="确认时间">
              {{ formatTime(currentViolation.confirmed_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="备注" :span="2">
              {{ currentViolation.remark || '—' }}
            </el-descriptions-item>
          </el-descriptions>

          <div v-if="currentViolation.status !== 'ignored'" class="action-section">
            <div class="action-title">
              {{
                currentViolation.status === 'pending'
                  ? '人工确认'
                  : '修改备注'
              }}
            </div>
            <el-form label-width="90px">
              <el-form-item label="责任人">
                <el-select
                  v-model="actionForm.user_id"
                  clearable
                  filterable
                  :disabled="currentViolation.status === 'confirmed'"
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
              <el-form-item label="备注">
                <el-input
                  v-model="actionForm.remark"
                  type="textarea"
                  :rows="2"
                  placeholder="处理说明，可选"
                />
              </el-form-item>
            </el-form>
            <div class="action-buttons">
              <el-button
                v-if="currentViolation.status === 'pending'"
                type="primary"
                :loading="saving"
                @click="confirmCurrent"
              >
                确认违规并绑定责任人
              </el-button>
              <el-button
                v-else
                type="primary"
                :loading="saving"
                @click="confirmCurrent"
              >
                保存修改
              </el-button>
              <el-button
                v-if="currentViolation.status === 'pending'"
                type="warning"
                plain
                :loading="saving"
                @click="ignoreCurrent"
              >
                忽略
              </el-button>
            </div>
          </div>
          <el-alert
            v-else
            type="info"
            :closable="false"
            title="该违规记录已忽略，不可再确认。"
          />
        </template>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.thumb {
  width: 86px;
  height: 54px;
  border-radius: 6px;
  cursor: pointer;
}

.muted {
  color: #b3bfd0;
}

.evidence-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 220px;
  margin-bottom: 16px;
  overflow: hidden;
  border-radius: 10px;
  background: #0b1b2b;
}

.detail-image {
  width: 100%;
  max-height: 440px;
}

.detail-info {
  margin-top: 4px;
}

.action-section {
  margin-top: 18px;
  padding: 16px;
  border-radius: 12px;
  background: #f7f9fc;
}

.action-title {
  margin-bottom: 14px;
  color: #31445f;
  font-size: 14px;
  font-weight: 600;
}

.action-buttons {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
}
</style>
