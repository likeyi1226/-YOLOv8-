<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import { createLab, listLabs, updateLab } from '@/api/labs'
import { listUsers } from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import {
  formatTime,
  getErrorMessage,
  toTimeString,
} from '@/utils/format'

const auth = useAuthStore()
const canCreate = computed(() => auth.isAdmin)
const loading = ref(false)
const rows = ref([])
const total = ref(0)
const filters = reactive({
  keyword: '',
  status: '',
  page: 1,
  page_size: 10,
})
const managerOptions = ref([])

const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const editingManagerName = ref('未指定')
const formRef = ref()

function defaultForm() {
  return {
    name: '',
    location: '',
    manager_id: null,
    open_start: '08:00:00',
    open_end: '22:00:00',
    description: '',
    status: 'active',
  }
}

const form = reactive(defaultForm())
const formRules = {
  name: [{ required: true, message: '请输入实验室名称', trigger: 'blur' }],
  open_start: [{ required: true, message: '请选择开放开始时间', trigger: 'change' }],
  open_end: [{ required: true, message: '请选择开放结束时间', trigger: 'change' }],
}

function canEdit(row) {
  return (
    auth.isAdmin ||
    (auth.isLabAdmin && row.manager_id === auth.user?.id)
  )
}

async function load() {
  loading.value = true
  try {
    const { data } = await listLabs({
      page: filters.page,
      page_size: filters.page_size,
      keyword: filters.keyword || undefined,
      status: filters.status || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载实验室列表失败'))
  } finally {
    loading.value = false
  }
}

async function loadManagers() {
  if (!auth.isAdmin) return
  try {
    const { data } = await listUsers({ page: 1, page_size: 200 })
    managerOptions.value = data.items.filter(
      (user) =>
        ['admin', 'lab_admin'].includes(user.role) && user.is_active,
    )
  } catch {
    managerOptions.value = []
  }
}

function search() {
  filters.page = 1
  load()
}

function reset() {
  filters.keyword = ''
  filters.status = ''
  filters.page = 1
  load()
}

function resetValidation() {
  formRef.value?.clearValidate?.()
}

function openCreate() {
  if (!canCreate.value) return
  editingId.value = null
  editingManagerName.value = '未指定'
  Object.assign(form, defaultForm())
  dialogVisible.value = true
  nextTick(resetValidation)
}

function openEdit(row) {
  if (!canEdit(row)) return
  editingId.value = row.id
  editingManagerName.value = row.manager_name || '未指定'
  Object.assign(form, {
    name: row.name,
    location: row.location || '',
    manager_id: row.manager_id,
    open_start: toTimeString(row.open_start),
    open_end: toTimeString(row.open_end),
    description: row.description || '',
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
      name: form.name,
      location: form.location,
      open_start: form.open_start,
      open_end: form.open_end,
      description: form.description || null,
      status: form.status,
    }
    if (auth.isAdmin) {
      payload.manager_id = form.manager_id ?? null
    }
    if (editingId.value) {
      await updateLab(editingId.value, payload)
      ElMessage.success('实验室已更新')
    } else {
      await createLab(payload)
      ElMessage.success('实验室已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存实验室失败'))
  } finally {
    saving.value = false
  }
}

async function toggleStatus(row) {
  if (!canEdit(row)) return
  const nextStatus = row.status === 'active' ? 'disabled' : 'active'
  const action = nextStatus === 'disabled' ? '停用' : '启用'
  try {
    await ElMessageBox.confirm(
      `确定${action}实验室「${row.name}」吗？`,
      '提示',
      { type: 'warning', confirmButtonText: action, cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await updateLab(row.id, { status: nextStatus })
    ElMessage.success(`已${action}`)
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, `${action}失败`))
  }
}

onMounted(async () => {
  await loadManagers()
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>实验室管理</h2>
        <p>维护实验室、开放时段与负责人；实验室管理员只能编辑自己负责的实验室</p>
      </div>
      <el-button
        v-if="canCreate"
        type="primary"
        :icon="Plus"
        @click="openCreate"
      >
        新增实验室
      </el-button>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent="search">
        <el-form-item label="关键词">
          <el-input
            v-model="filters.keyword"
            placeholder="实验室名称 / 位置"
            clearable
            style="width: 230px"
            :prefix-icon="Search"
            @keyup.enter="search"
          />
        </el-form-item>
        <el-form-item label="状态">
          <el-select
            v-model="filters.status"
            placeholder="全部状态"
            clearable
            style="width: 140px"
          >
            <el-option label="启用" value="active" />
            <el-option label="停用" value="disabled" />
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
        <el-table-column prop="name" label="实验室名称" min-width="170" />
        <el-table-column label="位置" min-width="140">
          <template #default="{ row }">{{ row.location || '—' }}</template>
        </el-table-column>
        <el-table-column label="负责人" min-width="120">
          <template #default="{ row }">{{ row.manager_name || '未指定' }}</template>
        </el-table-column>
        <el-table-column label="开放时间" width="130">
          <template #default="{ row }">
            {{ String(row.open_start).slice(0, 5) }}–{{ String(row.open_end).slice(0, 5) }}
          </template>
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
        <el-table-column label="描述" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.description || '—' }}</template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="165">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button
              link
              type="primary"
              :disabled="!canEdit(row)"
              @click="openEdit(row)"
            >
              编辑
            </el-button>
            <el-button
              link
              :type="row.status === 'active' ? 'danger' : 'success'"
              :disabled="!canEdit(row)"
              @click="toggleStatus(row)"
            >
              {{ row.status === 'active' ? '停用' : '启用' }}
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
      v-model="dialogVisible"
      :title="editingId ? '编辑实验室' : '新增实验室'"
      width="560px"
      @closed="resetValidation"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="100px"
      >
        <el-form-item label="实验室名称" prop="name">
          <el-input v-model="form.name" placeholder="例如：明安人工智能实验室" />
        </el-form-item>
        <el-form-item label="位置">
          <el-input v-model="form.location" placeholder="例如：实验楼A301" />
        </el-form-item>
        <el-form-item v-if="auth.isAdmin" label="负责人">
          <el-select
            v-model="form.manager_id"
            clearable
            placeholder="未指定"
            style="width: 100%"
          >
            <el-option
              v-for="user in managerOptions"
              :key="user.id"
              :label="`${user.real_name}（${user.username}）`"
              :value="user.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-else label="负责人">
          <el-input :model-value="editingManagerName" disabled />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="开放开始" prop="open_start">
              <el-time-picker
                v-model="form.open_start"
                value-format="HH:mm:ss"
                format="HH:mm"
                placeholder="选择时间"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="开放结束" prop="open_end">
              <el-time-picker
                v-model="form.open_end"
                value-format="HH:mm:ss"
                format="HH:mm"
                placeholder="选择时间"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="状态">
          <el-radio-group v-model="form.status">
            <el-radio value="active">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="2"
            placeholder="可选"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
