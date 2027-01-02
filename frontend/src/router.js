import { createRouter, createWebHistory } from 'vue-router'
import { auth, clearAuth, homeFor } from './store'
import AppLayout from './views/AppLayout.vue'
import Login from './views/Login.vue'

const routes = [
  { path: '/login', component: Login, meta: { public: true } },
  {
    // 风险揭示书全屏页（不进侧栏布局）：未签署时广场只给目录级信息（G3）
    path: '/risk-disclosure',
    component: () => import('./views/RiskDisclosure.vue'),
    meta: { roles: ['tenant_leader', 'promoter'], title: '风险揭示书' },
  },
  {
    path: '/',
    component: AppLayout,
    children: [
      { path: 'admin/tenants', component: () => import('./views/admin/Tenants.vue'), meta: { roles: ['super_admin'], title: '租户管理' } },
      { path: 'admin/catalog', component: () => import('./views/admin/Catalog.vue'), meta: { roles: ['super_admin'], title: '接入管理' } },
      { path: 'admin/signals', component: () => import('./views/admin/Signals.vue'), meta: { roles: ['super_admin'], title: '信号源管理' } },
      { path: 'admin/signal-governance', component: () => import('./views/admin/SignalGovernance.vue'), meta: { roles: ['super_admin'], title: '信号治理' } },
      { path: 'admin/signal-shares', component: () => import('./views/admin/SignalShares.vue'), meta: { roles: ['super_admin'], title: '信号源分成' } },
      { path: 'admin/ledger', component: () => import('./views/admin/PlatformLedger.vue'), meta: { roles: ['super_admin'], title: '全局台账' } },
      { path: 'admin/settlements', component: () => import('./views/admin/PlatformSettlements.vue'), meta: { roles: ['super_admin'], title: '平台结算' } },
      { path: 'admin/rules', component: () => import('./views/admin/Rules.vue'), meta: { roles: ['super_admin'], title: '平台参数模板' } },
      { path: 'admin/risk', component: () => import('./views/admin/Risk.vue'), meta: { roles: ['super_admin'], title: '跨租户风控' } },
      { path: 'admin/reports', component: () => import('./views/admin/Reports.vue'), meta: { roles: ['super_admin'], title: '全局报表' } },
      { path: 'admin/audit-logs', component: () => import('./views/admin/AuditLogs.vue'), meta: { roles: ['super_admin'], title: '审计日志' } },
      { path: 'tenant/overview', component: () => import('./views/tenant/Overview.vue'), meta: { roles: ['tenant_leader'], title: '子端概览' } },
      { path: 'tenant/catalog', component: () => import('./views/CatalogPublic.vue'), meta: { roles: ['tenant_leader'], title: '支持的券商与交易所' } },
      { path: 'tenant/signals', component: () => import('./views/SignalSquare.vue'), meta: { roles: ['tenant_leader'], title: '信号源广场' } },
      { path: 'tenant/team-signals', component: () => import('./views/tenant/TenantSignals.vue'), meta: { roles: ['tenant_leader'], title: '团队信号' } },
      { path: 'tenant/members', component: () => import('./views/tenant/Members.vue'), meta: { roles: ['tenant_leader'], title: '归属树' } },
      { path: 'tenant/accounts', component: () => import('./views/tenant/Accounts.vue'), meta: { roles: ['tenant_leader'], title: '交易账户' } },
      { path: 'tenant/settlements', component: () => import('./views/tenant/Settlements.vue'), meta: { roles: ['tenant_leader'], title: '结算接入' } },
      { path: 'tenant/ledger', component: () => import('./views/tenant/Ledger.vue'), meta: { roles: ['tenant_leader'], title: '结算台账' } },
      { path: 'tenant/payouts', component: () => import('./views/tenant/Payouts.vue'), meta: { roles: ['tenant_leader'], title: 'USDT 打款' } },
      { path: 'tenant/rules', component: () => import('./views/tenant/Rules.vue'), meta: { roles: ['tenant_leader'], title: '计酬参数' } },
      { path: 'member/ledger', component: () => import('./views/member/MyLedger.vue'), meta: { roles: ['promoter'], title: '我的账单' } },
      { path: 'member/catalog', component: () => import('./views/CatalogPublic.vue'), meta: { roles: ['promoter'], title: '支持的券商与交易所' } },
      { path: 'member/signals', component: () => import('./views/SignalSquare.vue'), meta: { roles: ['promoter'], title: '信号源广场' } },
      { path: 'member/my-signals', component: () => import('./views/member/MySignals.vue'), meta: { roles: ['tenant_leader', 'promoter'], title: '我的信号' } },
      { path: 'member/verification', component: () => import('./views/member/MyVerification.vue'), meta: { roles: ['tenant_leader', 'promoter'], title: '实名认证' } },
      { path: 'signals/:id', component: () => import('./views/SignalDetail.vue'), meta: { roles: ['super_admin', 'tenant_leader', 'promoter'], title: '信号源详情' } },
      { path: 'member/team', component: () => import('./views/member/MyTeam.vue'), meta: { roles: ['promoter'], title: '我的团队' } },
      { path: 'member/address', component: () => import('./views/member/MyAddress.vue'), meta: { roles: ['promoter'], title: '收款地址' } },
      { path: 'member/accounts', component: () => import('./views/member/MyAccounts.vue'), meta: { roles: ['promoter'], title: '我的账户' } },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  if (to.meta.public) return true
  // token 缺失或本地登录态损坏（角色未知）一律清掉回登录页，避免无限重定向
  if (!auth.token || homeFor(auth.role) === '/login') {
    clearAuth()
    return '/login'
  }
  if (to.path === '/') return homeFor(auth.role)
  if (to.meta.roles && !to.meta.roles.includes(auth.role)) return homeFor(auth.role)
  return true
})

// 发版后旧页面按需加载旧 hash 的 chunk 会失败：10 秒内刷新一次拿新 index.html，避免白屏
router.onError((error, to) => {
  const msg = String((error && error.message) || '')
  if (!/Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i.test(msg)) return
  let last = 0
  try {
    last = Number(sessionStorage.getItem('fx_chunk_reload_at') || 0)
  } catch (e) {
    /* ignore */
  }
  if (Date.now() - last > 10000) {
    try {
      sessionStorage.setItem('fx_chunk_reload_at', String(Date.now()))
    } catch (e) {
      /* ignore */
    }
    location.assign(to && to.fullPath ? to.fullPath : '/')
  }
})

export default router
