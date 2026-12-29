import { ref } from 'vue'
import { defineStore } from 'pinia'
import { getUnreadCount } from '@/api/notifications'

export const useNotificationStore = defineStore('notifications', () => {
  const unreadCount = ref(0)
  let timer = null

  async function refreshUnread() {
    try {
      const { data } = await getUnreadCount()
      unreadCount.value = data.unread_count ?? 0
    } catch {
      // 轮询失败静默处理，避免打断当前页面操作
    }
  }

  function startPolling(intervalMs = 8000) {
    stopPolling()
    refreshUnread()
    timer = window.setInterval(refreshUnread, intervalMs)
  }

  function stopPolling() {
    if (timer) {
      window.clearInterval(timer)
      timer = null
    }
  }

  function reset() {
    stopPolling()
    unreadCount.value = 0
  }

  return { unreadCount, refreshUnread, startPolling, stopPolling, reset }
})
