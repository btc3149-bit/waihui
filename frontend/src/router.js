import { createRouter, createWebHistory } from 'vue-router'
import { auth, homeFor } from './store'
import AppLayout from './views/AppLayout.vue'
import Login from './views/Login.vue'

const routes = [
  { path: '/login', component: Login, meta: { public: true } },
  {
    path: '/',
    component: AppLayout,
    children: [
      { path: 'admin/tenants', component: () => import('./views/admin/Tenants.vue'), meta: { roles: ['super_admin'], title: '租户管理' } },
      { path: 'admin/ledger', component: () => import('./views/admin/PlatformLedger.vue'), meta: { roles: ['super_admin'], title: '全局台账' } },
      { path: 'admin/settlements', component: () => import('./views/admin/PlatformSettlements.vue'), meta: { roles: ['super_admin'], title: '平台结算' } },
      { path: 'admin/rules', component: () => import('./views/admin/Rules.vue'), meta: { roles: ['super_admin'], title: '平台参数模板' } },
      { path: 'admin/risk', component: () => import('./views/admin/Risk.vue'), meta: { roles: ['super_admin'], title: '跨租户风控' } },
      { path: 'admin/reports', component: () => import('./views/admin/Reports.vue'), meta: { roles: ['super_admin'], title: '全局报表' } },
      { path: 'admin/audit-logs', component: () => import('./views/admin/AuditLogs.vue'), meta: { roles: ['super_admin'], title: '审计日志' } },
      { path: 'tenant/overview', component: () => import('./views/tenant/Overview.vue'), meta: { roles: ['tenant_leader'], title: '子端概览' } },
      { path: 'tenant/members', component: () => import('./views/tenant/Members.vue'), meta: { roles: ['tenant_leader'], title: '归属树' } },
      { path: 'tenant/accounts', component: () => import('./views/tenant/Accounts.vue'), meta: { roles: ['tenant_leader'], title: '交易账户' } },
      { path: 'tenant/settlements', component: () => import('./views/tenant/Settlements.vue'), meta: { roles: ['tenant_leader'], title: '结算接入' } },
      { path: 'tenant/ledger', component: () => import('./views/tenant/Ledger.vue'), meta: { roles: ['tenant_leader'], title: '结算台账' } },
      { path: 'tenant/payouts', component: () => import('./views/tenant/Payouts.vue'), meta: { roles: ['tenant_leader'], title: 'USDT 打款' } },
      { path: 'tenant/rules', component: () => import('./views/tenant/Rules.vue'), meta: { roles: ['tenant_leader'], title: '计酬参数' } },
      { path: 'member/ledger', component: () => import('./views/member/MyLedger.vue'), meta: { roles: ['promoter'], title: '我的账单' } },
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
  if (!auth.token) return '/login'
  if (to.path === '/') return homeFor(auth.role)
  if (to.meta.roles && !to.meta.roles.includes(auth.role)) return homeFor(auth.role)
  return true
})

export default router
