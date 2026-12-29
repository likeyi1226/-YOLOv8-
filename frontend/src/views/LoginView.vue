<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User, VideoCamera, Warning, TrendCharts } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { getErrorMessage } from '@/utils/format'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const formRef = ref()
const loading = ref(false)
const form = reactive({ username: '', password: '' })
const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}
const demoAccounts = [
  { label: '系统管理员', username: 'admin', password: 'admin123' },
  { label: '实验室管理员', username: 'labadmin', password: 'labadmin123' },
  { label: '学生', username: 'student', password: 'student123' },
]

function fillDemo(account) {
  form.username = account.username
  form.password = account.password
}

async function submit() {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  loading.value = true
  try {
    await auth.login(form.username.trim(), form.password)
    ElMessage.success('登录成功')
    const redirect =
      typeof route.query.redirect === 'string' ? route.query.redirect : '/dashboard'
    await router.replace(redirect)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '登录失败，请检查账号或密码'))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-shell">
      <section class="login-intro">
        <div class="intro-badge">本科毕业设计</div>
        <h1>明安实验室<br />安全行为智能监测系统</h1>
        <p class="intro-desc">
          基于 YOLOv8 的实验室安全行为智能监测与整改闭环管理平台
        </p>
        <ul class="intro-points">
          <li>
            <el-icon><VideoCamera /></el-icon>
            <div>
              <strong>智能识别</strong>
              <span>防护装备穿戴检测 · 危险区域入侵检测</span>
            </div>
          </li>
          <li>
            <el-icon><Warning /></el-icon>
            <div>
              <strong>闭环处置</strong>
              <span>抓拍取证 · 整改复查 · 人员安全积分</span>
            </div>
          </li>
          <li>
            <el-icon><TrendCharts /></el-icon>
            <div>
              <strong>数据决策</strong>
              <span>违规统计 · 处置效率 · 多维报表</span>
            </div>
          </li>
        </ul>
        <div class="intro-footer">明安 · 让实验室安全管理更主动</div>
      </section>

      <section class="login-card">
        <h2>欢迎登录</h2>
        <p class="login-sub">请输入账号密码进入系统</p>
        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          size="large"
          @submit.prevent="submit"
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model="form.username"
              placeholder="请输入用户名"
              :prefix-icon="User"
              autocomplete="username"
            />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              placeholder="请输入密码"
              :prefix-icon="Lock"
              autocomplete="current-password"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-button
            class="login-button"
            type="primary"
            size="large"
            :loading="loading"
            @click="submit"
          >
            登录系统
          </el-button>
        </el-form>

        <div class="demo-accounts">
          <span class="demo-title">演示账号（点击填入）</span>
          <div class="demo-tags">
            <el-tag
              v-for="account in demoAccounts"
              :key="account.username"
              class="demo-tag"
              effect="plain"
              round
              @click="fillDemo(account)"
            >
              {{ account.label }} · {{ account.username }}
            </el-tag>
          </div>
        </div>
        <div class="login-footer">M1 · 登录认证与基础配置</div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: 32px 20px;
  background:
    radial-gradient(circle at 82% 12%, rgba(64, 158, 255, 0.18), transparent 32%),
    radial-gradient(circle at 10% 88%, rgba(54, 163, 122, 0.15), transparent 34%),
    #f4f7fb;
}

.login-shell {
  display: grid;
  grid-template-columns: 1.05fr 0.95fr;
  width: min(1040px, 100%);
  min-height: 600px;
  overflow: hidden;
  border-radius: 24px;
  background: #fff;
  box-shadow: 0 24px 70px rgba(15, 42, 74, 0.16);
}

.login-intro {
  display: flex;
  flex-direction: column;
  padding: 56px 48px 40px;
  color: #fff;
  background:
    linear-gradient(150deg, rgba(15, 42, 74, 0.95), rgba(18, 57, 95, 0.92)),
    url("data:image/svg+xml,%3Csvg width='120' height='120' viewBox='0 0 120 120' xmlns='http://www.w3.org/2000/svg'%3E%3Cpath d='M0 60h120M60 0v120' stroke='%23ffffff' stroke-opacity='.04' stroke-width='1'/%3E%3C/svg%3E");
}

.intro-badge {
  align-self: flex-start;
  padding: 5px 12px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  border-radius: 999px;
  color: rgba(255, 255, 255, 0.78);
  font-size: 12px;
  letter-spacing: 0.06em;
}

.login-intro h1 {
  margin: 26px 0 16px;
  font-size: 36px;
  line-height: 1.35;
  letter-spacing: 0.01em;
}

.intro-desc {
  margin: 0;
  color: rgba(255, 255, 255, 0.66);
  font-size: 14px;
  line-height: 1.8;
}

.intro-points {
  display: grid;
  gap: 20px;
  margin: 40px 0 0;
  padding: 0;
  list-style: none;
}

.intro-points li {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}

.intro-points .el-icon {
  flex: none;
  margin-top: 2px;
  padding: 8px;
  box-sizing: content-box;
  border-radius: 10px;
  color: #9ed0ff;
  background: rgba(64, 158, 255, 0.18);
  font-size: 18px;
}

.intro-points strong {
  display: block;
  margin-bottom: 4px;
  font-size: 14px;
}

.intro-points span {
  color: rgba(255, 255, 255, 0.58);
  font-size: 12px;
}

.intro-footer {
  margin-top: auto;
  padding-top: 24px;
  color: rgba(255, 255, 255, 0.35);
  font-size: 12px;
  letter-spacing: 0.08em;
}

.login-card {
  display: flex;
  flex-direction: column;
  padding: 56px 46px 34px;
}

.login-card h2 {
  margin: 0 0 8px;
  color: #10233f;
  font-size: 26px;
}

.login-sub {
  margin: 0 0 30px;
  color: #8a98ad;
  font-size: 13px;
}

.login-button {
  width: 100%;
  margin-top: 8px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.demo-accounts {
  margin-top: 26px;
  padding: 14px 16px;
  border-radius: 12px;
  background: #f7f9fc;
}

.demo-title {
  display: block;
  margin-bottom: 10px;
  color: #8a98ad;
  font-size: 12px;
}

.demo-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.demo-tag {
  cursor: pointer;
}

.login-footer {
  margin-top: auto;
  padding-top: 22px;
  color: #b3bfd0;
  font-size: 12px;
  text-align: center;
}

@media (max-width: 860px) {
  .login-shell {
    grid-template-columns: 1fr;
  }

  .login-intro {
    display: none;
  }

  .login-card {
    padding: 40px 28px 28px;
  }
}
</style>
