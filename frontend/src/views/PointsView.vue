<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Coin, EditPen, Refresh, Search, View } from '@element-plus/icons-vue'
import {
  getMyPoints,
  getPointsSummary,
  listPointLedger,
  listPointRules,
  listStudentPoints,
  settleOverduePoints,
  updatePointRule,
} from '@/api/points'
import { listUsers } from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import { formatTime, getErrorMessage, violationLabels } from '@/utils/format'

const auth = useAuthStore()
const isStudent = computed(() => auth.role === 'student')
const isAdmin = computed(() => auth.isAdmin)
const pageTitle = computed(() => (isStudent.value ? '我的积分' : '安全积分'))
const pageDesc = computed(() =>
  isStudent.value
    ? '查看我的安全积分、违规扣分与变动明细'
    : '配置积分规则，查看学生积分排行与扣分台账',
)

function ruleTypeLabel(type) {
  return violationLabels[type] || type
}

function changeText(value) {
  return value > 0 ? `+${value}` : String(value)
}

function changeClass(value) {
  if (value > 0) return 'plus'
  if (value < 0) return 'minus'
  return ''
}

// ===== 学生视图 =====
const myPoints = ref(null)
const myLogs = ref([])
const myTotal = ref(0)
const myLoading = ref(false)
const myFilters = reactive({ page: 1, page_size: 10 })

async function loadMyPoints() {
  myLoading.value = true
  try {
    const [meRes, logRes] = await Promise.all([
      getMyPoints(),
      listPointLedger({ page: myFilters.page, page_size: myFilters.page_size }),
    ])
    myPoints.value = meRes.data
    myLogs.value = logRes.data.items
    myTotal.value = logRes.data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载我的积分失败'))
  } finally {
    myLoading.value = false
  }
}

// ===== 管理员/实验室管理员视图 =====
const activeTab = ref('students')
const summary = ref({ threshold: 60, student_count: 0, low_count: 0 })
const students = ref([])

const studentLoading = ref(false)
const studentRows = ref([])
const studentTotal = ref(0)
const studentFilters = reactive({
  keyword: '',
  low_only: false,
  page: 1,
  page_size: 10,
})

const ledgerLoading = ref(false)
const ledgerRows = ref([])
const ledgerTotal = ref(0)
const ledgerFilters = reactive({
  user_id: '',
  page: 1,
  page_size: 10,
})

const rulesLoading = ref(false)
const rules = ref([])

const ruleDialog = ref(false)
const savingRule = ref(false)
const ruleForm = reactive({
  id: null,
  violation_type: '',
  deduct_points: 0,
  overdue_extra_points: 0,
  enabled: true,
  description: '',
})
const settling = ref(false)

async function loadSummary() {
  try {
    const { data } = await getPointsSummary()
    summary.value = data
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载积分概况失败'))
  }
}

async function loadStudentsForSelect() {
  try {
    const { data } = await listUsers({
      role: 'student',
      page: 1,
      page_size: 200,
    })
    students.value = data.items
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载学生列表失败'))
  }
}

async function loadStudentPoints() {
  studentLoading.value = true
  try {
    const { data } = await listStudentPoints({
      page: studentFilters.page,
      page_size: studentFilters.page_size,
      keyword: studentFilters.keyword || undefined,
      low_only: studentFilters.low_only || undefined,
    })
    studentRows.value = data.items
    studentTotal.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载学生积分失败'))
  } finally {
    studentLoading.value = false
  }
}

function searchStudents() {
  studentFilters.page = 1
  loadStudentPoints()
}

function resetStudents() {
  studentFilters.keyword = ''
  studentFilters.low_only = false
  studentFilters.page = 1
  loadStudentPoints()
}

async function loadLedger() {
  ledgerLoading.value = true
  try {
    const { data } = await listPointLedger({
      page: ledgerFilters.page,
      page_size: ledgerFilters.page_size,
      user_id: ledgerFilters.user_id || undefined,
    })
    ledgerRows.value = data.items
    ledgerTotal.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载积分台账失败'))
  } finally {
    ledgerLoading.value = false
  }
}

function searchLedger() {
  ledgerFilters.page = 1
  loadLedger()
}

function resetLedger() {
  ledgerFilters.user_id = ''
  ledgerFilters.page = 1
  loadLedger()
}

async function loadRules() {
  rulesLoading.value = true
  try {
    const { data } = await listPointRules()
    rules.value = data
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载积分规则失败'))
  } finally {
    rulesLoading.value = false
  }
}

function handleTabChange(name) {
  if (name === 'students') loadStudentPoints()
  else if (name === 'ledger') loadLedger()
  else if (name === 'rules') loadRules()
}

function viewStudentLedger(row) {
  ledgerFilters.user_id = row.id
  ledgerFilters.page = 1
  activeTab.value = 'ledger'
  loadLedger()
}

function openRuleEdit(row) {
  Object.assign(ruleForm, {
    id: row.id,
    violation_type: row.violation_type,
    deduct_points: row.deduct_points,
    overdue_extra_points: row.overdue_extra_points,
    enabled: row.enabled,
    description: row.description || '',
  })
  ruleDialog.value = true
}

async function saveRule() {
  if (!ruleForm.id) return
  savingRule.value = true
  try {
    const { data } = await updatePointRule(ruleForm.id, {
      deduct_points: ruleForm.deduct_points,
      overdue_extra_points: ruleForm.overdue_extra_points,
      enabled: ruleForm.enabled,
      description: ruleForm.description || '',
    })
    rules.value = rules.value.map((rule) =>
      rule.id === data.id ? data : rule,
    )
    ruleDialog.value = false
    ElMessage.success('积分规则已更新')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存积分规则失败'))
  } finally {
    savingRule.value = false
  }
}

async function runSettleOverdue() {
  settling.value = true
  try {
    const { data } = await settleOverduePoints()
    ElMessage.success(
      `逾期结算完成：处理 ${data.settled_orders} 条整改单，扣减 ${data.deducted_points} 分`,
    )
    await Promise.all([loadSummary(), loadStudentPoints(), loadLedger()])
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '逾期结算失败'))
  } finally {
    settling.value = false
  }
}

async function loadManager() {
  await Promise.all([
    loadSummary(),
    loadStudentsForSelect(),
    loadStudentPoints(),
    loadLedger(),
    loadRules(),
  ])
}

function refreshCurrent() {
  if (isStudent.value) loadMyPoints()
  else handleTabChange(activeTab.value)
}

onMounted(async () => {
  if (isStudent.value) await loadMyPoints()
  else await loadManager()
})
</script>

<template>
  <div class="page points-page">
    <div class="page-header">
      <div>
        <h2>{{ pageTitle }}</h2>
        <p>{{ pageDesc }}</p>
      </div>
      <div class="header-actions">
        <el-button
          v-if="!isStudent && isAdmin"
          type="warning"
          plain
          :loading="settling"
          @click="runSettleOverdue"
        >
          逾期结算
        </el-button>
        <el-button :icon="Refresh" @click="refreshCurrent">刷新</el-button>
      </div>
    </div>

    <!-- 学生视图 -->
    <template v-if="isStudent">
      <section class="balance-panel" :class="{ low: myPoints?.low }">
        <div class="balance-left">
          <div class="balance-label">
            <el-icon><Coin /></el-icon>
            当前安全积分
          </div>
          <div class="balance-number">
            {{ myPoints?.points_balance ?? '—' }}
          </div>
          <el-tag
            :type="myPoints?.low ? 'danger' : 'success'"
            effect="light"
            round
          >
            {{ myPoints?.low ? '低于预警线' : '积分正常' }}
          </el-tag>
        </div>
        <div class="balance-right">
          <div>
            <span>预警线</span>
            <strong>{{ myPoints?.threshold ?? '—' }} 分</strong>
          </div>
          <div>
            <span>扣分来源</span>
            <strong>违规确认 / 逾期整改</strong>
          </div>
        </div>
      </section>

      <el-alert
        v-if="myPoints?.low"
        type="error"
        :closable="false"
        show-icon
        title="安全积分已低于预警线"
        description="请及时完成整改并遵守实验室安全规范，具体扣分明细见下方台账。"
        class="low-alert"
      />

      <el-card class="points-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>积分明细</span>
            <span class="total-hint">共 {{ myTotal }} 条</span>
          </div>
        </template>
        <el-table v-loading="myLoading" :data="myLogs" stripe>
          <el-table-column label="时间" min-width="165">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="变动" width="90">
            <template #default="{ row }">
              <span class="change-value" :class="changeClass(row.change_value)">
                {{ changeText(row.change_value) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="reason" label="原因" min-width="320" />
          <el-table-column label="变动后积分" width="110">
            <template #default="{ row }">
              <strong>{{ row.balance_after }}</strong>
            </template>
          </el-table-column>
          <el-table-column label="关联" min-width="140">
            <template #default="{ row }">
              <span v-if="row.violation_id">违规 #{{ row.violation_id }}</span>
              <span v-if="row.order_id"> · 整改单 #{{ row.order_id }}</span>
              <span v-if="!row.violation_id && !row.order_id">—</span>
            </template>
          </el-table-column>
        </el-table>
        <div class="pagination-wrap">
          <el-pagination
            v-model:current-page="myFilters.page"
            v-model:page-size="myFilters.page_size"
            :total="myTotal"
            :page-sizes="[10, 20, 50]"
            layout="total, sizes, prev, pager, next"
            @current-change="loadMyPoints"
            @size-change="loadMyPoints"
          />
        </div>
      </el-card>
    </template>

    <!-- 管理员 / 实验室管理员视图 -->
    <template v-else>
      <el-row :gutter="16" class="summary-row">
        <el-col :xs="24" :sm="8">
          <el-card class="summary-card" shadow="never">
            <span>学生总数</span>
            <strong>{{ summary.student_count }}</strong>
          </el-card>
        </el-col>
        <el-col :xs="24" :sm="8">
          <el-card class="summary-card warning" shadow="never">
            <span>低分预警人数</span>
            <strong>{{ summary.low_count }}</strong>
          </el-card>
        </el-col>
        <el-col :xs="24" :sm="8">
          <el-card class="summary-card" shadow="never">
            <span>预警线</span>
            <strong>{{ summary.threshold }} 分</strong>
          </el-card>
        </el-col>
      </el-row>

      <el-card class="points-card" shadow="never">
        <el-tabs v-model="activeTab" @tab-change="handleTabChange">
          <el-tab-pane label="学生积分" name="students">
            <el-form :inline="true" @submit.prevent="searchStudents">
              <el-form-item label="关键词">
                <el-input
                  v-model="studentFilters.keyword"
                  placeholder="姓名 / 用户名 / 学号"
                  clearable
                  style="width: 220px"
                  :prefix-icon="Search"
                  @keyup.enter="searchStudents"
                />
              </el-form-item>
              <el-form-item>
                <el-switch
                  v-model="studentFilters.low_only"
                  active-text="仅看低分预警"
                  @change="searchStudents"
                />
              </el-form-item>
              <el-form-item>
                <el-button type="primary" :icon="Search" @click="searchStudents">
                  查询
                </el-button>
                <el-button :icon="Refresh" @click="resetStudents">重置</el-button>
              </el-form-item>
            </el-form>
            <el-table v-loading="studentLoading" :data="studentRows" stripe>
              <el-table-column prop="real_name" label="姓名" min-width="110" />
              <el-table-column prop="username" label="用户名" min-width="120" />
              <el-table-column label="学号" min-width="130">
                <template #default="{ row }">{{ row.student_no || '—' }}</template>
              </el-table-column>
              <el-table-column label="当前积分" width="110">
                <template #default="{ row }">
                  <strong :class="{ 'low-score': row.low }">
                    {{ row.points_balance }}
                  </strong>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="110">
                <template #default="{ row }">
                  <el-tag
                    :type="row.low ? 'danger' : 'success'"
                    effect="light"
                    round
                  >
                    {{ row.low ? '低分预警' : '正常' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="120">
                <template #default="{ row }">
                  <el-button link type="primary" :icon="View" @click="viewStudentLedger(row)">
                    查看台账
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
            <div class="pagination-wrap">
              <el-pagination
                v-model:current-page="studentFilters.page"
                v-model:page-size="studentFilters.page_size"
                :total="studentTotal"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
                @current-change="loadStudentPoints"
                @size-change="searchStudents"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="积分台账" name="ledger">
            <el-form :inline="true" @submit.prevent="searchLedger">
              <el-form-item label="学生">
                <el-select
                  v-model="ledgerFilters.user_id"
                  placeholder="全部学生"
                  clearable
                  filterable
                  style="width: 220px"
                >
                  <el-option
                    v-for="student in students"
                    :key="student.id"
                    :label="`${student.real_name}（${student.username}）`"
                    :value="student.id"
                  />
                </el-select>
              </el-form-item>
              <el-form-item>
                <el-button type="primary" :icon="Search" @click="searchLedger">
                  查询
                </el-button>
                <el-button :icon="Refresh" @click="resetLedger">重置</el-button>
              </el-form-item>
            </el-form>
            <el-table v-loading="ledgerLoading" :data="ledgerRows" stripe>
              <el-table-column label="时间" min-width="165">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
              <el-table-column prop="user_name" label="学生" min-width="100" />
              <el-table-column label="变动" width="90">
                <template #default="{ row }">
                  <span class="change-value" :class="changeClass(row.change_value)">
                    {{ changeText(row.change_value) }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column prop="reason" label="原因" min-width="300" />
              <el-table-column label="变动后积分" width="110">
                <template #default="{ row }">
                  <strong>{{ row.balance_after }}</strong>
                </template>
              </el-table-column>
              <el-table-column label="关联" min-width="140">
                <template #default="{ row }">
                  <span v-if="row.violation_id">违规 #{{ row.violation_id }}</span>
                  <span v-if="row.order_id"> · 整改单 #{{ row.order_id }}</span>
                  <span v-if="!row.violation_id && !row.order_id">—</span>
                </template>
              </el-table-column>
            </el-table>
            <div class="pagination-wrap">
              <el-pagination
                v-model:current-page="ledgerFilters.page"
                v-model:page-size="ledgerFilters.page_size"
                :total="ledgerTotal"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
                @current-change="loadLedger"
                @size-change="searchLedger"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="积分规则" name="rules">
            <el-alert
              v-if="!isAdmin"
              type="info"
              :closable="false"
              title="实验室管理员可查看积分规则；仅系统管理员可修改。"
              class="rules-tip"
            />
            <el-table v-loading="rulesLoading" :data="rules" stripe>
              <el-table-column label="违规类型" min-width="160">
                <template #default="{ row }">
                  {{ ruleTypeLabel(row.violation_type) }}
                </template>
              </el-table-column>
              <el-table-column prop="deduct_points" label="单次扣分" width="110" />
              <el-table-column prop="overdue_extra_points" label="逾期追加扣分" width="130" />
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag :type="row.enabled ? 'success' : 'info'" effect="light" round>
                    {{ row.enabled ? '启用' : '停用' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="description" label="说明" min-width="220" />
              <el-table-column label="操作" width="100">
                <template #default="{ row }">
                  <el-button
                    link
                    type="primary"
                    :icon="EditPen"
                    :disabled="!isAdmin"
                    @click="openRuleEdit(row)"
                  >
                    编辑
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </el-card>
    </template>

    <el-dialog v-model="ruleDialog" title="编辑积分规则" width="480px">
      <el-form label-width="110px">
        <el-form-item label="违规类型">
          <el-input :model-value="ruleTypeLabel(ruleForm.violation_type)" disabled />
        </el-form-item>
        <el-form-item label="单次扣分">
          <el-input-number
            v-model="ruleForm.deduct_points"
            :min="0"
            :max="1000"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="逾期追加扣分">
          <el-input-number
            v-model="ruleForm.overdue_extra_points"
            :min="0"
            :max="1000"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="ruleForm.enabled" active-text="启用" inactive-text="停用" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="ruleForm.description" placeholder="规则说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleDialog = false">取消</el-button>
        <el-button type="primary" :loading="savingRule" @click="saveRule">
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.header-actions {
  display: flex;
  gap: 10px;
}

.balance-panel {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 16px;
  padding: 28px 32px;
  border-radius: 16px;
  background:
    radial-gradient(circle at 90% 10%, rgba(230, 162, 60, 0.28), transparent 38%),
    linear-gradient(135deg, #102f52, #16446f);
  color: #fff;
}

.balance-panel.low {
  background:
    radial-gradient(circle at 90% 10%, rgba(245, 108, 108, 0.32), transparent 38%),
    linear-gradient(135deg, #4d1f2a, #6b2735);
}

.balance-label {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 8px;
  color: rgba(255, 255, 255, 0.7);
  font-size: 13px;
}

.balance-number {
  margin-bottom: 10px;
  font-size: 52px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: 0.02em;
}

.balance-right {
  display: flex;
  gap: 36px;
}

.balance-right > div {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.balance-right span {
  color: rgba(255, 255, 255, 0.55);
  font-size: 12px;
}

.balance-right strong {
  color: rgba(255, 255, 255, 0.9);
  font-size: 14px;
}

.low-alert {
  margin-bottom: 16px;
}

.summary-row {
  margin-bottom: 16px;
}

.summary-card {
  margin-bottom: 16px;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
}

.summary-card :deep(.el-card__body) {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 18px 20px;
}

.summary-card span {
  color: #8a98ad;
  font-size: 13px;
}

.summary-card strong {
  color: #1f2d3d;
  font-size: 26px;
}

.summary-card.warning strong {
  color: #f56c6c;
}

.points-card {
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
}

.points-card :deep(.el-card__header) {
  padding: 14px 18px;
}

.points-card :deep(.el-card__body) {
  padding: 8px 16px 16px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #31445f;
  font-weight: 600;
}

.total-hint {
  color: #8a98ad;
  font-size: 12px;
  font-weight: 400;
}

.change-value {
  font-weight: 700;
}

.change-value.plus {
  color: #2f9e44;
}

.change-value.minus {
  color: #f56c6c;
}

.low-score {
  color: #f56c6c;
}

.rules-tip {
  margin-bottom: 12px;
}

@media (max-width: 768px) {
  .balance-panel {
    flex-direction: column;
    align-items: flex-start;
  }

  .balance-right {
    flex-wrap: wrap;
    gap: 18px;
  }
}
</style>
