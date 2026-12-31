<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import { listCameras } from '@/api/cameras'
import { listLabs } from '@/api/labs'
import {
  createRule,
  deleteRule,
  listRules,
  updateRule,
} from '@/api/rules'
import { useAuthStore } from '@/stores/auth'
import {
  formatTime,
  getErrorMessage,
  ppeLabelMap,
  ppeOptions,
} from '@/utils/format'

const auth = useAuthStore()
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const labs = ref([])
const cameras = ref([])
const filters = reactive({
  lab_id: '',
  page: 1,
  page_size: 10,
})

const manageableLabs = computed(() =>
  labs.value.filter(
    (lab) => auth.isAdmin || lab.manager_id === auth.user?.id,
  ),
)

function defaultForm() {
  return {
    lab_id: null,
    camera_id: null,
    name: '默认规则',
    required_ppe: [],
    conf_threshold: 0.5,
    confirm_frames: 5,
    cooldown_sec: 30,
    danger_zone_json: '',
    intrusion_enabled: false,
  }
}

const form = reactive(defaultForm())
const formCameras = computed(() =>
  cameras.value.filter((camera) => camera.lab_id === form.lab_id),
)

const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const formRef = ref()
const formRules = {
  lab_id: [{ required: true, message: '请选择实验室', trigger: 'change' }],
  name: [{ required: true, message: '请输入规则名称', trigger: 'blur' }],
}

watch(
  () => form.lab_id,
  (newLabId, oldLabId) => {
    if (newLabId === oldLabId) return
    const currentCamera = cameras.value.find(
      (camera) => camera.id === form.camera_id,
    )
    if (currentCamera && currentCamera.lab_id !== newLabId) {
      form.camera_id = null
    }
  },
)

async function loadLabs() {
  try {
    const { data } = await listLabs({ page: 1, page_size: 200 })
    labs.value = data.items
  } catch {
    labs.value = []
  }
}

async function loadCameras() {
  try {
    const { data } = await listCameras({ page: 1, page_size: 200 })
    cameras.value = data.items
  } catch {
    cameras.value = []
  }
}

async function load() {
  loading.value = true
  try {
    const { data } = await listRules({
      page: filters.page,
      page_size: filters.page_size,
      lab_id: filters.lab_id || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载检测规则失败'))
  } finally {
    loading.value = false
  }
}

function search() {
  filters.page = 1
  load()
}

function reset() {
  filters.lab_id = ''
  filters.page = 1
  load()
}

function resetValidation() {
  formRef.value?.clearValidate?.()
}

function openCreate() {
  editingId.value = null
  Object.assign(form, defaultForm(), {
    lab_id: manageableLabs.value[0]?.id ?? null,
  })
  dialogVisible.value = true
  nextTick(resetValidation)
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, {
    lab_id: row.lab_id,
    camera_id: row.camera_id,
    name: row.name,
    required_ppe: [...(row.required_ppe || [])],
    conf_threshold: row.conf_threshold,
    confirm_frames: row.confirm_frames,
    cooldown_sec: row.cooldown_sec,
    danger_zone_json: row.danger_zone_json
      ? JSON.stringify(row.danger_zone_json)
      : '',
    intrusion_enabled: row.intrusion_enabled,
  })
  dialogVisible.value = true
  nextTick(resetValidation)
}

async function submit() {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  let zone = null
  if (form.danger_zone_json.trim()) {
    try {
      zone = JSON.parse(form.danger_zone_json)
    } catch {
      ElMessage.warning('危险区域 JSON 格式不正确')
      return
    }
  }
  saving.value = true
  try {
    const payload = {
      lab_id: form.lab_id,
      camera_id: form.camera_id || null,
      name: form.name,
      required_ppe: form.required_ppe,
      conf_threshold: form.conf_threshold,
      confirm_frames: form.confirm_frames,
      cooldown_sec: form.cooldown_sec,
      danger_zone_json: zone,
      intrusion_enabled: form.intrusion_enabled,
    }
    if (editingId.value) {
      await updateRule(editingId.value, payload)
      ElMessage.success('检测规则已更新')
    } else {
      await createRule(payload)
      ElMessage.success('检测规则已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存检测规则失败'))
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除检测规则「${row.name}」吗？`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteRule(row.id)
    ElMessage.success('检测规则已删除')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除检测规则失败'))
  }
}

onMounted(async () => {
  await Promise.all([loadLabs(), loadCameras()])
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>检测规则</h2>
        <p>配置必戴装备、置信度阈值、连续确认帧数、冷却时间与危险区域</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">
        新增规则
      </el-button>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent="search">
        <el-form-item label="实验室">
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
        <el-table-column prop="name" label="规则名称" min-width="150" />
        <el-table-column label="实验室" min-width="150">
          <template #default="{ row }">{{ row.lab_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="绑定摄像头" min-width="150">
          <template #default="{ row }">
            {{ row.camera_name || '实验室默认' }}
          </template>
        </el-table-column>
        <el-table-column label="必戴装备" min-width="180">
          <template #default="{ row }">
            <div v-if="row.required_ppe?.length" class="tag-list">
              <el-tag
                v-for="code in row.required_ppe"
                :key="code"
                size="small"
                effect="plain"
              >
                {{ ppeLabelMap[code] || code }}
              </el-tag>
            </div>
            <span v-else style="color: #b3bfd0">未配置</span>
          </template>
        </el-table-column>
        <el-table-column label="置信度" width="90">
          <template #default="{ row }">{{ row.conf_threshold }}</template>
        </el-table-column>
        <el-table-column label="连续帧" width="80">
          <template #default="{ row }">{{ row.confirm_frames }}</template>
        </el-table-column>
        <el-table-column label="冷却(秒)" width="90">
          <template #default="{ row }">{{ row.cooldown_sec }}</template>
        </el-table-column>
        <el-table-column label="入侵检测" width="100">
          <template #default="{ row }">
            <el-tag
              :type="row.intrusion_enabled ? 'success' : 'info'"
              effect="light"
              round
            >
              {{ row.intrusion_enabled ? '启用' : '关闭' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="165">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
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
      v-model="dialogVisible"
      :title="editingId ? '编辑检测规则' : '新增检测规则'"
      width="640px"
      @closed="resetValidation"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="105px"
      >
        <el-row :gutter="14">
          <el-col :span="12">
            <el-form-item label="实验室" prop="lab_id">
              <el-select
                v-model="form.lab_id"
                placeholder="请选择实验室"
                style="width: 100%"
              >
                <el-option
                  v-for="lab in manageableLabs"
                  :key="lab.id"
                  :label="lab.name"
                  :value="lab.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="摄像头">
              <el-select
                v-model="form.camera_id"
                placeholder="实验室默认（不绑定）"
                clearable
                :disabled="!form.lab_id"
                style="width: 100%"
              >
                <el-option
                  v-for="camera in formCameras"
                  :key="camera.id"
                  :label="camera.name"
                  :value="camera.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="规则名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：A301 默认规则" />
        </el-form-item>
        <el-form-item label="必戴装备">
          <el-checkbox-group v-model="form.required_ppe">
            <el-checkbox
              v-for="item in ppeOptions"
              :key="item.value"
              :value="item.value"
            >
              {{ item.label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <div class="ppe-hint">
          <strong>模型提示：</strong>
          当前 PPE 模型对护目镜、手套相关类别效果较好；实验服（coat）暂无训练数据，安全帽、口罩、防护鞋等类别效果有限，演示时建议优先启用护目镜和手套。
        </div>
        <el-row :gutter="14">
          <el-col :span="8">
            <el-form-item label="置信度阈值">
              <el-input-number
                v-model="form.conf_threshold"
                :min="0.05"
                :max="1"
                :step="0.05"
                :precision="2"
                controls-position="right"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="连续帧数">
              <el-input-number
                v-model="form.confirm_frames"
                :min="1"
                :max="300"
                controls-position="right"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="冷却(秒)">
              <el-input-number
                v-model="form.cooldown_sec"
                :min="0"
                :max="86400"
                controls-position="right"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="入侵检测">
          <el-switch
            v-model="form.intrusion_enabled"
            active-text="启用危险区域入侵检测"
            inactive-text="关闭"
          />
        </el-form-item>
        <el-form-item label="危险区域">
          <el-input
            v-model="form.danger_zone_json"
            type="textarea"
            :rows="3"
            placeholder="[[0.1,0.1],[0.9,0.1],[0.9,0.9],[0.1,0.9]]"
          />
          <div class="form-hint">
            可选。归一化坐标 0–1 的多边形顶点，格式 [[x,y], ...]，M4 将提供可视化绘制。
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.form-hint {
  margin-top: 6px;
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.5;
}

.ppe-hint {
  margin: -6px 0 14px 100px;
  padding: 8px 12px;
  border-radius: 6px;
  color: #8a6d3b;
  background: #fdf6ec;
  font-size: 12px;
  line-height: 1.6;
}
</style>
