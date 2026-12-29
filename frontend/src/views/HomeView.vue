<script setup>
import { onMounted, ref } from 'vue'
import axios from 'axios'

const health = ref(null)
const loading = ref(true)
const errorMessage = ref('')

const modules = [
  '实验室准入登记',
  '防护装备穿戴检测',
  '危险区域入侵检测',
  '违规抓拍取证',
  '违规整改与复查',
  '人员安全积分',
  '告警通知',
  '统计分析报表',
]

async function loadHealth() {
  loading.value = true
  errorMessage.value = ''
  try {
    const { data } = await axios.get('/api/v1/health', { timeout: 5000 })
    health.value = data
  } catch (error) {
    health.value = null
    errorMessage.value = error?.message || '请求失败'
  } finally {
    loading.value = false
  }
}

onMounted(loadHealth)
</script>

<template>
  <div class="home">
    <header class="hero">
      <div class="eyebrow">本科毕业设计 · M0 项目骨架</div>
      <h1>基于YOLOv8的明安实验室<br />安全行为智能监测系统</h1>
      <p class="subtitle">
        Python · YOLOv8 · OpenCV · FastAPI · MySQL · Vue 3
      </p>
    </header>

    <main class="content">
      <el-card class="status-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>系统状态</span>
            <el-button size="small" :loading="loading" @click="loadHealth">
              重新检测
            </el-button>
          </div>
        </template>

        <div class="status-line">
          <span class="label">后端接口</span>
          <el-tag
            :type="health ? 'success' : loading ? 'info' : 'danger'"
            effect="light"
            round
          >
            {{ loading ? '检测中…' : health ? '连接正常' : '未连接' }}
          </el-tag>
        </div>

        <el-descriptions v-if="health" :column="1" border class="health-info">
          <el-descriptions-item label="应用名称">
            {{ health.app }}
          </el-descriptions-item>
          <el-descriptions-item label="后端版本">
            {{ health.version }}
          </el-descriptions-item>
          <el-descriptions-item label="数据库">
            {{ health.database === 'ok' ? '连接正常' : health.database }}
          </el-descriptions-item>
          <el-descriptions-item label="服务器时间">
            {{ health.server_time }}
          </el-descriptions-item>
        </el-descriptions>

        <el-alert
          v-if="!health && !loading"
          type="error"
          :closable="false"
          title="后端暂未连接"
          :description="`请确认后端已在 127.0.0.1:8000 启动（${errorMessage}）`"
        />
      </el-card>

      <section class="modules">
        <h2>申报的 8 个功能模块</h2>
        <div class="module-list">
          <span v-for="(name, index) in modules" :key="name" class="module-chip">
            <em>{{ index + 1 }}</em>{{ name }}
          </span>
        </div>
        <p class="hint">
          M1 开始会在这里接入登录、权限与基础配置页面。
        </p>
      </section>
    </main>
  </div>
</template>
