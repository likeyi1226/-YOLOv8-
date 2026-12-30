<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import {
  createCamera,
  deleteCamera,
  listCameras,
  updateCamera,
} from '@/api/cameras'
import { listLabs } from '@/api/labs'
import { useAuthStore } from '@/stores/auth'
import { formatTime, getErrorMessage } from '@/utils/format'

const auth = useAuthStore()
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const labs = ref([])
const filters = reactive({
  lab_id: '',
  keyword: '',
  page: 1,
  page_size: 10,
})

const manageableLabs = computed(() =>
  labs.value.filter(
    (lab) => auth.isAdmin || lab.manager_id === auth.user?.id,
  ),
)

const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const formRef = ref()
const form = reactive({
  lab_id: null,
  name: '',
  stream_url: '',
  source_type: 'file',
  status: 'active',
})

function validateStreamUrl(_rule, value, callback) {
  const url = String(value || '').trim()
  if (!url) {
    callback(new Error('请输入视频源地址'))
    return
  }
  if (form.source_type === 'rtsp') {
    if (!/^rtsps?:\/\//i.test(url)) {
      callback(new Error('RTSP 源地址必须以 rtsp:// 或 rtsps:// 开头'))
      return
    }
  } else if (/^(rtsp|rtsps|https?|file):\/\//i.test(url)) {
    callback(
      new Error(
        '本地视频请填写本地路径，如 storage/sample.mp4；网络摄像头请将源类型改为 RTSP',
      ),
    )
    return
  }
  callback()
}

const formRules = {
  lab_id: [{ required: true, message: '请选择所属实验室', trigger: 'change' }],
  name: [{ required: true, message: '请输入摄像头名称', trigger: 'blur' }],
  stream_url: [
    { validator: validateStreamUrl, trigger: ['blur', 'change'] },
  ],
}

function handleSourceTypeChange() {
  nextTick(() => {
    const validation = formRef.value?.validateField?.('stream_url')
    if (validation?.catch) validation.catch(() => {})
  })
}

async function loadLabs() {
  try {
    const { data } = await listLabs({ page: 1, page_size: 200 })
    labs.value = data.items
  } catch {
    labs.value = []
  }
}

async function load() {
  loading.value = true
  try {
    const { data } = await listCameras({
      page: filters.page,
      page_size: filters.page_size,
      lab_id: filters.lab_id || undefined,
      keyword: filters.keyword || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载摄像头列表失败'))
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
  filters.keyword = ''
  filters.page = 1
  load()
}

function resetValidation() {
  formRef.value?.clearValidate?.()
}

function openCreate() {
  editingId.value = null
  Object.assign(form, {
    lab_id: manageableLabs.value[0]?.id ?? null,
    name: '',
    stream_url: '',
    source_type: 'file',
    status: 'active',
  })
  dialogVisible.value = true
  nextTick(resetValidation)
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, {
    lab_id: row.lab_id,
    name: row.name,
    stream_url: row.stream_url || '',
    source_type: row.source_type,
    status: row.status,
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
  saving.value = true
  try {
    const payload = {
      lab_id: form.lab_id,
      name: form.name,
      stream_url: form.stream_url,
      source_type: form.source_type,
      status: form.status,
    }
    if (editingId.value) {
      await updateCamera(editingId.value, payload)
      ElMessage.success('摄像头已更新')
    } else {
      await createCamera(payload)
      ElMessage.success('摄像头已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存摄像头失败'))
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(
      `确定删除摄像头「${row.name}」吗？其下绑定的检测规则也会被删除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await deleteCamera(row.id)
    ElMessage.success('摄像头已删除')
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除摄像头失败'))
  }
}

onMounted(async () => {
  await loadLabs()
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>摄像头管理</h2>
        <p>配置本地视频文件或 RTSP 视频源，供检测规则绑定</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">
        新增摄像头
      </el-button>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent="search">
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
        <el-form-item label="关键词">
          <el-input
            v-model="filters.keyword"
            placeholder="摄像头名称"
            clearable
            style="width: 200px"
            :prefix-icon="Search"
            @keyup.enter="search"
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
        <el-table-column prop="name" label="摄像头名称" min-width="170" />
        <el-table-column label="所属实验室" min-width="160">
          <template #default="{ row }">{{ row.lab_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="源类型" width="110">
          <template #default="{ row }">
            <el-tag effect="plain" round>
              {{ row.source_type === 'rtsp' ? 'RTSP' : '本地视频' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          prop="stream_url"
          label="视频源地址"
          min-width="220"
          show-overflow-tooltip
        >
          <template #default="{ row }">{{ row.stream_url || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag
              :type="row.status === 'active' ? 'success' : 'info'"
              effect="light"
              round
            >
              {{ row.status === 'active' ? '启用' : '停用' }}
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
      :title="editingId ? '编辑摄像头' : '新增摄像头'"
      width="560px"
      @closed="resetValidation"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="100px"
      >
        <el-form-item label="所属实验室" prop="lab_id">
          <el-select
            v-model="form.lab_id"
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
        <el-form-item label="摄像头名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：A301 入口摄像头" />
        </el-form-item>
        <el-form-item label="源类型" prop="source_type">
          <el-radio-group
            v-model="form.source_type"
            @change="handleSourceTypeChange"
          >
            <el-radio value="file">本地视频文件</el-radio>
            <el-radio value="rtsp">RTSP 摄像头</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="视频源地址" prop="stream_url">
          <el-input
            v-model="form.stream_url"
            :placeholder="
              form.source_type === 'rtsp'
                ? '例如：rtsp://127.0.0.1:554/stream1'
                : '例如：storage/sample.mp4'
            "
          />
          <div class="source-hint">
            本地视频填写项目内相对路径或本机路径；RTSP 必须填写 rtsp:// 或
            rtsps:// 地址。
          </div>
        </el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="form.status">
            <el-radio value="active">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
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
.source-hint {
  margin-top: 4px;
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.6;
}
</style>
