<script setup>
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Check, Refresh, Search } from '@element-plus/icons-vue'
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '@/api/notifications'
import { useAuthStore } from '@/stores/auth'
import { useNotificationStore } from '@/stores/notifications'
import { formatTime, getErrorMessage } from '@/utils/format'

const router = useRouter()
const auth = useAuthStore()
const notificationStore = useNotificationStore()

const typeOptions = [
  { value: 'violation', label: '违规告警' },
  { value: 'rectification', label: '整改提醒' },
  { value: 'points', label: '积分预警' },
  { value: 'system', label: '系统消息' },
]
const typeLabels = Object.fromEntries(
  typeOptions.map((item) => [item.value, item.label]),
)
const typeTagTypes = {
  violation: 'danger',
  rectification: 'warning',
  points: 'primary',
  system: 'info',
}

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const markingAll = ref(false)
const filters = reactive({
  type: '',
  unread_only: false,
  page: 1,
  page_size: 10,
})
let pollTimer = null

async function load({ silent = false } = {}) {
  if (!silent) loading.value = true
  try {
    const params = {
      page: filters.page,
      page_size: filters.page_size,
    }
    if (filters.type) params.type = filters.type
    if (filters.unread_only) params.unread_only = true
    const [listRes] = await Promise.all([
      listNotifications(params),
      notificationStore.refreshUnread(),
    ])
    rows.value = listRes.data.items
    total.value = listRes.data.total
  } catch (error) {
    if (!silent) ElMessage.error(getErrorMessage(error, '加载通知失败'))
  } finally {
    if (!silent) loading.value = false
  }
}

function search() {
  filters.page = 1
  load()
}

function resetFilters() {
  filters.type = ''
  filters.unread_only = false
  filters.page = 1
  load()
}

function relatedPath(row) {
  if (row.type === 'violation') {
    return auth.role === 'student' ? '/points' : '/violations'
  }
  if (row.type === 'rectification') return '/rectifications'
  if (row.type === 'points') return '/points'
  return ''
}

function actionLabel(row) {
  if (row.type === 'violation') {
    return auth.role === 'student' ? '查看积分' : '查看违规'
  }
  if (row.type === 'rectification') return '查看整改'
  if (row.type === 'points') return '查看积分'
  return ''
}

async function markRead(row, { navigate = false } = {}) {
  if (!row.read_at) {
    try {
      const { data } = await markNotificationRead(row.id)
      row.read_at = data.read_at
      await notificationStore.refreshUnread()
      if (filters.unread_only) {
        await load({ silent: true })
      }
    } catch (error) {
      ElMessage.error(getErrorMessage(error, '标记已读失败'))
      return
    }
  }
  if (navigate) {
    const path = relatedPath(row)
    if (path) router.push(path)
  }
}

function openRelated(row) {
  markRead(row, { navigate: true })
}

async function markAllRead() {
  if (markingAll.value || notificationStore.unreadCount === 0) return
  markingAll.value = true
  try {
    const { data } = await markAllNotificationsRead()
    ElMessage.success(`已将 ${data.updated} 条消息标为已读`)
    filters.page = 1
    await load()
    await notificationStore.refreshUnread()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '全部标记已读失败'))
  } finally {
    markingAll.value = false
  }
}

onMounted(() => {
  load()
  pollTimer = window.setInterval(() => load({ silent: true }), 8000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <div class="page notifications-page">
    <div class="page-header">
      <div>
        <h2>消息中心</h2>
        <p>
          违规确认、整改派单与复核、安全积分预警等站内消息；每 8 秒自动刷新。
        </p>
      </div>
      <div class="header-actions">
        <el-badge
          :value="notificationStore.unreadCount"
          :max="99"
          :hidden="notificationStore.unreadCount === 0"
        >
          <span class="unread-chip">未读消息</span>
        </el-badge>
        <el-button :icon="Refresh" :loading="loading" @click="load()">
          刷新
        </el-button>
        <el-button
          type="primary"
          :icon="Check"
          :disabled="notificationStore.unreadCount === 0"
          :loading="markingAll"
          @click="markAllRead"
        >
          全部标为已读
        </el-button>
      </div>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent>
        <el-form-item label="消息类型">
          <el-select
            v-model="filters.type"
            placeholder="全部类型"
            clearable
            style="width: 160px"
            @change="search"
          >
            <el-option
              v-for="item in typeOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="filters.unread_only" @change="search">
            只看未读
          </el-checkbox>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" @click="search">
            查询
          </el-button>
          <el-button :icon="Refresh" @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="table-card" shadow="never" v-loading="loading">
      <el-empty
        v-if="!loading && rows.length === 0"
        description="暂无消息"
      />
      <div v-else class="notice-list">
        <article
          v-for="row in rows"
          :key="row.id"
          class="notice-item"
          :class="{ unread: !row.read_at }"
          @click="markRead(row)"
        >
          <span class="notice-dot" :class="{ active: !row.read_at }"></span>
          <div class="notice-body">
            <div class="notice-head">
              <div class="notice-title-wrap">
                <el-tag
                  :type="typeTagTypes[row.type] || 'info'"
                  size="small"
                  effect="plain"
                >
                  {{ typeLabels[row.type] || row.type }}
                </el-tag>
                <h3>{{ row.title }}</h3>
                <span v-if="!row.read_at" class="unread-tag">未读</span>
              </div>
              <time>{{ formatTime(row.created_at) }}</time>
            </div>
            <p class="notice-content">{{ row.content }}</p>
            <div class="notice-foot">
              <span class="read-state">
                {{
                  row.read_at
                    ? `已读于 ${formatTime(row.read_at)}`
                    : '点击卡片可标为已读'
                }}
              </span>
              <div class="notice-actions">
                <el-button
                  v-if="!row.read_at"
                  size="small"
                  :icon="Check"
                  @click.stop="markRead(row)"
                >
                  标为已读
                </el-button>
                <el-button
                  v-if="relatedPath(row)"
                  size="small"
                  type="primary"
                  plain
                  @click.stop="openRelated(row)"
                >
                  {{ actionLabel(row) }}
                </el-button>
              </div>
            </div>
          </div>
        </article>
      </div>
      <div v-if="total > 0" class="pagination-wrap">
        <el-pagination
          v-model:current-page="filters.page"
          v-model:page-size="filters.page_size"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load()"
          @size-change="search"
        />
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

.unread-chip {
  display: inline-flex;
  align-items: center;
  height: 32px;
  padding: 0 12px;
  border: 1px solid rgba(245, 108, 108, 0.25);
  border-radius: 8px;
  color: #c45656;
  background: #fef0f0;
  font-size: 13px;
}

.notice-list {
  display: flex;
  flex-direction: column;
}

.notice-item {
  display: flex;
  gap: 12px;
  padding: 16px 8px;
  border-bottom: 1px solid rgba(15, 42, 74, 0.07);
  cursor: pointer;
  transition: background 0.15s;
}

.notice-item:last-child {
  border-bottom: none;
}

.notice-item:hover {
  background: #f7faff;
}

.notice-item.unread {
  background: #f5f9ff;
}

.notice-item.unread:hover {
  background: #eef6ff;
}

.notice-dot {
  flex: none;
  width: 8px;
  height: 8px;
  margin-top: 7px;
  border-radius: 50%;
  background: transparent;
}

.notice-dot.active {
  background: #f56c6c;
  box-shadow: 0 0 0 3px rgba(245, 108, 108, 0.15);
}

.notice-body {
  flex: 1;
  min-width: 0;
}

.notice-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.notice-title-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.notice-title-wrap h3 {
  margin: 0;
  color: #1f2d3d;
  font-size: 15px;
  font-weight: 600;
}

.notice-item:not(.unread) .notice-title-wrap h3 {
  color: #5d6e86;
  font-weight: 500;
}

.unread-tag {
  padding: 1px 6px;
  border-radius: 4px;
  color: #f56c6c;
  background: #fef0f0;
  font-size: 12px;
}

.notice-head time {
  flex: none;
  color: #8a98ad;
  font-size: 12px;
  line-height: 22px;
}

.notice-content {
  margin: 8px 0 0;
  color: #5d6e86;
  font-size: 13px;
  line-height: 1.7;
  word-break: break-word;
}

.notice-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 10px;
}

.read-state {
  color: #8a98ad;
  font-size: 12px;
}

.notice-actions {
  display: flex;
  gap: 8px;
}

@media (max-width: 768px) {
  .notice-head {
    flex-direction: column;
    gap: 4px;
  }
}
</style>
