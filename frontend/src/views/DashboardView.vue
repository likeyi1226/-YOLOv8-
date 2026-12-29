<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Bell,
  Calendar,
  Coin,
  DataAnalysis,
  Document,
  DocumentChecked,
  Download,
  OfficeBuilding,
  Setting,
  User,
  VideoCamera,
} from '@element-plus/icons-vue'
import http from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { roleLabels } from '@/utils/format'

const router = useRouter()
const auth = useAuthStore()
const health = ref(null)
const loadingHealth = ref(false)

const quickCards = computed(() => {
  if (!auth.canManageBaseConfig) {
    return [
      {
        title: '我的整改',
        desc: '查看并处理分配给我的整改单',
        path: '/rectifications',
        icon: DocumentChecked,
        color: '#2f9e44',
      },
      {
        title: '我的积分',
        desc: '查看安全积分、扣分明细与预警状态',
        path: '/points',
        icon: Coin,
        color: '#e6a23c',
      },
      {
        title: '准入登记',
        desc: '提交实验室预约申请，签到与签退',
        path: '/access',
        icon: Calendar,
        color: '#409eff',
      },
      {
        title: '消息中心',
        desc: '查看整改、积分预警等站内通知',
        path: '/notifications',
        icon: Bell,
        color: '#7c6ee6',
      },
    ]
  }
  return [
    {
      title: auth.isAdmin ? '用户管理' : '用户查看',
      desc: auth.isAdmin ? '维护系统账号、角色与启用状态' : '查看系统账号信息',
      path: '/users',
      icon: User,
      color: '#409eff',
    },
    {
      title: '实验室管理',
      desc: '维护实验室、开放时段与负责人',
      path: '/labs',
      icon: OfficeBuilding,
      color: '#36a37a',
    },
    {
      title: '摄像头管理',
      desc: '配置本地视频文件或 RTSP 视频源',
      path: '/cameras',
      icon: VideoCamera,
      color: '#e6a23c',
    },
    {
      title: '检测规则',
      desc: '配置必戴装备、阈值、连续帧与危险区域',
      path: '/rules',
      icon: Setting,
      color: '#7c6ee6',
    },
    {
      title: '违规记录',
      desc: '查看抓拍证据，人工确认并指派责任人',
      path: '/violations',
      icon: Document,
      color: '#f56c6c',
    },
    {
      title: '整改复查',
      desc: '指派责任人、跟踪整改进度并复核闭环',
      path: '/rectifications',
      icon: DocumentChecked,
      color: '#2f9e44',
    },
    {
      title: '安全积分',
      desc: '配置积分规则，查看学生积分与扣分台账',
      path: '/points',
      icon: Coin,
      color: '#e6a23c',
    },
    {
      title: '准入审批',
      desc: '审批学生实验室准入申请，查看进出记录',
      path: '/access',
      icon: Calendar,
      color: '#409eff',
    },
    {
      title: '消息中心',
      desc: '查看整改待复核、逾期提醒等站内通知',
      path: '/notifications',
      icon: Bell,
      color: '#7c6ee6',
    },
    {
      title: '统计分析',
      desc: '查看违规趋势、实验室分布与处置效率',
      path: '/analytics',
      icon: DataAnalysis,
      color: '#36a37a',
    },
    {
      title: '报表导出',
      desc: '导出违规、整改与积分台账 CSV/Excel',
      path: '/reports',
      icon: Download,
      color: '#409eff',
    },
  ]
})

async function loadHealth() {
  loadingHealth.value = true
  try {
    const { data } = await http.get('/health', { timeout: 5000 })
    health.value = data
  } catch {
    health.value = null
  } finally {
    loadingHealth.value = false
  }
}

onMounted(loadHealth)
</script>

<template>
  <div class="page dashboard">
    <section class="welcome-banner">
      <div>
        <p class="eyebrow">项目工作台</p>
        <h2>欢迎回来，{{ auth.user?.real_name || auth.user?.username }}</h2>
        <p class="welcome-desc">
          当前角色：{{ roleLabels[auth.role] || auth.role }}。系统全部功能模块已开放，当前处于系统测试、演示数据与交付阶段。
        </p>
      </div>
      <div class="health-pill" :class="{ danger: !health && !loadingHealth }">
        <span class="dot"></span>
        {{
          loadingHealth
            ? '服务检测中…'
            : health
              ? '服务运行正常'
              : '服务未连接'
        }}
      </div>
    </section>

    <el-row v-if="quickCards.length" :gutter="16" class="quick-row">
      <el-col
        v-for="card in quickCards"
        :key="card.path"
        :xs="24"
        :sm="12"
        :md="6"
      >
        <el-card class="quick-card" shadow="hover" @click="router.push(card.path)">
          <div class="quick-icon" :style="{ color: card.color }">
            <el-icon><component :is="card.icon" /></el-icon>
          </div>
          <h3>{{ card.title }}</h3>
          <p>{{ card.desc }}</p>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :xs="24" :md="12">
        <el-card class="info-card" shadow="never">
          <template #header>系统状态</template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="应用名称">
              {{ health?.app || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="后端版本">
              {{ health?.version || '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="数据库">
              {{ health?.database === 'ok' ? '连接正常' : '—' }}
            </el-descriptions-item>
            <el-descriptions-item label="服务器时间">
              {{ health?.server_time || '—' }}
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="12">
        <el-card class="info-card" shadow="never">
          <template #header>开发进度</template>
          <el-timeline>
            <el-timeline-item timestamp="M0" type="success">
              项目骨架、数据库与种子数据
            </el-timeline-item>
            <el-timeline-item timestamp="M1" type="primary">
              登录认证、角色权限与基础配置（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M2" type="info">
              模型训练与检测推理封装（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M3+" type="info">
              穿戴违规规则引擎（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M4" type="primary">
              危险区域入侵检测 + 实时监控（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M5" type="primary">
              抓拍取证 + 违规记录（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M6" type="primary">
              整改复查闭环（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M7" type="primary">
              人员安全积分（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M8" type="primary">
              实验室准入登记（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M9" type="primary">
              告警通知（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M10" type="primary">
              统计分析与报表（已完成）
            </el-timeline-item>
            <el-timeline-item timestamp="M11" type="primary">
              系统测试、演示数据与交付（当前）
            </el-timeline-item>
            <el-timeline-item timestamp="M12+" type="info">
              毕业论文与答辩
            </el-timeline-item>
          </el-timeline>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.dashboard {
  display: grid;
  gap: 18px;
}

.welcome-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 26px 28px;
  border-radius: 16px;
  background:
    radial-gradient(circle at 90% 15%, rgba(64, 158, 255, 0.22), transparent 38%),
    linear-gradient(135deg, #102f52, #16446f);
  color: #fff;
}

.eyebrow {
  margin: 0 0 8px;
  color: rgba(255, 255, 255, 0.6);
  font-size: 12px;
  letter-spacing: 0.08em;
}

.welcome-banner h2 {
  margin: 0 0 10px;
  font-size: 24px;
}

.welcome-desc {
  margin: 0;
  color: rgba(255, 255, 255, 0.68);
  font-size: 13px;
  line-height: 1.7;
}

.health-pill {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 999px;
  color: rgba(255, 255, 255, 0.85);
  background: rgba(255, 255, 255, 0.08);
  font-size: 12px;
}

.health-pill .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #67c23a;
  box-shadow: 0 0 0 4px rgba(103, 194, 58, 0.2);
}

.health-pill.danger .dot {
  background: #f56c6c;
  box-shadow: 0 0 0 4px rgba(245, 108, 108, 0.2);
}

.quick-row {
  margin-bottom: 0;
}

.quick-card {
  margin-bottom: 16px;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
  cursor: pointer;
}

.quick-icon {
  display: inline-flex;
  padding: 10px;
  border-radius: 12px;
  background: #f3f7fd;
  font-size: 22px;
}

.quick-card h3 {
  margin: 14px 0 6px;
  color: #1f2d3d;
  font-size: 15px;
}

.quick-card p {
  margin: 0;
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.6;
}

.info-card {
  height: 100%;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
}

.info-card :deep(.el-card__header) {
  padding: 14px 18px;
  color: #31445f;
  font-size: 14px;
  font-weight: 600;
}

.info-card :deep(.el-timeline) {
  padding-left: 4px;
}

@media (max-width: 768px) {
  .welcome-banner {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
