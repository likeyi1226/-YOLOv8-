<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import { listLabs } from '@/api/labs'
import {
  cancelAccessRegistration,
  checkinAccessRegistration,
  checkoutAccessRegistration,
  createAccessRegistration,
  listAccessRegistrations,
  reviewAccessRegistration,
} from '@/api/access'
import { useAuthStore } from '@/stores/auth'
import {
  accessStatusLabels,
  formatTime,
  getErrorMessage,
} from '@/utils/format'

const auth = useAuthStore()
const isStudent = computed(() => auth.role === 'student')
const isManager = computed(() => ['admin', 'lab_admin'].includes(auth.role))
const pageTitle = computed(() =>
  isStudent.value ? '实验室准入' : '准入审批',
)
const pageDesc = computed(() =>
  isStudent.value
    ? '提交实验室预约申请，审批通过后在有效时段内签到、签退'
    : '审批学生实验室准入申请，查看签到与签退记录',
)

const statusOptions = Object.entries(accessStatusLabels).map(
  ([value, label]) => ({ value, label }),
)
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const labs = ref([])
const filters = reactive({
  status: '',
  lab_id: '',
  page: 1,
  page_size: 10,
})
const manageableLabs = computed(() =>
  labs.value.filter(
    (lab) =>
      isStudent.value
        ? lab.status === 'active'
        : auth.isAdmin || lab.manager_id === auth.user?.id,
  ),
)

const application = reactive({
  lab_id: null,
  purpose: '',
  dateRange: null,
})
const submitting = ref(false)
const savingId = ref(null)

function pad(value) {
  return String(value).padStart(2, '0')
}

function isoLocal(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function resetApplication() {
  const start = new Date()
  const end = new Date(start.getTime() + 2 * 60 * 60 * 1000)
  Object.assign(application, {
    lab_id: manageableLabs.value[0]?.id ?? null,
    purpose: '',
    dateRange: [isoLocal(start), isoLocal(end)],
  })
}

function statusTagType(status) {
  if (status === 'pending') return 'warning'
  if (status === 'approved') return 'primary'
  if (status === 'rejected') return 'danger'
  if (status === 'cancelled') return 'info'
  if (status === 'checked_in') return 'success'
  return ''
}

function buildParams() {
  return {
    page: filters.page,
    page_size: filters.page_size,
    status: filters.status || undefined,
    lab_id: isManager.value ? filters.lab_id || undefined : undefined,
  }
}

async function loadLabs() {
  try {
    const { data } = await listLabs({ page: 1, page_size: 200 })
    labs.value = data.items
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载实验室列表失败'))
  }
}

async function load() {
  loading.value = true
  try {
    const { data } = await listAccessRegistrations(buildParams())
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载准入记录失败'))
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

async function submitApplication() {
  if (!application.lab_id) {
    ElMessage.warning('请选择实验室')
    return
  }
  if (!application.purpose.trim()) {
    ElMessage.warning('请填写申请事由')
    return
  }
  if (
    !Array.isArray(application.dateRange) ||
    application.dateRange.length !== 2
  ) {
    ElMessage.warning('请选择预约时段')
    return
  }
  submitting.value = true
  try {
    await createAccessRegistration({
      lab_id: application.lab_id,
      purpose: application.purpose.trim(),
      start_time: application.dateRange[0],
      end_time: application.dateRange[1],
    })
    ElMessage.success('准入申请已提交，等待管理员审批')
    resetApplication()
    filters.page = 1
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '提交准入申请失败'))
  } finally {
    submitting.value = false
  }
}

async function review(row, approved) {
  savingId.value = row.id
  try {
    await reviewAccessRegistration(row.id, { approved })
    ElMessage.success(approved ? '已通过准入申请' : '已驳回准入申请')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '审批失败'))
  } finally {
    savingId.value = null
  }
}

async function cancel(row) {
  savingId.value = row.id
  try {
    await cancelAccessRegistration(row.id)
    ElMessage.success('准入申请已取消')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '取消失败'))
  } finally {
    savingId.value = null
  }
}

async function checkin(row) {
  savingId.value = row.id
  try {
    await checkinAccessRegistration(row.id)
    ElMessage.success('签到成功')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '签到失败'))
  } finally {
    savingId.value = null
  }
}

async function checkout(row) {
  savingId.value = row.id
  try {
    await checkoutAccessRegistration(row.id)
    ElMessage.success('签退成功')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '签退失败'))
  } finally {
    savingId.value = null
  }
}

onMounted(async () => {
  await loadLabs()
  if (isStudent.value) resetApplication()
  await load()
})
</script>

<template>
  <div class="page access-page">
    <div class="page-header">
      <div>
        <h2>{{ pageTitle }}</h2>
        <p>{{ pageDesc }}</p>
      </div>
      <el-button :icon="Refresh" @click="load">刷新</el-button>
    </div>

    <el-card v-if="isStudent" class="apply-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>提交准入申请</span>
          <span class="card-hint">审批通过后请在预约时段内签到</span>
        </div>
      </template>
      <el-form :model="application" label-width="90px">
        <el-row :gutter="14">
          <el-col :xs="24" :md="8">
            <el-form-item label="实验室">
              <el-select
                v-model="application.lab_id"
                placeholder="请选择实验室"
                style="width: 100%"
              >
                <el-option
                  v-for="lab in manageableLabs"
                  :key="lab.id"
                  :label="`${lab.name}（${lab.location || '未填位置'}）`"
                  :value="lab.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="10">
            <el-form-item label="预约时段">
              <el-date-picker
                v-model="application.dateRange"
                type="datetimerange"
                range-separator="至"
                start-placeholder="开始时间"
                end-placeholder="结束时间"
                value-format="YYYY-MM-DDTHH:mm:ss"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="申请事由">
              <el-input
                v-model="application.purpose"
                placeholder="例如：完成毕业设计实验"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <div class="apply-actions">
          <el-button
            type="primary"
            :icon="Plus"
            :loading="submitting"
            @click="submitApplication"
          >
            提交申请
          </el-button>
        </div>
      </el-form>
    </el-card>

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
        <el-table-column v-if="isManager" label="申请人" min-width="130">
          <template #default="{ row }">
            <div>{{ row.user_name }}</div>
            <div class="sub-text">
              {{ row.username }}{{ row.student_no ? ` · ${row.student_no}` : '' }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="实验室" min-width="130">
          <template #default="{ row }">{{ row.lab_name || '—' }}</template>
        </el-table-column>
        <el-table-column
          prop="purpose"
          label="申请事由"
          min-width="140"
          show-overflow-tooltip
        />
        <el-table-column label="预约时段" min-width="175">
          <template #default="{ row }">
            <div>{{ formatTime(row.start_time) }}</div>
            <div class="sub-text">至 {{ formatTime(row.end_time) }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" effect="light" round>
              {{ accessStatusLabels[row.status] || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="审批人" min-width="95">
          <template #default="{ row }">{{ row.approver_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="签到 / 签退" min-width="170">
          <template #default="{ row }">
            <div v-if="row.checkin_time">签到：{{ formatTime(row.checkin_time) }}</div>
            <div v-if="row.checkout_time" class="sub-text">
              签退：{{ formatTime(row.checkout_time) }}
            </div>
            <span v-if="!row.checkin_time && !row.checkout_time">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <template v-if="isManager">
              <template v-if="row.status === 'pending'">
                <el-button
                  link
                  type="primary"
                  :loading="savingId === row.id"
                  @click="review(row, true)"
                >
                  通过
                </el-button>
                <el-button
                  link
                  type="danger"
                  :loading="savingId === row.id"
                  @click="review(row, false)"
                >
                  驳回
                </el-button>
              </template>
              <span v-else class="sub-text">已处理</span>
            </template>
            <template v-else>
              <el-button
                v-if="row.status === 'approved'"
                link
                type="primary"
                :loading="savingId === row.id"
                @click="checkin(row)"
              >
                签到
              </el-button>
              <el-button
                v-if="row.status === 'checked_in'"
                link
                type="success"
                :loading="savingId === row.id"
                @click="checkout(row)"
              >
                签退
              </el-button>
              <el-button
                v-if="['pending', 'approved'].includes(row.status)"
                link
                type="danger"
                :loading="savingId === row.id"
                @click="cancel(row)"
              >
                取消
              </el-button>
              <span
                v-if="['rejected', 'cancelled', 'checked_out'].includes(row.status)"
                class="sub-text"
              >
                —
              </span>
            </template>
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
  </div>
</template>

<style scoped>
.apply-card,
.filter-card,
.table-card {
  margin-bottom: 16px;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
}

.apply-card :deep(.el-card__header) {
  padding: 14px 18px;
}

.apply-card :deep(.el-card__body) {
  padding: 18px 18px 8px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #31445f;
  font-size: 14px;
  font-weight: 600;
}

.card-hint {
  color: #8a98ad;
  font-size: 12px;
  font-weight: 400;
}

.apply-actions {
  display: flex;
  justify-content: flex-end;
  padding: 0 0 8px;
}

.sub-text {
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.6;
}

@media (max-width: 768px) {
  .card-hint {
    display: none;
  }
}
</style>
