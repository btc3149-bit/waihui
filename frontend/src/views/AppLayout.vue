<template>
  <div class="layout">
    <!-- 桌面侧栏 -->
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-name">外汇会员系统</div>
        <div class="brand-rule" aria-hidden="true"></div>
        <div class="brand-sub">EA 分成 · 团队计酬</div>
      </div>
      <div class="side-scroll">
        <el-menu class="nav-menu" :default-active="route.path" router>
          <el-menu-item-group v-for="g in menuGroups" :key="g.name" :title="g.name">
            <el-menu-item v-for="m in g.items" :key="m.path" :index="m.path">
              <AppIcon :name="m.icon" :size="17" />
              <span class="nav-label">{{ m.label }}</span>
            </el-menu-item>
          </el-menu-item-group>
        </el-menu>
      </div>
    </aside>

    <div class="content">
      <!-- 顶栏 -->
      <header class="topbar">
        <div class="topbar-left">
          <button
            type="button"
            class="nav-toggle"
            aria-label="打开导航菜单"
            @click="navOpen = true"
          >
            <AppIcon name="menu" :size="20" />
          </button>
          <span class="topbar-title">{{ route.meta.title || '' }}</span>
        </div>
        <div class="topbar-right">
          <span class="chip role-chip" :class="roleChip">{{ roleLabel }}</span>
          <span class="who">{{ auth.displayName }}</span>
          <el-button class="hdr-btn" @click="openPwd">
            <AppIcon name="key" :size="16" />
            <span class="hdr-btn-text">修改密码</span>
          </el-button>
          <el-button class="hdr-btn" @click="logout">
            <AppIcon name="logout" :size="16" />
            <span class="hdr-btn-text">退出</span>
          </el-button>
        </div>
      </header>

      <main class="main">
        <router-view v-slot="{ Component }">
          <transition name="fade-slide" mode="out-in">
            <component :is="Component" :key="route.path" />
          </transition>
        </router-view>
      </main>
    </div>

    <!-- 移动端抽屉导航 -->
    <el-drawer
      v-model="navOpen"
      direction="ltr"
      size="248px"
      :with-header="false"
      class="nav-drawer"
    >
      <div class="drawer-inner">
        <div class="brand">
          <div class="brand-name">外汇会员系统</div>
          <div class="brand-rule" aria-hidden="true"></div>
          <div class="brand-sub">EA 分成 · 团队计酬</div>
        </div>
        <div class="side-scroll">
          <el-menu class="nav-menu" :default-active="route.path" router>
            <el-menu-item-group v-for="g in menuGroups" :key="g.name" :title="g.name">
              <el-menu-item v-for="m in g.items" :key="m.path" :index="m.path">
                <AppIcon :name="m.icon" :size="17" />
                <span class="nav-label">{{ m.label }}</span>
              </el-menu-item>
            </el-menu-item-group>
          </el-menu>
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="pwdDlg" title="修改密码" width="440px">
      <el-form :model="pwdForm" label-position="top" class="pwd-form">
        <el-form-item label="原密码">
          <el-input v-model="pwdForm.old_password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input
            v-model="pwdForm.new_password"
            show-password
            placeholder="至少 8 位，含字母与数字"
            autocomplete="new-password"
          />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input
            v-model="pwdForm.confirm"
            show-password
            autocomplete="new-password"
            @keyup.enter="submitPwd"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pwdDlg = false">取消</el-button>
        <el-button type="primary" :loading="pwdSaving" @click="submitPwd">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { auth, clearAuth } from '../store'
import { passwordError } from '../password'
import AppIcon from '../components/AppIcon.vue'

const route = useRoute()
const router = useRouter()

const MENUS = {
  super_admin: [
    { path: '/admin/tenants', label: '租户管理' },
    { path: '/admin/catalog', label: '接入管理' },
    { path: '/admin/signals', label: '信号源管理' },
    { path: '/admin/signal-governance', label: '信号治理' },
    { path: '/admin/signal-shares', label: '信号源分成' },
    { path: '/admin/ledger', label: '全局台账' },
    { path: '/admin/settlements', label: '平台结算' },
    { path: '/admin/rules', label: '平台参数模板' },
    { path: '/admin/risk', label: '跨租户风控' },
    { path: '/admin/reports', label: '全局报表' },
    { path: '/admin/audit-logs', label: '审计日志' },
  ],
  tenant_leader: [
    { path: '/tenant/overview', label: '子端概览' },
    { path: '/tenant/catalog', label: '券商与交易所' },
    { path: '/tenant/signals', label: '信号源广场' },
    { path: '/tenant/team-signals', label: '团队信号' },
    { path: '/member/my-signals', label: '我的信号' },
    { path: '/member/verification', label: '实名认证' },
    { path: '/tenant/members', label: '归属树' },
    { path: '/tenant/accounts', label: '交易账户' },
    { path: '/tenant/settlements', label: '结算接入' },
    { path: '/tenant/ledger', label: '结算台账' },
    { path: '/tenant/payouts', label: 'USDT 打款' },
    { path: '/tenant/rules', label: '计酬参数' },
  ],
  promoter: [
    { path: '/member/ledger', label: '我的账单' },
    { path: '/member/catalog', label: '券商与交易所' },
    { path: '/member/signals', label: '信号源广场' },
    { path: '/member/my-signals', label: '我的信号' },
    { path: '/member/team', label: '我的团队' },
    { path: '/member/address', label: '收款地址' },
    { path: '/member/accounts', label: '我的账户' },
    { path: '/member/verification', label: '实名认证' },
  ],
}
const ROLE = { super_admin: '平台超管', tenant_leader: '团队长', promoter: '推广员' }
const ROLE_CHIP = { super_admin: 'is-brand', tenant_leader: 'is-gold', promoter: 'is-info' }

// 菜单分组与图标元数据（仅展示层，path/label 与 MENUS 保持一致）
const MENU_META = {
  '/admin/tenants': { group: '运营', icon: 'users' },
  '/admin/catalog': { group: '运营', icon: 'plug' },
  '/admin/signals': { group: '运营', icon: 'signal' },
  '/admin/signal-governance': { group: '运营', icon: 'shield' },
  '/admin/signal-shares': { group: '资金', icon: 'split' },
  '/admin/ledger': { group: '资金', icon: 'wallet' },
  '/admin/settlements': { group: '资金', icon: 'bank' },
  '/admin/reports': { group: '资金', icon: 'chart' },
  '/admin/rules': { group: '配置', icon: 'settings' },
  '/admin/risk': { group: '风控', icon: 'shield' },
  '/admin/audit-logs': { group: '风控', icon: 'file' },

  '/tenant/overview': { group: '总览与接入', icon: 'dashboard' },
  '/tenant/catalog': { group: '总览与接入', icon: 'globe' },
  '/tenant/signals': { group: '总览与接入', icon: 'signal' },
  '/tenant/team-signals': { group: '总览与接入', icon: 'team' },
  '/tenant/members': { group: '团队与账户', icon: 'team' },
  '/tenant/accounts': { group: '团队与账户', icon: 'wallet' },
  '/tenant/settlements': { group: '结算与打款', icon: 'upload' },
  '/tenant/ledger': { group: '结算与打款', icon: 'file' },
  '/tenant/payouts': { group: '结算与打款', icon: 'bank' },
  '/tenant/rules': { group: '参数', icon: 'settings' },

  '/member/ledger': { group: '我的业务', icon: 'file' },
  '/member/team': { group: '我的业务', icon: 'team' },
  '/member/catalog': { group: '发现', icon: 'globe' },
  '/member/signals': { group: '发现', icon: 'signal' },
  '/member/my-signals': { group: '发现', icon: 'signal' },
  '/member/address': { group: '账户', icon: 'link' },
  '/member/accounts': { group: '账户', icon: 'wallet' },
  '/member/verification': { group: '账户', icon: 'shield' },
}
const GROUP_ORDER = {
  super_admin: ['运营', '资金', '风控', '配置'],
  tenant_leader: ['总览与接入', '团队与账户', '结算与打款', '参数', '发现', '账户'],
  promoter: ['我的业务', '发现', '账户'],
}

const menus = computed(() => MENUS[auth.role] || [])
const roleLabel = computed(() => ROLE[auth.role] || auth.role)
const roleChip = computed(() => ROLE_CHIP[auth.role] || 'is-info')

const menuGroups = computed(() => {
  const map = new Map()
  for (const m of menus.value) {
    const meta = MENU_META[m.path] || { group: '其它', icon: 'file' }
    if (!map.has(meta.group)) map.set(meta.group, [])
    map.get(meta.group).push({ ...m, icon: meta.icon })
  }
  const order = GROUP_ORDER[auth.role] || []
  const out = []
  for (const name of order) {
    if (map.has(name)) {
      out.push({ name, items: map.get(name) })
      map.delete(name)
    }
  }
  for (const [name, items] of map) out.push({ name, items })
  return out
})

const navOpen = ref(false)
watch(
  () => route.path,
  () => {
    navOpen.value = false
  },
)

const pwdDlg = ref(false)
const pwdSaving = ref(false)
const pwdForm = reactive({ old_password: '', new_password: '', confirm: '' })

function openPwd() {
  Object.assign(pwdForm, { old_password: '', new_password: '', confirm: '' })
  pwdDlg.value = true
}

async function submitPwd() {
  if (!pwdForm.old_password || !pwdForm.new_password) {
    ElMessage.warning('请填写完整')
    return
  }
  const err = passwordError(pwdForm.new_password)
  if (err) {
    ElMessage.warning(err)
    return
  }
  if (pwdForm.new_password !== pwdForm.confirm) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  pwdSaving.value = true
  try {
    await api.post('/auth/change-password', {
      old_password: pwdForm.old_password,
      new_password: pwdForm.new_password,
    })
    ElMessage.success('密码已修改')
    pwdDlg.value = false
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    pwdSaving.value = false
  }
}

function logout() {
  clearAuth()
  router.push('/login')
}
</script>

<style>
/* 抽屉被 teleport 到 body，使用独立类名做全局样式（不影响其它页面） */
.nav-drawer {
  background: var(--ink-900);
}

.nav-drawer .el-drawer__body {
  padding: 0;
  background: var(--ink-900);
}
</style>

<style scoped>
.layout {
  display: flex;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
  background: var(--paper);
}

/* 侧栏 */
.sidebar {
  flex: 0 0 224px;
  width: 224px;
  display: flex;
  flex-direction: column;
  background: var(--ink-900);
  border-right: 1px solid var(--ink-800);
  overflow: hidden;
}

.drawer-inner {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--ink-900);
}

.brand {
  padding: 20px 18px 14px;
}

.brand-name {
  font-size: var(--fs-lg);
  font-weight: 600;
  letter-spacing: 0.04em;
  line-height: 1.3;
  color: #ffffff;
}

.brand-rule {
  width: 28px;
  height: 2px;
  margin: 10px 0 8px;
  background: var(--gold-500);
  border-radius: 1px;
}

.brand-sub {
  font-size: 11px;
  letter-spacing: 0.08em;
  color: rgba(255, 255, 255, 0.52);
}

.side-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-bottom: 12px;
}

.nav-menu {
  --el-menu-bg-color: transparent;
  --el-menu-text-color: rgba(255, 255, 255, 0.72);
  --el-menu-hover-bg-color: var(--ink-800);
  --el-menu-active-color: #ffffff;
  --el-menu-item-height: 40px;
  --el-menu-base-level-padding: 14px;
  --el-menu-level-padding: 12px;
  --el-menu-border-color: transparent;
  background: transparent;
  border-right: 0;
  padding: 4px 0 0;
}

.nav-menu :deep(.el-menu-item-group__title) {
  padding: 14px 18px 6px !important;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.1em;
  line-height: 1.4;
  color: rgba(255, 255, 255, 0.42);
}

.nav-menu :deep(.el-menu-item) {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 40px;
  line-height: 40px;
  margin: 2px 8px;
  padding-left: 14px !important;
  border-radius: var(--r-sm);
  font-size: var(--fs-sm);
  color: rgba(255, 255, 255, 0.72);
  transition: background-color 0.15s var(--ease-out), color 0.15s var(--ease-out);
}

.nav-menu :deep(.el-menu-item:hover) {
  background: var(--ink-800);
  color: #ffffff;
}

.nav-menu :deep(.el-menu-item.is-active) {
  background: rgba(15, 107, 92, 0.55);
  background: color-mix(in srgb, var(--brand-600) 60%, transparent);
  color: #ffffff;
  font-weight: 500;
}

.nav-menu :deep(.el-menu-item.is-active::before) {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 3px;
  border-radius: 0 2px 2px 0;
  background: var(--gold-500);
}

.nav-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 主体 */
.content {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.topbar {
  flex: 0 0 auto;
  height: 56px;
  padding: 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  background: var(--surface);
  border-bottom: 1px solid var(--line);
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  min-width: 0;
}

.topbar-title {
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex: none;
}

.nav-toggle {
  display: none;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  margin-left: -10px;
  padding: 0;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--text-1);
  cursor: pointer;
}

.nav-toggle:hover {
  background: var(--surface-2);
}

.who {
  margin: 0 4px;
  font-size: var(--fs-sm);
  color: var(--text-2);
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.role-chip {
  flex: none;
}

.hdr-btn {
  display: inline-flex;
  align-items: center;
  height: 32px;
  padding: 0 10px;
}

.hdr-btn-text {
  margin-left: 6px;
}

.main {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 20px 24px 32px;
  background: var(--paper);
}

/* 页面切换：淡入 + 微位移 */
.fade-slide-enter-active,
.fade-slide-leave-active {
  transition: opacity 0.15s var(--ease-out), transform 0.15s var(--ease-out);
}

.fade-slide-enter-from {
  opacity: 0;
  transform: translateY(6px);
}

.fade-slide-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.pwd-form {
  padding-top: 2px;
}

/* 移动端 */
@media (max-width: 768px) {
  .sidebar {
    display: none;
  }

  .nav-toggle {
    display: inline-flex;
  }

  .topbar {
    height: auto;
    min-height: 56px;
    padding: 6px 12px;
  }

  .who {
    display: none;
  }

  .hdr-btn {
    width: 44px;
    height: 44px;
    padding: 0;
    justify-content: center;
  }

  .hdr-btn-text {
    display: none;
  }

  .main {
    padding: 12px 12px 24px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .fade-slide-enter-active,
  .fade-slide-leave-active {
    transition: none;
  }

  .fade-slide-enter-from,
  .fade-slide-leave-to {
    opacity: 1;
    transform: none;
  }
}
</style>
