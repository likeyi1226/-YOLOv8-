import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'dashboard',
        component: () => import('@/views/DashboardView.vue'),
        meta: { title: '工作台' },
      },
      {
        path: 'users',
        name: 'users',
        component: () => import('@/views/UsersView.vue'),
        meta: { title: '用户管理', roles: ['admin', 'lab_admin'] },
      },
      {
        path: 'labs',
        name: 'labs',
        component: () => import('@/views/LabsView.vue'),
        meta: { title: '实验室管理', roles: ['admin', 'lab_admin'] },
      },
      {
        path: 'cameras',
        name: 'cameras',
        component: () => import('@/views/CamerasView.vue'),
        meta: { title: '摄像头管理', roles: ['admin', 'lab_admin'] },
      },
      {
        path: 'monitor',
        name: 'monitor',
        component: () => import('@/views/MonitorView.vue'),
        meta: { title: '实时监控', roles: ['admin', 'lab_admin'] },
      },
      {
        path: 'rules',
        name: 'rules',
        component: () => import('@/views/RulesView.vue'),
        meta: { title: '检测规则', roles: ['admin', 'lab_admin'] },
      },
      {
        path: 'violations',
        name: 'violations',
        component: () => import('@/views/ViolationsView.vue'),
        meta: { title: '违规记录', roles: ['admin', 'lab_admin'] },
      },
      {
        path: 'rectifications',
        name: 'rectifications',
        component: () => import('@/views/RectificationsView.vue'),
        meta: {
          title: '整改复查',
          roles: ['admin', 'lab_admin', 'student'],
        },
      },
      {
        path: 'points',
        name: 'points',
        component: () => import('@/views/PointsView.vue'),
        meta: {
          title: '安全积分',
          roles: ['admin', 'lab_admin', 'student'],
        },
      },
      {
        path: 'access',
        name: 'access',
        component: () => import('@/views/AccessView.vue'),
        meta: {
          title: '实验室准入',
          roles: ['admin', 'lab_admin', 'student'],
        },
      },
      {
        path: 'notifications',
        name: 'notifications',
        component: () => import('@/views/NotificationsView.vue'),
        meta: {
          title: '消息中心',
          roles: ['admin', 'lab_admin', 'student'],
        },
      },
      {
        path: 'analytics',
        name: 'analytics',
        component: () => import('@/views/AnalyticsView.vue'),
        meta: {
          title: '统计分析',
          roles: ['admin', 'lab_admin'],
        },
      },
      {
        path: 'reports',
        name: 'reports',
        component: () => import('@/views/ReportsView.vue'),
        meta: {
          title: '报表导出',
          roles: ['admin', 'lab_admin'],
        },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  document.title = to.meta.title
    ? `${to.meta.title} · 明安实验室安全行为智能监测系统`
    : '明安实验室安全行为智能监测系统'

  if (to.meta.public) {
    if (to.path === '/login' && auth.isAuthenticated) {
      return '/dashboard'
    }
    return true
  }
  if (!auth.isAuthenticated) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (!auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      auth.logout()
      return '/login'
    }
  }
  if (to.meta.roles && !to.meta.roles.includes(auth.role)) {
    return '/dashboard'
  }
  return true
})

export default router
