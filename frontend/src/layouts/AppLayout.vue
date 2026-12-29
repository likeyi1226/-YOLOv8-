<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowDown,
  Bell,
  Calendar,
  Coin,
  DataAnalysis,
  Document,
  DocumentChecked,
  Download,
  House,
  Lock,
  Monitor,
  OfficeBuilding,
  Setting,
  User,
  VideoCamera,
} from '@element-plus/icons-vue'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notifications'
import { getErrorMessage, roleLabels } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const notifications = useNotificationStore()

const menuItems = computed(() => {
  const items = [{ path: '/dashboard', label: '工作台', icon: House }]
  if (auth.canManageBaseConfig) {
    items.push(
      { path: '/users', label: '用户管理', icon: User },
      { path: '/labs', label: '实验室管理', icon: OfficeBuilding },
      { path: '/cameras', label: '摄像头管理', icon: VideoCamera },
      { path: '/monitor', label: '实时监控', icon: Monitor },
      { path: '/rules', label: '检测规则', icon: Setting },
      { path: '/violations', label: '违规记录', icon: Document },
    )
  }
  items.push({
    path: '/rectifications',
    label: auth.role === 'student' ? '我的整改' : '整改复查',
    icon: DocumentChecked,
  })
  items.push({
    path: '/points',
    label: auth.role === 'student' ? '我的积分' : '安全积分',
    icon: Coin,
  })
  items.push({
    path: '/access',
    label: auth.role === 'student' ? '准入登记' : '准入审批',
    icon: Calendar,
  })
  items.push({ path: '/notifications', label: '消息中心', icon: Bell })
  if (auth.canManageBaseConfig) {
    items.push({ path: '/analytics', label: '统计分析', icon: DataAnalysis })
    items.push({ path: '/reports', label: '报表导出', icon: Download })
  }
  return items
})

const pageTitle = computed(() => route.meta.title || '工作台')
const displayName = computed(
  () => auth.user?.real_name || auth.user?.username || '用户',
)

const passwordDialog = ref(false)
const passwordSubmitting = ref(false)
const passwordForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

function openPasswordDialog() {
  passwordForm.old_password = ''
  passwordForm.new_password = ''
  passwordForm.confirm_password = ''
  passwordDialog.value = true
}

async function submitPassword() {
  if (!passwordForm.old_password) {
    ElMessage.warning('请输入原密码')
    return
  }
  if (passwordForm.new_password.length < 6) {
    ElMessage.warning('新密码至少 6 位')
    return
  }
  if (passwordForm.new_password !== passwordForm.confirm_password) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  if (passwordForm.new_password === passwordForm.old_password) {
    ElMessage.warning('新密码不能与原密码相同')
    return
  }
  passwordSubmitting.value = true
  try {
    await http.post('/auth/change-password', {
      old_password: passwordForm.old_password,
      new_password: passwordForm.new_password,
    })
    ElMessage.success('密码修改成功')
    passwordDialog.value = false
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '密码修改失败'))
  } finally {
    passwordSubmitting.value = false
  }
}

function handleCommand(command) {
  if (command === 'password') {
    openPasswordDialog()
  } else if (command === 'logout') {
    notifications.reset()
    auth.logout()
    router.replace('/login')
    ElMessage.success('已退出登录')
  }
}

onMounted(() => notifications.startPolling(8000))
onUnmounted(() => notifications.stopPolling())
</script>

<template>
  <el-container class="app-layout">
    <el-aside width="220px" class="app-aside">
      <div class="brand">
        <div class="brand-mark">明</div>
        <div class="brand-text">
          <strong>明安实验室</strong>
          <span>安全行为智能监测</span>
        </div>
      </div>
      <el-menu
        :default-active="route.path"
        router
        class="side-menu"
        background-color="transparent"
        text-color="rgba(255,255,255,0.72)"
        active-text-color="#ffffff"
      >
        <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
      <div class="aside-footer">M1–M10 · 监测整改分析闭环</div>
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <div class="header-title">
          <span class="page-title">{{ pageTitle }}</span>
          <span class="header-sub">明安实验室安全行为智能监测系统</span>
        </div>
        <div class="header-actions">
          <el-badge
            :value="notifications.unreadCount"
            :max="99"
            :hidden="notifications.unreadCount === 0"
            class="notice-badge"
          >
            <button
              type="button"
              class="notice-bell"
              title="消息中心"
              aria-label="消息中心"
              @click="router.push('/notifications')"
            >
              <el-icon><Bell /></el-icon>
            </button>
          </el-badge>
          <el-dropdown trigger="click" @command="handleCommand">
          <span class="user-entry">
            <el-avatar :size="30">{{ displayName.slice(0, 1) }}</el-avatar>
            <span class="user-name">{{ displayName }}</span>
            <el-tag size="small" effect="plain" round>
              {{ roleLabels[auth.role] || auth.role }}
            </el-tag>
            <el-icon><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="password" :icon="Lock">
                修改密码
              </el-dropdown-item>
              <el-dropdown-item command="logout" divided>
                退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
          </el-dropdown>
        </div>
      </el-header>

      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>

  <el-dialog v-model="passwordDialog" title="修改密码" width="420px">
    <el-form label-width="90px">
      <el-form-item label="原密码">
        <el-input
          v-model="passwordForm.old_password"
          type="password"
          show-password
        />
      </el-form-item>
      <el-form-item label="新密码">
        <el-input
          v-model="passwordForm.new_password"
          type="password"
          show-password
          placeholder="至少 6 位"
        />
      </el-form-item>
      <el-form-item label="确认密码">
        <el-input
          v-model="passwordForm.confirm_password"
          type="password"
          show-password
          placeholder="再次输入新密码"
          @keyup.enter="submitPassword"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="passwordDialog = false">取消</el-button>
      <el-button
        type="primary"
        :loading="passwordSubmitting"
        @click="submitPassword"
      >
        确定
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.header-actions {
  display: flex;
  align-items: center;
  gap: 14px;
}

.notice-bell {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 1px solid rgba(15, 42, 74, 0.08);
  border-radius: 50%;
  color: #4a5d78;
  background: #fff;
  cursor: pointer;
  transition: color 0.2s, border-color 0.2s;
  font-size: 17px;
}

.notice-bell:hover {
  color: #409eff;
  border-color: rgba(64, 158, 255, 0.45);
}
</style>
