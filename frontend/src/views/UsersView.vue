<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import {
  createUser,
  listUsers,
  updateUser,
} from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import {
  formatTime,
  getErrorMessage,
  roleLabels,
} from '@/utils/format'

const auth = useAuthStore()
const isAdmin = computed(() => auth.isAdmin)

const roleOptions = [
  { value: 'admin', label: '系统管理员' },
  { value: 'lab_admin', label: '实验室管理员' },
  { value: 'student', label: '学生' },
]

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const filters = reactive({
  keyword: '',
  role: '',
  page: 1,
  page_size: 10,
})

const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const formRef = ref()
const form = reactive({
  username: '',
  password: '',
  real_name: '',
  role: 'student',
  student_no: '',
  phone: '',
  is_active: true,
})

const formRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 50, message: '长度 3–50 位', trigger: 'blur' },
  ],
  password: [
    {
      validator: (rule, value, callback) => {
        if (!editingId.value && !value) {
          callback(new Error('请输入初始密码'))
        } else if (value && value.length < 6) {
          callback(new Error('密码至少 6 位'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
  real_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
}

async function load() {
  loading.value = true
  try {
    const { data } = await listUsers({
      page: filters.page,
      page_size: filters.page_size,
      keyword: filters.keyword || undefined,
      role: filters.role || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载用户列表失败'))
  } finally {
    loading.value = false
  }
}

function search() {
  filters.page = 1
  load()
}

function reset() {
  filters.keyword = ''
  filters.role = ''
  filters.page = 1
  load()
}

function resetValidation() {
  formRef.value?.clearValidate?.()
}

function openCreate() {
  editingId.value = null
  Object.assign(form, {
    username: '',
    password: '',
    real_name: '',
    role: 'student',
    student_no: '',
    phone: '',
    is_active: true,
  })
  dialogVisible.value = true
  nextTick(resetValidation)
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, {
    username: row.username,
    password: '',
    real_name: row.real_name,
    role: row.role,
    student_no: row.student_no || '',
    phone: row.phone || '',
    is_active: row.is_active,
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
      real_name: form.real_name,
      role: form.role,
      student_no: form.student_no || null,
      phone: form.phone || null,
      is_active: form.is_active,
    }
    if (form.password) payload.password = form.password
    if (editingId.value) {
      await updateUser(editingId.value, payload)
      ElMessage.success('用户已更新')
    } else {
      payload.username = form.username
      payload.password = form.password
      await createUser(payload)
      ElMessage.success('用户已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存用户失败'))
  } finally {
    saving.value = false
  }
}

async function toggleActive(row) {
  const action = row.is_active ? '禁用' : '启用'
  try {
    await ElMessageBox.confirm(
      `确定${action}用户「${row.real_name || row.username}」吗？`,
      '提示',
      { type: 'warning', confirmButtonText: action, cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await updateUser(row.id, { is_active: !row.is_active })
    ElMessage.success(`已${action}`)
    await load()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, `${action}失败`))
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>用户管理</h2>
        <p>维护系统账号、角色与启用状态；实验室管理员仅可查看</p>
      </div>
      <el-button
        v-if="isAdmin"
        type="primary"
        :icon="Plus"
        @click="openCreate"
      >
        新增用户
      </el-button>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent="search">
        <el-form-item label="关键词">
          <el-input
            v-model="filters.keyword"
            placeholder="用户名 / 姓名 / 学号"
            clearable
            style="width: 230px"
            :prefix-icon="Search"
            @keyup.enter="search"
          />
        </el-form-item>
        <el-form-item label="角色">
          <el-select
            v-model="filters.role"
            placeholder="全部角色"
            clearable
            style="width: 160px"
          >
            <el-option
              v-for="item in roleOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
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
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column prop="real_name" label="姓名" min-width="100" />
        <el-table-column label="学号" min-width="130">
          <template #default="{ row }">{{ row.student_no || '—' }}</template>
        </el-table-column>
        <el-table-column label="角色" min-width="130">
          <template #default="{ row }">
            <el-tag
              :type="
                row.role === 'admin'
                  ? 'danger'
                  : row.role === 'lab_admin'
                    ? 'warning'
                    : 'info'
              "
              effect="light"
            >
              {{ roleLabels[row.role] || row.role }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="电话" min-width="130">
          <template #default="{ row }">{{ row.phone || '—' }}</template>
        </el-table-column>
        <el-table-column prop="points_balance" label="积分" width="80" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" effect="light" round>
              {{ row.is_active ? '启用' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最近登录" min-width="165">
          <template #default="{ row }">{{ formatTime(row.last_login_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :disabled="!isAdmin" @click="openEdit(row)">
              编辑
            </el-button>
            <el-button
              link
              :type="row.is_active ? 'danger' : 'success'"
              :disabled="!isAdmin || row.id === auth.user?.id"
              @click="toggleActive(row)"
            >
              {{ row.is_active ? '禁用' : '启用' }}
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
      :title="editingId ? '编辑用户' : '新增用户'"
      width="500px"
      @closed="resetValidation"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="90px"
      >
        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="form.username"
            :disabled="Boolean(editingId)"
            placeholder="3–50 位"
          />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            :placeholder="editingId ? '不修改请留空' : '至少 6 位初始密码'"
            autocomplete="new-password"
          />
        </el-form-item>
        <el-form-item label="姓名" prop="real_name">
          <el-input v-model="form.real_name" placeholder="真实姓名" />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="form.role" style="width: 100%">
            <el-option
              v-for="item in roleOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="学号">
          <el-input v-model="form.student_no" placeholder="学生可选填" />
        </el-form-item>
        <el-form-item label="电话">
          <el-input v-model="form.phone" placeholder="可选" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch
            v-model="form.is_active"
            active-text="启用"
            inactive-text="禁用"
            :disabled="Boolean(editingId) && editingId === auth.user?.id"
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
