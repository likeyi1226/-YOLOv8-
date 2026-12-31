<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  EditPen,
  Monitor as MonitorIcon,
  VideoPause,
  VideoPlay,
} from '@element-plus/icons-vue'
import { listCameras } from '@/api/cameras'
import { listRules, updateRule } from '@/api/rules'
import {
  getMonitorEvents,
  getMonitorStatus,
  monitorSnapshotUrl,
  monitorStreamUrl,
  startMonitor,
  stopMonitor,
} from '@/api/monitor'
import {
  formatTime,
  getErrorMessage,
  ppeLabelMap,
  violationLabels,
} from '@/utils/format'

const loading = ref(true)
const cameras = ref([])
const rules = ref([])
const selectedCameraId = ref(null)

const selectedCamera = computed(
  () => cameras.value.find((camera) => camera.id === selectedCameraId.value) || null,
)

function ruleForCamera(camera) {
  return (
    rules.value.find((rule) => rule.camera_id === camera.id) ||
    rules.value.find((rule) => !rule.camera_id && rule.lab_id === camera.lab_id) ||
    null
  )
}

const selectedRule = computed(() =>
  selectedCamera.value ? ruleForCamera(selectedCamera.value) : null,
)
const zonePointCount = computed(
  () => selectedRule.value?.danger_zone_json?.length || 0,
)

const status = ref({
  exists: false,
  running: false,
  frame_count: 0,
  fps: 0,
  event_count: 0,
  error: null,
})
const events = ref([])
const monitorRunning = ref(false)
const starting = ref(false)
const monitorError = ref('')
const streamUrl = ref('')
const streamLoaded = ref(false)
const currentSessionCameraId = ref(null)
let pollTimer = null
let pollBusy = false
let lastStatusError = ''

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function pollMonitor() {
  const camera = selectedCamera.value
  if (!camera || currentSessionCameraId.value === null || pollBusy) return
  pollBusy = true
  try {
    const [statusRes, eventsRes] = await Promise.all([
      getMonitorStatus(camera.id),
      getMonitorEvents(camera.id),
    ])
    status.value = statusRes.data
    events.value = eventsRes.data.events || []
    const statusError = statusRes.data.error || ''
    if (statusError) {
      monitorError.value = statusError
    } else if (lastStatusError && monitorError.value === lastStatusError) {
      // RTSP 重连成功、状态错误已清除时，同步清除之前的告警
      monitorError.value = ''
    }
    lastStatusError = statusError
    if (statusRes.data.exists && !statusRes.data.running) {
      monitorRunning.value = false
      stopPolling()
    }
  } catch (error) {
    monitorError.value = getErrorMessage(error, '监控服务暂不可用')
  } finally {
    pollBusy = false
  }
}

function startPolling() {
  stopPolling()
  pollMonitor()
  pollTimer = setInterval(pollMonitor, 1000)
}

function resetStatus() {
  status.value = {
    exists: false,
    running: false,
    frame_count: 0,
    fps: 0,
    event_count: 0,
    error: null,
  }
  events.value = []
}

async function stopCurrentMonitor() {
  stopPolling()
  const cameraId = currentSessionCameraId.value
  currentSessionCameraId.value = null
  streamUrl.value = ''
  streamLoaded.value = false
  monitorRunning.value = false
  monitorError.value = ''
  lastStatusError = ''
  resetStatus()
  if (cameraId !== null) {
    try {
      await stopMonitor(cameraId)
    } catch {
      // 监控服务不可达时也清理本地状态
    }
  }
}

function resetMonitorState() {
  streamUrl.value = ''
  streamLoaded.value = false
  monitorRunning.value = false
  monitorError.value = ''
  lastStatusError = ''
  resetStatus()
}

async function startSelectedMonitor() {
  const camera = selectedCamera.value
  if (!camera) return
  if (camera.status !== 'active') {
    monitorError.value = '该摄像头已停用，不能启动监控'
    return
  }
  const rule = selectedRule.value
  if (!rule) {
    monitorError.value = '该摄像头还没有检测规则，请先到“检测规则”页面配置并保存。'
    return
  }
  await stopCurrentMonitor()
  starting.value = true
  monitorError.value = ''
  try {
    await startMonitor({
      camera_id: camera.id,
      lab_id: camera.lab_id,
      stream_url: camera.stream_url,
      source_type: camera.source_type,
      loop: true,
      rule,
      check_access: true,
    })
    currentSessionCameraId.value = camera.id
    monitorRunning.value = true
    streamLoaded.value = false
    streamUrl.value = monitorStreamUrl(camera.id, Date.now())
    startPolling()
  } catch (error) {
    monitorError.value = getErrorMessage(
      error,
      '启动监控失败，请确认 AI 服务已启动',
    )
    monitorRunning.value = false
    streamUrl.value = ''
  } finally {
    starting.value = false
  }
}

async function handleCameraChange() {
  await stopCurrentMonitor()
  resetMonitorState()
  await startSelectedMonitor()
}

async function stopMonitoring() {
  await stopCurrentMonitor()
  ElMessage.success('已停止监控')
}

async function restartMonitoring() {
  await stopCurrentMonitor()
  resetMonitorState()
  await startSelectedMonitor()
}

function onStreamLoad() {
  streamLoaded.value = true
}

function onStreamError() {
  streamLoaded.value = false
  if (monitorRunning.value) {
    monitorError.value = '视频流连接失败或已中断，可尝试重新开始监控'
  }
}

async function loadData() {
  loading.value = true
  try {
    const [cameraRes, ruleRes] = await Promise.all([
      listCameras({ page: 1, page_size: 200 }),
      listRules({ page: 1, page_size: 200 }),
    ])
    cameras.value = cameraRes.data.items.filter(
      (camera) => camera.status === 'active',
    )
    rules.value = ruleRes.data.items
    if (!cameras.value.some((camera) => camera.id === selectedCameraId.value)) {
      const preferred =
        cameras.value.find((camera) => ruleForCamera(camera)) || cameras.value[0]
      selectedCameraId.value = preferred?.id ?? null
    }
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载摄像头/规则失败'))
  } finally {
    loading.value = false
  }
  await startSelectedMonitor()
}

// ===== 危险区域编辑 =====
const zoneDialog = ref(false)
const snapshotUrl = ref('')
const snapshotLoading = ref(false)
const snapshotError = ref('')
const editorPoints = ref([])
const editorCanvasRef = ref(null)
const editorImageReady = ref(false)
const savingZone = ref(false)

function openZoneEditor() {
  if (!selectedRule.value || !selectedCamera.value) return
  if (!status.value.frame_count) {
    ElMessage.warning('请等待监控画面出现后再编辑危险区域')
    return
  }
  editorPoints.value = (selectedRule.value.danger_zone_json || []).map(
    (point) => [Number(point[0]), Number(point[1])],
  )
  snapshotError.value = ''
  snapshotLoading.value = true
  editorImageReady.value = false
  snapshotUrl.value = monitorSnapshotUrl(selectedCamera.value.id)
  zoneDialog.value = true
}

function onSnapshotLoad(event) {
  const image = event.target
  const canvas = editorCanvasRef.value
  if (canvas && image.naturalWidth && image.naturalHeight) {
    canvas.width = image.naturalWidth
    canvas.height = image.naturalHeight
    editorImageReady.value = true
    nextTick(drawZoneEditor)
  }
  snapshotLoading.value = false
}

function onSnapshotError() {
  snapshotLoading.value = false
  editorImageReady.value = false
  snapshotError.value = '无法获取监控快照，请等待画面出现后重试'
}

function drawZoneEditor() {
  const canvas = editorCanvasRef.value
  if (!canvas) return
  const context = canvas.getContext('2d')
  const width = canvas.width
  const height = canvas.height
  context.clearRect(0, 0, width, height)
  const points = editorPoints.value
  if (!points.length) return
  const lineWidth = Math.max(2, width / 360)
  if (points.length >= 2) {
    context.beginPath()
    points.forEach((point, index) => {
      const x = point[0] * width
      const y = point[1] * height
      if (index === 0) context.moveTo(x, y)
      else context.lineTo(x, y)
    })
    if (points.length >= 3) {
      context.closePath()
      context.fillStyle = 'rgba(255, 190, 0, 0.2)'
      context.fill()
    }
    context.strokeStyle = '#ffb020'
    context.lineWidth = lineWidth
    context.stroke()
  }
  points.forEach((point, index) => {
    const x = point[0] * width
    const y = point[1] * height
    context.beginPath()
    context.arc(x, y, Math.max(4, width / 180), 0, Math.PI * 2)
    context.fillStyle = '#ff4d4f'
    context.fill()
    context.strokeStyle = '#ffffff'
    context.lineWidth = 2
    context.stroke()
    context.fillStyle = '#ffffff'
    context.font = `bold ${Math.max(12, Math.round(width / 48))}px sans-serif`
    context.fillText(String(index + 1), x + 8, y - 8)
  })
}

function addPoint(event) {
  if (!editorImageReady.value) return
  const canvas = editorCanvasRef.value
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
  const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height))
  if (editorPoints.value.length >= 30) {
    ElMessage.warning('顶点数量过多，请控制在 30 个以内')
    return
  }
  editorPoints.value.push([Number(x.toFixed(4)), Number(y.toFixed(4))])
  drawZoneEditor()
}

function undoPoint() {
  editorPoints.value.pop()
  drawZoneEditor()
}

function clearPoints() {
  editorPoints.value = []
  drawZoneEditor()
}

function resetZoneEditor() {
  snapshotUrl.value = ''
  snapshotError.value = ''
  editorPoints.value = []
  editorImageReady.value = false
}

async function saveZone() {
  const rule = selectedRule.value
  if (!rule) return
  if (editorPoints.value.length > 0 && editorPoints.value.length < 3) {
    ElMessage.warning('危险区域至少需要 3 个顶点；若不需要区域请先“清空”再保存')
    return
  }
  const zone =
    editorPoints.value.length >= 3
      ? editorPoints.value.map((point) => [...point])
      : null
  savingZone.value = true
  try {
    const { data } = await updateRule(rule.id, { danger_zone_json: zone })
    rules.value = rules.value.map((item) => (item.id === rule.id ? data : item))
    zoneDialog.value = false
    ElMessage.success('危险区域已保存，正在重启监控使配置生效')
    await restartMonitoring()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存危险区域失败'))
  } finally {
    savingZone.value = false
  }
}

function eventTagType(type) {
  return type === 'intrusion' ? 'danger' : 'warning'
}

onMounted(loadData)
onBeforeUnmount(() => {
  stopPolling()
  const cameraId = currentSessionCameraId.value
  currentSessionCameraId.value = null
  if (cameraId !== null) stopMonitor(cameraId).catch(() => {})
})
</script>

<template>
  <div class="page monitor-page">
    <div class="page-header">
      <div>
        <h2>实时监控</h2>
        <p>选择摄像头查看检测画面、危险区域围栏与实时违规告警</p>
      </div>
    </div>

    <el-card class="toolbar-card" shadow="never">
      <div class="toolbar">
        <div class="toolbar-left">
          <span class="toolbar-label">摄像头</span>
          <el-select
            v-model="selectedCameraId"
            placeholder="请选择摄像头"
            style="width: 320px"
            :loading="loading"
            :disabled="loading"
            @change="handleCameraChange"
          >
            <el-option
              v-for="camera in cameras"
              :key="camera.id"
              :label="`${camera.name}（${camera.lab_name || '未关联实验室'}）`"
              :value="camera.id"
            />
          </el-select>
          <el-tag v-if="selectedCamera" effect="plain" round>
            {{ selectedCamera.source_type === 'rtsp' ? 'RTSP' : '本地视频' }}
          </el-tag>
          <el-tag v-if="selectedRule" effect="plain" type="success" round>
            规则：{{ selectedRule.name }}
          </el-tag>
          <el-tag v-else-if="selectedCamera" effect="plain" type="warning" round>
            未配置规则
          </el-tag>
        </div>
        <div class="toolbar-right">
          <el-button
            v-if="!monitorRunning"
            type="primary"
            :icon="VideoPlay"
            :loading="starting"
            :disabled="!selectedCamera || !selectedRule"
            @click="startSelectedMonitor"
          >
            开始监控
          </el-button>
          <el-button
            v-else
            type="danger"
            :icon="VideoPause"
            @click="stopMonitoring"
          >
            停止监控
          </el-button>
          <el-button
            :icon="EditPen"
            :disabled="!selectedRule || !status.frame_count"
            @click="openZoneEditor"
          >
            编辑危险区域
          </el-button>
        </div>
      </div>
    </el-card>

    <el-alert
      v-if="monitorError"
      :title="monitorError"
      type="error"
      :closable="false"
      show-icon
      class="monitor-alert"
    />

    <el-empty
      v-if="!loading && !cameras.length"
      description="还没有摄像头，请先到“摄像头管理”中添加"
    />

    <el-row v-else :gutter="16" class="monitor-row">
      <el-col :xs="24" :lg="16">
        <el-card class="video-card" shadow="never">
          <template #header>
            <div class="card-header">
              <span>{{ selectedCamera?.name || '未选择摄像头' }} · 实时画面</span>
              <span class="live-badge" :class="{ active: monitorRunning }">
                <i></i>{{ monitorRunning ? 'LIVE' : 'OFFLINE' }}
              </span>
            </div>
          </template>
          <div class="video-shell">
            <img
              v-if="streamUrl"
              :src="streamUrl"
              alt="实时监控画面"
              @load="onStreamLoad"
              @error="onStreamError"
            />
            <div v-if="!streamLoaded" class="video-placeholder">
              <el-icon><MonitorIcon /></el-icon>
              <p>
                {{
                  monitorRunning
                    ? status.frame_count
                      ? '正在连接视频流…'
                      : '正在启动监控，首次使用需要加载模型，请稍候…'
                    : '点击“开始监控”查看实时画面'
                }}
              </p>
            </div>
          </div>
          <div class="stats-row">
            <div>
              <span>运行状态</span>
              <strong :class="{ ok: status.running }">
                {{ status.running ? '运行中' : '已停止' }}
              </strong>
            </div>
            <div>
              <span>已处理帧</span>
              <strong>{{ status.frame_count ?? 0 }}</strong>
            </div>
            <div>
              <span>视频帧率</span>
              <strong>{{ status.fps ? `${status.fps.toFixed(0)} fps` : '—' }}</strong>
            </div>
            <div>
              <span>已确认事件</span>
              <strong>{{ status.event_count ?? 0 }}</strong>
            </div>
          </div>
          <p class="video-hint">
            画面中的检测框和橙色多边形由 AI 服务实时绘制；编辑围栏后可立即生效。
          </p>
          <el-alert
            v-if="monitorRunning && status.access_allowed === false"
            type="warning"
            :closable="false"
            show-icon
            class="access-alert"
            :title="`未登记进入预警：${status.access_reason || '当前没有有效的准入预约'}`"
          />
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="8">
        <el-card class="side-card" shadow="never">
          <template #header>当前规则</template>
          <template v-if="selectedRule">
            <div class="rule-line">
              <span>必戴装备</span>
              <div class="tag-list">
                <el-tag
                  v-for="code in selectedRule.required_ppe"
                  :key="code"
                  size="small"
                  effect="plain"
                >
                  {{ ppeLabelMap[code] || code }}
                </el-tag>
                <span v-if="!selectedRule.required_ppe?.length" class="muted">
                  未配置
                </span>
              </div>
            </div>
            <div class="rule-line">
              <span>置信度阈值</span>
              <strong>{{ selectedRule.conf_threshold }}</strong>
            </div>
            <div class="rule-line">
              <span>连续确认帧</span>
              <strong>{{ selectedRule.confirm_frames }}</strong>
            </div>
            <div class="rule-line">
              <span>冷却时间</span>
              <strong>{{ selectedRule.cooldown_sec }} 秒</strong>
            </div>
            <div class="rule-line">
              <span>危险区域</span>
              <el-tag
                :type="selectedRule.intrusion_enabled ? 'success' : 'info'"
                effect="light"
                round
              >
                {{ selectedRule.intrusion_enabled ? '入侵检测开启' : '入侵检测关闭' }}
              </el-tag>
            </div>
            <div class="rule-line">
              <span>围栏顶点</span>
              <strong>{{ zonePointCount ? `${zonePointCount} 个` : '未设置' }}</strong>
            </div>
            <el-button
              class="zone-button"
              :icon="EditPen"
              :disabled="!status.frame_count"
              @click="openZoneEditor"
            >
              编辑危险区域
            </el-button>
          </template>
          <el-empty v-else description="该摄像头还没有规则" :image-size="60" />
        </el-card>

        <el-card class="side-card events-card" shadow="never">
          <template #header>
            <div class="card-header">
              <span>实时告警</span>
              <span class="event-total">{{ events.length }} 条</span>
            </div>
          </template>
          <div v-if="events.length" class="event-list">
            <div
              v-for="(event, index) in events"
              :key="`${event.occurred_at}-${index}`"
              class="event-item"
              :class="{ danger: event.violation_type === 'intrusion' }"
            >
              <div class="event-head">
                <el-tag
                  :type="eventTagType(event.violation_type)"
                  effect="light"
                  round
                >
                  {{ violationLabels[event.violation_type] || event.violation_type }}
                </el-tag>
                <span class="event-time">{{ formatTime(event.occurred_at) }}</span>
              </div>
              <div class="event-meta">
                置信度 {{ Math.round(event.confidence * 100) }}% · 轨迹
                {{ event.track_id ?? '—' }} · 帧 {{ event.frame_index ?? '—' }}
              </div>
            </div>
          </div>
          <div v-else class="empty-events">暂无确认告警</div>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog
      v-model="zoneDialog"
      title="编辑危险区域"
      width="820px"
      @closed="resetZoneEditor"
    >
      <div class="zone-toolbar">
        <span class="zone-tip">
          在画面上依次点击添加多边形顶点（至少 3 个点），保存后重启监控生效。
        </span>
        <div>
          <el-button size="small" :disabled="!editorPoints.length" @click="undoPoint">
            撤销上一点
          </el-button>
          <el-button size="small" :disabled="!editorPoints.length" @click="clearPoints">
            清空
          </el-button>
        </div>
      </div>
      <div class="zone-canvas-wrap">
        <img
          v-if="snapshotUrl"
          :src="snapshotUrl"
          alt="监控快照"
          class="zone-image"
          @load="onSnapshotLoad"
          @error="onSnapshotError"
        />
        <canvas ref="editorCanvasRef" class="zone-canvas" @click="addPoint"></canvas>
        <div v-if="snapshotLoading" class="zone-loading">正在获取监控快照…</div>
        <div v-if="snapshotError" class="zone-loading error">
          {{ snapshotError }}
        </div>
      </div>
      <div class="zone-points">
        当前顶点：{{ editorPoints.length }} 个
        <span v-if="editorPoints.length && editorPoints.length < 3">
          （至少 3 个）
        </span>
      </div>
      <template #footer>
        <el-button @click="zoneDialog = false">取消</el-button>
        <el-button type="primary" :loading="savingZone" @click="saveZone">
          保存区域
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.toolbar-card,
.video-card,
.side-card {
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
  background: #fff;
}

.toolbar-card {
  margin-bottom: 16px;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.toolbar-left,
.toolbar-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.toolbar-label {
  color: #4b5c74;
  font-size: 13px;
}

.monitor-alert {
  margin-bottom: 16px;
}

.monitor-row .el-col {
  margin-bottom: 16px;
}

.video-card :deep(.el-card__body) {
  padding: 16px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  color: #1f2d3d;
  font-size: 14px;
  font-weight: 600;
}

.live-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #8a98ad;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0.04em;
}

.live-badge i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #b3bfd0;
}

.live-badge.active {
  color: #2f9e44;
}

.live-badge.active i {
  background: #67c23a;
  box-shadow: 0 0 0 4px rgba(103, 194, 58, 0.18);
}

.video-shell {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 360px;
  overflow: hidden;
  border-radius: 10px;
  background: #0b1b2b;
}

.video-shell img {
  display: block;
  width: 100%;
  height: auto;
}

.video-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 24px;
  color: rgba(255, 255, 255, 0.72);
  text-align: center;
  background: #0b1b2b;
}

.video-placeholder .el-icon {
  color: rgba(255, 255, 255, 0.45);
  font-size: 42px;
}

.video-placeholder p {
  max-width: 460px;
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-top: 16px;
}

.stats-row > div {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border-radius: 10px;
  background: #f6f9fd;
}

.stats-row span {
  color: #8a98ad;
  font-size: 12px;
}

.stats-row strong {
  color: #1f2d3d;
  font-size: 18px;
}

.stats-row strong.ok {
  color: #2f9e44;
}

.video-hint {
  margin: 14px 0 0;
  color: #8a98ad;
  font-size: 12px;
}

.access-alert {
  margin-top: 12px;
}

.side-card {
  margin-bottom: 16px;
}

.side-card :deep(.el-card__header) {
  padding: 14px 18px;
  color: #31445f;
  font-size: 14px;
  font-weight: 600;
}

.rule-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 0;
  border-bottom: 1px dashed rgba(15, 42, 74, 0.08);
  color: #5d6e86;
  font-size: 13px;
}

.rule-line:last-of-type {
  border-bottom: none;
}

.rule-line strong {
  color: #1f2d3d;
}

.rule-line .tag-list {
  justify-content: flex-end;
}

.muted {
  color: #b3bfd0;
}

.zone-button {
  width: 100%;
  margin-top: 10px;
}

.events-card :deep(.el-card__body) {
  padding-top: 8px;
}

.event-total {
  color: #8a98ad;
  font-size: 12px;
  font-weight: 400;
}

.event-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 420px;
  overflow-y: auto;
}

.event-item {
  padding: 12px;
  border: 1px solid rgba(230, 162, 60, 0.22);
  border-radius: 10px;
  background: #fff8e8;
}

.event-item.danger {
  border-color: rgba(245, 108, 108, 0.25);
  background: #fff1f0;
}

.event-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.event-time {
  color: #8a98ad;
  font-size: 11px;
}

.event-meta {
  color: #7b8aa0;
  font-size: 12px;
}

.empty-events {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 160px;
  color: #b3bfd0;
  font-size: 13px;
}

.zone-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.zone-tip {
  color: #7b8aa0;
  font-size: 12px;
  line-height: 1.6;
}

.zone-canvas-wrap {
  position: relative;
  display: block;
  width: 100%;
  min-height: 220px;
  overflow: hidden;
  border-radius: 10px;
  background: #0b1b2b;
}

.zone-image {
  display: block;
  width: 100%;
  height: auto;
  user-select: none;
  -webkit-user-drag: none;
}

.zone-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: crosshair;
}

.zone-loading {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  color: #fff;
  font-size: 13px;
  text-align: center;
  background: rgba(11, 27, 43, 0.72);
}

.zone-loading.error {
  color: #ffb3b3;
}

.zone-points {
  margin-top: 10px;
  color: #7b8aa0;
  font-size: 12px;
}

@media (max-width: 768px) {
  .stats-row {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
