import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import http, { TOKEN_KEY, USER_KEY } from '@/api/http'

function readStoredUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref(readStoredUser())

  const isAuthenticated = computed(() => Boolean(token.value))
  const role = computed(() => user.value?.role || '')
  const isAdmin = computed(() => role.value === 'admin')
  const isLabAdmin = computed(() => role.value === 'lab_admin')
  const canManageBaseConfig = computed(() =>
    ['admin', 'lab_admin'].includes(role.value),
  )

  async function login(username, password) {
    const { data } = await http.post('/auth/login', { username, password })
    token.value = data.access_token
    user.value = data.user
    localStorage.setItem(TOKEN_KEY, data.access_token)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
    return data
  }

  async function fetchMe() {
    const { data } = await http.get('/auth/me')
    user.value = data
    localStorage.setItem(USER_KEY, JSON.stringify(data))
    return data
  }

  function setUser(nextUser) {
    user.value = nextUser
    localStorage.setItem(USER_KEY, JSON.stringify(nextUser))
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  return {
    token,
    user,
    isAuthenticated,
    role,
    isAdmin,
    isLabAdmin,
    canManageBaseConfig,
    login,
    fetchMe,
    setUser,
    logout,
  }
})
