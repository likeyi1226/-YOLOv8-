<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Coin,
  Document,
  Download,
  Refresh,
  Tickets,
} from '@element-plus/icons-vue'
import { listLabs } from '@/api/labs'
import { downloadReport } from '@/api/reports'
import { useAuthStore } from '@/stores/auth'
import { getErrorMessage } from '@/utils/format'

const auth = useAuthStore()
const labs = ref([])
const visibleLabs = computed(() =>
  labs.value.filter(
    (lab) => auth.isAdmin || lab.manager_id === auth.user?.id,
  ),
)
const filters = reactive({ lab_id: '' })
const dateRange = ref([])
const exporting = ref('')

const exportCards = [
  {
    kind: 'violations',
    title: '违规记录',
    icon: Document,
    color: '#f56c6c',
    desc: '导出违规抓拍记录、责任人、处理状态与备注。',
    fields:
      '违规ID、违规类型、来源、置信度、实验室、摄像头、责任人、状态、发生时间、确认人、确认时间、备注、抓拍路径',
    scopeNote: '实验室筛选与日期范围生效；实验室管理员仅能导出自己负责的实验室。',
  },
  {
    kind: 'rectifications',
    title: '整改记录',
    icon: Tickets,
    color: '#409eff',
    desc: '导出整改单、责任人、期限、整改措施与复核信息。',
    fields:
      '整改单号、违规ID、违规类型、实验室、责任人、状态、截止时间、是否逾期、整改措施、处理时间、复核人、复核意见、复核时间、创建时间',
    scopeNote: '实验室筛选与日期范围生效；实验室管理员仅能导出自己负责的实验室。',
  },
  {
    kind: 'points',
    title: '积分台账',
    icon: Coin,
    color: '#e6a23c',
    desc: '导出学生安全积分每次变动的明细与余额。',
    fields:
      '台账ID、学生姓名、学号、变动值、变动原因、关联违规ID、关联整改单ID、变动后余额、操作人、变动时间',
    scopeNote: '积分台账按学生账户口径，不受实验室筛选影响；日期范围生效。',
  },
]

async function loadLabs() {
  try {
    const { data } = await listLabs({ page: 1, page_size: 200 })
    labs.value = data.items
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '加载实验室列表失败'))
  }
}

function buildParams(kind) {
  const params = {}
  if (kind !== 'points' && filters.lab_id) {
    params.lab_id = filters.lab_id
  }
  if (dateRange.value?.length === 2) {
    params.start_time = `${dateRange.value[0]}T00:00:00`
    params.end_time = `${dateRange.value[1]}T23:59:59`
  }
  return params
}

function resetFilters() {
  filters.lab_id = ''
  dateRange.value = []
}

async function exportData(kind, format) {
  if (exporting.value) return
  exporting.value = `${kind}-${format}`
  try {
    const response = await downloadReport(kind, {
      ...buildParams(kind),
      format,
    })
    const blob =
      response.data instanceof Blob
        ? response.data
        : new Blob([response.data])
    const disposition =
      response.headers?.['content-disposition'] ||
      response.headers?.['Content-Disposition'] ||
      ''
    const match = /filename="?([^";]+)"?/i.exec(disposition)
    const fallback = `${kind}_${new Date()
      .toISOString()
      .slice(0, 19)
      .replace(/[-:T]/g, '')}.${format}`
    const filename = match ? match[1] : fallback
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    ElMessage.success(`已导出 ${filename}`)
  } catch (error) {
    let message = '导出失败，请稍后重试'
    const data = error?.response?.data
    if (data instanceof Blob) {
      try {
        const text = await data.text()
        const parsed = JSON.parse(text)
        if (typeof parsed.detail === 'string') message = parsed.detail
      } catch {
        // 保留默认提示
      }
    } else if (typeof data?.detail === 'string') {
      message = data.detail
    }
    ElMessage.error(message)
  } finally {
    exporting.value = ''
  }
}

onMounted(loadLabs)
</script>

<template>
  <div class="page reports-page">
    <div class="page-header">
      <div>
        <h2>报表导出</h2>
        <p>将违规记录、整改记录与积分台账导出为 CSV 或 Excel 文件</p>
      </div>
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
            clearable
            style="width: 260px"
          />
        </el-form-item>
        <el-form-item>
          <el-button :icon="Refresh" @click="resetFilters">清空筛选</el-button>
        </el-form-item>
      </el-form>
      <p class="filter-note">
        未选择时间范围时导出全部数据；CSV 文件带 UTF-8 BOM，可直接用 Excel 打开。
      </p>
    </el-card>

    <div class="export-grid">
      <div v-for="card in exportCards" :key="card.kind" class="export-card">
        <div class="export-icon" :style="{ color: card.color }">
          <el-icon><component :is="card.icon" /></el-icon>
        </div>
        <h3>{{ card.title }}</h3>
        <p class="export-desc">{{ card.desc }}</p>
        <p class="export-fields">包含字段：{{ card.fields }}</p>
        <p class="export-scope">{{ card.scopeNote }}</p>
        <div class="export-actions">
          <el-button
            :icon="Download"
            :loading="exporting === `${card.kind}-csv`"
            @click="exportData(card.kind, 'csv')"
          >
            导出 CSV
          </el-button>
          <el-button
            type="primary"
            :icon="Download"
            :loading="exporting === `${card.kind}-xlsx`"
            @click="exportData(card.kind, 'xlsx')"
          >
            导出 Excel
          </el-button>
        </div>
      </div>
    </div>

    <div class="export-tip">
      <strong>说明：</strong>
      违规记录和整改记录按所选实验室与日期范围导出；积分台账导出为账户口径。CSV 与 Excel 内容一致，日期时间格式为
      YYYY-MM-DD HH:MM:SS，实验室管理员仅能导出自己负责实验室的违规与整改数据。
    </div>
  </div>
</template>

<style scoped>
.filter-note {
  margin: 0 0 6px;
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.6;
}

.export-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.export-card {
  display: flex;
  flex-direction: column;
  padding: 22px;
  border: 1px solid rgba(15, 42, 74, 0.06);
  border-radius: 14px;
  background: #fff;
}

.export-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: #f3f7fd;
  font-size: 22px;
}

.export-card h3 {
  margin: 14px 0 8px;
  color: #10233f;
  font-size: 16px;
}

.export-desc {
  margin: 0 0 12px;
  color: #5d6e86;
  font-size: 13px;
  line-height: 1.7;
}

.export-fields,
.export-scope {
  margin: 0 0 10px;
  color: #8a98ad;
  font-size: 12px;
  line-height: 1.7;
}

.export-actions {
  display: flex;
  gap: 8px;
  margin-top: auto;
  padding-top: 10px;
}

.export-actions .el-button {
  flex: 1;
  margin-left: 0;
}

.export-tip {
  margin-top: 16px;
  padding: 14px 18px;
  border: 1px dashed rgba(64, 158, 255, 0.35);
  border-radius: 12px;
  color: #5d6e86;
  background: #f7fbff;
  font-size: 12px;
  line-height: 1.8;
}

@media (max-width: 1100px) {
  .export-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 720px) {
  .export-grid {
    grid-template-columns: 1fr;
  }
}
</style>
