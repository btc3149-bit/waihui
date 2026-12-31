<template>
  <div class="login-page">
    <section class="brand-side">
      <div class="brand-inner">
        <div class="brand-head">
          <h1 class="brand-title">外汇会员系统</h1>
          <p class="brand-sub">EA 盈利分成 · 团队计酬 SaaS</p>
          <div class="brand-rule" aria-hidden="true"></div>
        </div>
        <ul class="role-list">
          <li class="role-item">
            <span class="role-icon"><AppIcon name="shield" :size="18" /></span>
            <div class="role-text">
              <div class="role-name">平台超管</div>
              <div class="role-desc">管理租户与平台配置</div>
            </div>
          </li>
          <li class="role-item">
            <span class="role-icon"><AppIcon name="team" :size="18" /></span>
            <div class="role-text">
              <div class="role-name">团队长</div>
              <div class="role-desc">管理归属树、结算接入与 USDT 打款</div>
            </div>
          </li>
          <li class="role-item">
            <span class="role-icon"><AppIcon name="wallet" :size="18" /></span>
            <div class="role-text">
              <div class="role-name">推广员</div>
              <div class="role-desc">查看账单、团队与收款地址</div>
            </div>
          </li>
        </ul>
      </div>
    </section>

    <section class="form-side">
      <div class="login-card">
        <h2 class="card-title">登录</h2>
        <p class="card-sub">使用分配的账号进入对应工作台</p>
        <el-form :model="form" label-position="top" class="login-form" @submit.prevent="submit">
          <el-form-item label="账号">
            <el-input
              v-model="form.username"
              size="large"
              placeholder="请输入账号"
              autocomplete="username"
            />
          </el-form-item>
          <el-form-item label="密码">
            <el-input
              v-model="form.password"
              size="large"
              type="password"
              show-password
              placeholder="请输入密码"
              autocomplete="current-password"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-button class="submit-btn" type="primary" :loading="loading" @click="submit">
            登录
          </el-button>
        </el-form>
        <p class="card-foot">超管 = 平台总端 ｜ 团队长 = 子端 ｜ 推广员 / 客户 = 成员端</p>
      </div>
    </section>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { doLogin, homeFor } from '../store'
import { errMsg } from '../api'
import AppIcon from '../components/AppIcon.vue'

const router = useRouter()
const form = reactive({ username: '', password: '' })
const loading = ref(false)

async function submit() {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入账号和密码')
    return
  }
  loading.value = true
  try {
    const d = await doLogin(form.username.trim(), form.password)
    form.password = ''
    router.push(homeFor(d.role))
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  min-height: 100dvh;
  display: flex;
  background: var(--paper);
}

/* 左：品牌面 */
.brand-side {
  flex: 1 1 48%;
  position: relative;
  display: flex;
  align-items: center;
  background-color: var(--ink-900);
  background-image: radial-gradient(
      circle at 16% 10%,
      rgba(201, 154, 75, 0.1),
      transparent 46%
    ),
    linear-gradient(rgba(255, 255, 255, 0.028) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.028) 1px, transparent 1px);
  background-size: auto, 32px 32px, 32px 32px;
  color: #ffffff;
  overflow: hidden;
}

.brand-inner {
  width: 100%;
  max-width: 440px;
  margin: 0 auto;
  padding: var(--sp-12) var(--sp-8);
}

.brand-title {
  font-size: var(--fs-3xl);
  font-weight: 600;
  letter-spacing: 0.02em;
  line-height: 1.25;
  color: #ffffff;
}

.brand-sub {
  margin-top: var(--sp-2);
  font-size: var(--fs-md);
  color: rgba(255, 255, 255, 0.62);
  letter-spacing: 0.02em;
}

.brand-rule {
  width: 36px;
  height: 2px;
  margin: var(--sp-6) 0 var(--sp-8);
  background: var(--gold-500);
  border-radius: 1px;
}

.role-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
}

.role-item {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
}

.role-icon {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: var(--r-sm);
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: var(--gold-500);
}

.role-name {
  font-size: var(--fs-md);
  font-weight: 600;
  color: #ffffff;
  line-height: 1.4;
}

.role-desc {
  margin-top: 2px;
  font-size: var(--fs-sm);
  color: rgba(255, 255, 255, 0.58);
  line-height: 1.5;
}

/* 右：登录卡 */
.form-side {
  flex: 1 1 52%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-8) var(--sp-6);
}

.login-card {
  width: 100%;
  max-width: 400px;
  padding: var(--sp-8) var(--sp-6);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  box-shadow: var(--sh-2);
}

.card-title {
  font-size: var(--fs-xl);
  font-weight: 600;
  line-height: 1.25;
  color: var(--text-1);
}

.card-sub {
  margin-top: var(--sp-1);
  margin-bottom: var(--sp-6);
  font-size: var(--fs-sm);
  color: var(--text-3);
}

.login-form :deep(.el-form-item) {
  margin-bottom: 18px;
}

.login-form :deep(.el-form-item__label) {
  padding-bottom: 6px;
  line-height: 1.4;
  font-size: var(--fs-sm);
}

.login-form :deep(.el-input__wrapper) {
  min-height: 44px;
  padding: 0 12px;
}

.login-form :deep(.el-input__inner) {
  height: 42px;
  font-size: var(--fs-md);
}

.login-form :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--brand-500) inset,
    0 0 0 3px color-mix(in srgb, var(--brand-600) 16%, transparent);
}

.submit-btn {
  width: 100%;
  height: 44px;
  margin-top: var(--sp-2);
  font-size: var(--fs-md);
  font-weight: 600;
  letter-spacing: 0.04em;
}

.card-foot {
  margin-top: var(--sp-4);
  font-size: var(--fs-xs);
  color: var(--text-3);
  line-height: 1.55;
}

@media (max-width: 900px) {
  .brand-side {
    display: none;
  }

  .form-side {
    flex: 1 1 100%;
    padding: var(--sp-6) var(--sp-4);
    background: var(--paper);
  }

  .login-card {
    padding: var(--sp-6) var(--sp-4);
  }
}

@media (prefers-reduced-motion: reduce) {
  .login-card {
    transition: none;
  }
}
</style>
