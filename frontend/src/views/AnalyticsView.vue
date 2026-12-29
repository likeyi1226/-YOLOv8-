<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Calendar,
  Coin,
  DocumentChecked,
  Finished,
  Refresh,
  Search,
  Timer,
  WarningFilled,
} from '@element-plus/icons-vue'
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { listLabs } from '@/api/labs'
import { getReportDashboard } from '@/api/reports'
import { useAuthStore } from '@/stores/auth'
import { getErrorMessage } from '@/utils/format'

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
  CanvasRenderer,
])

const auth = useAuthStore()
const loading = ref(false)
const labs = ref([])
const visibleLabs = computed(() =>
  labs.value.filter(
    (lab) => auth.isAdmin || lab.manager_id === auth.user?.id,
  ),
)
const filters = reactive({ lab_id: '' })
const dateRange = ref(defaultDateRange())
const dashboard = ref(null)

const trendRef = ref(null)
const labRef = ref(null)
const typeRef = ref(null)
const statusRef = ref(null)
const efficiencyRef = ref(null)
const charts = new Map()

const piePalette = [
  '#409eff',
  '#f56c6c',
  '#e6a23c',
  '#36a37a',
  '#7c6ee6',
  '#f78989',
  '#67c23a',
  '#909399',
]
const statusColors = {
  pending: '#e6a23c',
  processing: '#409eff',
  rectified: '#36a37a',
  reviewed: '#7c6ee6',
}

const overviewCards = computed(() => {
  const overview = dashboard.value?.overview
  if (!overview) return []
  return [
    {
      label: '今日违规',
      value: overview.today_violations,
      unit: '条',
      hint: '今日 00:00 至今',
      icon: WarningFilled,
      color: '#f56c6c',
    },
    {
      label: '本周违规',
      value: overview.week_violations,
      unit: '条',
      hint: '本周一至今',
      icon: Calendar,
      color: '#e6a23c',
    },
    {
      label: '待处理整改单',
      value: overview.pending_rectifications,
      unit: '张',
      hint: `累计 ${overview.total_rectifications} 张整改单`,
      icon: DocumentChecked,
      color: '#409eff',
    },
    {
      label: '整改完成率',
      value: overview.rectification_completion_rate,
      unit: '%',
      hint: `已复核 ${overview.reviewed_rectifications} / ${overview.total_rectifications}`,
      icon: Finished,
      color: '#36a37a',
    },
    {
      label: '平均处理时长',
      value:
        overview.avg_handling_hours === null
          ? '—'
          : overview.avg_handling_hours,
      unit: overview.avg_handling_hours === null ? '' : '小时',
      hint: '已复核整改单创建至复核',
      icon: Timer,
      color: '#7c6ee6',
    },
    {
      label: '低分预警人数',
      value: overview.low_score_count,
      unit: '人',
      hint: `预警线 ${overview.threshold} 分 · 学生 ${overview.student_count} 人`,
      icon: Coin,
      color: '#c45656',
    },
  ]
})

function formatDate(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function defaultDateRange() {
  const end = new Date()
  const start = new Date()
  start.setDate(end.getDate() - 13)
  return [formatDate(start), formatDate(end)]
}

function buildParams() {
  const params = {}
  if (filters.lab_id) params.lab_id = filters.lab_id
  if (dateRange.value?.length === 2) {
    params.start_time = `${dateRange.value[0]}T00:00:00`
    params.end_time = `${dateRange.value[1]}T23:59:59`
  }
  return params
}

async function loadLabs() {
  try {
    const { data } = await listLabs({ page: 1, page_size: 200 })
    labs.value = data.items
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载实验室列表失败'))
  }
}

async function loadDashboard() {
  loading.value = true
  try {
    const { data } = await getReportDashboard(buildParams())
    dashboard.value = data
    await nextTick()
    renderCharts()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载统计数据失败'))
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.lab_id = ''
  dateRange.value = defaultDateRange()
  loadDashboard()
}

function emptyTitle(text) {
  return {
    text,
    left: 'center',
    top: 'middle',
    textStyle: { color: '#a8b3c4', fontSize: 13, fontWeight: 'normal' },
  }
}

function ensureChart(key, element) {
  if (!element) return null
  if (!charts.has(key)) charts.set(key, echarts.init(element))
  return charts.get(key)
}

function renderCharts() {
  const data = dashboard.value
  if (!data) return

  // ===== 趋势折线图 =====
  const trendChart = ensureChart('trend', trendRef.value)
  if (trendChart) {
    trendChart.setOption(
      {
        tooltip: { trigger: 'axis' },
        legend: {
          top: 0,
          right: 0,
          itemWidth: 14,
          itemHeight: 8,
          textStyle: { color: '#5d6e86', fontSize: 12 },
          data: ['违规', '整改单'],
        },
        grid: { left: 8, right: 18, top: 36, bottom: 8, containLabel: true },
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: data.trend.map((item) => item.date.slice(5)),
          axisLine: { lineStyle: { color: '#dfe6f0' } },
          axisTick: { show: false },
          axisLabel: { color: '#8a98ad', fontSize: 11 },
        },
        yAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: '#eef2f7' } },
          axisLabel: { color: '#8a98ad', fontSize: 11 },
        },
        series: [
          {
            name: '违规',
            type: 'line',
            smooth: true,
            symbolSize: 6,
            data: data.trend.map((item) => item.violations),
            itemStyle: { color: '#f56c6c' },
            lineStyle: { width: 2 },
            areaStyle: { color: 'rgba(245, 108, 108, 0.08)' },
          },
          {
            name: '整改单',
            type: 'line',
            smooth: true,
            symbolSize: 6,
            data: data.trend.map((item) => item.rectifications),
            itemStyle: { color: '#409eff' },
            lineStyle: { width: 2 },
          },
        ],
      },
      true,
    )
  }

  // ===== 实验室分布柱状图 =====
  const labChart = ensureChart('lab', labRef.value)
  if (labChart) {
    if (data.by_lab.length === 0) {
      labChart.setOption(
        { title: emptyTitle('所选范围内暂无实验室数据') },
        true,
      )
    } else {
      labChart.setOption(
        {
          tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
          legend: {
            top: 0,
            right: 0,
            itemWidth: 14,
            itemHeight: 8,
            textStyle: { color: '#5d6e86', fontSize: 12 },
            data: ['违规', '整改单'],
          },
          grid: {
            left: 8,
            right: 24,
            top: 36,
            bottom: 8,
            containLabel: true,
          },
          xAxis: {
            type: 'value',
            minInterval: 1,
            splitLine: { lineStyle: { color: '#eef2f7' } },
            axisLabel: { color: '#8a98ad', fontSize: 11 },
          },
          yAxis: {
            type: 'category',
            inverse: true,
            data: data.by_lab.map((item) => item.lab_name),
            axisLine: { show: false },
            axisTick: { show: false },
            axisLabel: { color: '#5d6e86', fontSize: 12 },
          },
          series: [
            {
              name: '违规',
              type: 'bar',
              barMaxWidth: 16,
              itemStyle: { color: '#f56c6c', borderRadius: [0, 4, 4, 0] },
              data: data.by_lab.map((item) => item.violations),
            },
            {
              name: '整改单',
              type: 'bar',
              barMaxWidth: 16,
              itemStyle: { color: '#409eff', borderRadius: [0, 4, 4, 0] },
              data: data.by_lab.map((item) => item.rectifications),
            },
          ],
        },
        true,
      )
    }
  }

  // ===== 违规类型环形图 =====
  const typeChart = ensureChart('type', typeRef.value)
  if (typeChart) {
    const total = data.by_type.reduce((sum, item) => sum + item.count, 0)
    if (total === 0) {
      typeChart.setOption(
        { title: emptyTitle('所选范围内暂无违规记录') },
        true,
      )
    } else {
      typeChart.setOption(
        {
          tooltip: { trigger: 'item', formatter: '{b}：{c} 条（{d}%）' },
          legend: {
            type: 'scroll',
            orient: 'vertical',
            right: 0,
            top: 'middle',
            itemWidth: 10,
            itemHeight: 10,
            textStyle: { color: '#5d6e86', fontSize: 12 },
          },
          series: [
            {
              name: '违规类型',
              type: 'pie',
              radius: ['48%', '72%'],
              center: ['34%', '54%'],
              avoidLabelOverlap: true,
              itemStyle: {
                borderRadius: 4,
                borderColor: '#fff',
                borderWidth: 2,
              },
              label: { show: false },
              emphasis: {
                label: { show: true, formatter: '{b}\n{c} 条' },
              },
              data: data.by_type.map((item, index) => ({
                name: item.label,
                value: item.count,
                itemStyle: { color: piePalette[index % piePalette.length] },
              })),
            },
          ],
        },
        true,
      )
    }
  }

  // ===== 整改状态环形图 =====
  const statusChart = ensureChart('status', statusRef.value)
  if (statusChart) {
    const total = data.rectification_status.reduce(
      (sum, item) => sum + item.count,
      0,
    )
    if (total === 0) {
      statusChart.setOption(
        { title: emptyTitle('所选范围内暂无整改单') },
        true,
      )
    } else {
      const statusItems = data.rectification_status
      statusChart.setOption(
        {
          tooltip: { trigger: 'item', formatter: '{b}：{c} 张（{d}%）' },
          legend: {
            orient: 'vertical',
            right: 0,
            top: 'middle',
            itemWidth: 10,
            itemHeight: 10,
            textStyle: { color: '#5d6e86', fontSize: 12 },
            formatter: (name) => {
              const item = statusItems.find((entry) => entry.label === name)
              return item ? `${name}  ${item.count}` : name
            },
          },
          series: [
            {
              name: '整改状态',
              type: 'pie',
              radius: ['48%', '72%'],
              center: ['34%', '54%'],
              avoidLabelOverlap: true,
              itemStyle: {
                borderRadius: 4,
                borderColor: '#fff',
                borderWidth: 2,
              },
              label: { show: false },
              emphasis: {
                label: { show: true, formatter: '{b}\n{c} 张' },
              },
              data: data.rectification_status.map((item) => ({
                name: item.label,
                value: item.count,
                itemStyle: {
                  color: statusColors[item.status] || '#909399',
                },
              })),
            },
          ],
        },
        true,
      )
    }
  }

  // ===== 处置效率条形图 =====
  const efficiencyChart = ensureChart('efficiency', efficiencyRef.value)
  if (efficiencyChart) {
    if (data.efficiency_by_lab.length === 0) {
      efficiencyChart.setOption(
        { title: emptyTitle('所选范围内暂无已复核整改单') },
        true,
      )
    } else {
      efficiencyChart.setOption(
        {
          tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            formatter: (params) => {
              const item = params[0]
              const row = data.efficiency_by_lab[item.dataIndex]
              return `${row.lab_name}<br/>平均处理时长：${row.avg_hours} 小时<br/>已复核：${row.reviewed_count} 张`
            },
          },
          grid: {
            left: 8,
            right: 48,
            top: 16,
            bottom: 8,
            containLabel: true,
          },
          xAxis: {
            type: 'value',
            splitLine: { lineStyle: { color: '#eef2f7' } },
            axisLabel: { color: '#8a98ad', fontSize: 11, formatter: '{value}h' },
          },
          yAxis: {
            type: 'category',
            inverse: true,
            data: data.efficiency_by_lab.map((item) => item.lab_name),
            axisLine: { show: false },
            axisTick: { show: false },
            axisLabel: { color: '#5d6e86', fontSize: 12 },
          },
          series: [
            {
              name: '平均处理时长',
              type: 'bar',
              barMaxWidth: 18,
              itemStyle: { color: '#36a37a', borderRadius: [0, 4, 4, 0] },
              label: {
                show: true,
                position: 'right',
                formatter: '{c} h',
                color: '#5d6e86',
                fontSize: 11,
              },
              data: data.efficiency_by_lab.map((item) => item.avg_hours),
            },
          ],
        },
        true,
      )
    }
  }
}

function handleResize() {
  charts.forEach((chart) => chart.resize())
}

onMounted(async () => {
  window.addEventListener('resize', handleResize)
  await loadLabs()
  await loadDashboard()
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  charts.forEach((chart) => chart.dispose())
  charts.clear()
})
</script>

<template>
  <div class="page analytics-page">
    <div class="page-header">
      <div>
        <h2>统计分析</h2>
        <p>基于真实数据库的违规、整改、积分概况与趋势图表</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadDashboard">
        刷新
      </el-button>
    </div>

    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" @submit.prevent>
        <el-form-item label="实验室">
          <el-select
            v-model="filters.lab_id"
            placeholder="全部实验室"
            clearable
            style="width: 180px"
          >
            <el-option
              v-for="lab in visibleLabs"
              :key="lab.id"
              :label="lab.name"
              :value="lab.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="时间范围">
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            :clearable="false"
            style="width: 260px"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" @click="loadDashboard">
            查询
          </el-button>
          <el-button :icon="Refresh" @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
      <p class="filter-note">
        总览卡片为今日/本周口径；趋势、分布与处置效率按所选实验室和时间范围统计；低分预警人数为全体学生口径。
      </p>
    </el-card>

    <div v-loading="loading" class="report-body">
      <div v-if="dashboard" class="overview-grid">
        <div v-for="card in overviewCards" :key="card.label" class="stat-card">
          <div class="stat-top">
            <span>{{ card.label }}</span>
            <span class="stat-icon" :style="{ color: card.color }">
              <el-icon><component :is="card.icon" /></el-icon>
            </span>
          </div>
          <div class="stat-value">
            {{ card.value }}<span class="stat-unit">{{ card.unit }}</span>
          </div>
          <div class="stat-hint">{{ card.hint }}</div>
        </div>
      </div>

      <div class="charts-grid">
        <div class="chart-card wide">
          <div class="chart-header">
            <h3>违规与整改趋势</h3>
            <p>按日统计 · 所选时间范围内每日新增违规与整改单</p>
          </div>
          <div ref="trendRef" class="chart-body"></div>
        </div>
        <div class="chart-card">
          <div class="chart-header">
            <h3>实验室分布</h3>
            <p>各实验室违规数与整改单数</p>
          </div>
          <div ref="labRef" class="chart-body"></div>
        </div>
        <div class="chart-card">
          <div class="chart-header">
            <h3>违规类型分布</h3>
            <p>按违规类型统计数量与占比</p>
          </div>
          <div ref="typeRef" class="chart-body"></div>
        </div>
        <div class="chart-card">
          <div class="chart-header">
            <h3>整改状态分布</h3>
            <p>待处理 / 处理中 / 已整改 / 复核通过</p>
          </div>
          <div ref="statusRef" class="chart-body"></div>
        </div>
        <div class="chart-card">
          <div class="chart-header">
            <h3>处置效率</h3>
            <p>已复核整改单从创建到复核的平均时长</p>
          </div>
          <div ref="efficiencyRef" class="chart-body"></div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.analytics-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.filter-note {
  margin: 0 0 6px;
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.6;
}

.report-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 300px;
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 14px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 124px;
  padding: 18px;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
  background: #fff;
}

.stat-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: #8a98ad;
  font-size: 13px;
}

.stat-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: #f3f7fd;
  font-size: 18px;
}

.stat-value {
  color: #10233f;
  font-size: 26px;
  font-weight: 700;
  line-height: 1.2;
}

.stat-unit {
  margin-left: 4px;
  color: #8a98ad;
  font-size: 13px;
  font-weight: 400;
}

.stat-hint {
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.5;
}

.charts-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.chart-card {
  min-width: 0;
  padding: 16px 18px 10px;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
  background: #fff;
}

.chart-card.wide {
  grid-column: 1 / -1;
}

.chart-header h3 {
  margin: 0 0 4px;
  color: #31445f;
  font-size: 14px;
  font-weight: 600;
}

.chart-header p {
  margin: 0;
  color: #8a98ad;
  font-size: 12px;
}

.chart-body {
  width: 100%;
  height: 290px;
}

@media (max-width: 1280px) {
  .overview-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .charts-grid {
    grid-template-columns: 1fr;
  }

  .chart-card.wide {
    grid-column: auto;
  }
}

@media (max-width: 640px) {
  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
