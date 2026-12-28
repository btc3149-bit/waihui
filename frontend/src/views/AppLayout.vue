<template>
  <el-container class="layout">
    <el-aside width="200px" class="aside">
      <div class="brand">外汇会员系统</div>
      <el-menu
        :default-active="route.path"
        router
        background-color="#1f2d3d"
        text-color="#c0c4cc"
        active-text-color="#ffd04b"
      >
        <el-menu-item v-for="m in menus" :key="m.path" :index="m.path">{{ m.label }}</el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="title">{{ route.meta.title || '' }}</span>
        <span>
          <el-tag size="small" type="info">{{ roleLabel }}</el-tag>
          <span class="who">{{ auth.displayName }}</span>
          <el-button size="small" @click="logout">退出</el-button>
        </span>
      </el-header>
      <el-main><router-view /></el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { auth, clearAuth } from '../store'

const route = useRoute()
const router = useRouter()

const MENUS = {
  super_admin: [
    { path: '/admin/tenants', label: '租户管理' },
    { path: '/admin/ledger', label: '全局台账' },
    { path: '/admin/settlements', label: '平台结算' },
    { path: '/admin/rules', label: '平台参数模板' },
    { path: '/admin/risk', label: '跨租户风控' },
    { path: '/admin/reports', label: '全局报表' },
    { path: '/admin/audit-logs', label: '审计日志' },
  ],
  tenant_leader: [
    { path: '/tenant/overview', label: '子端概览' },
    { path: '/tenant/members', label: '归属树' },
    { path: '/tenant/accounts', label: '交易账户' },
    { path: '/tenant/settlements', label: '结算接入' },
    { path: '/tenant/ledger', label: '结算台账' },
    { path: '/tenant/payouts', label: 'USDT 打款' },
    { path: '/tenant/rules', label: '计酬参数' },
  ],
  promoter: [
    { path: '/member/ledger', label: '我的账单' },
    { path: '/member/team', label: '我的团队' },
    { path: '/member/address', label: '收款地址' },
    { path: '/member/accounts', label: '我的账户' },
  ],
}
const ROLE = { super_admin: '平台超管', tenant_leader: '团队长', promoter: '推广员' }
const menus = computed(() => MENUS[auth.role] || [])
const roleLabel = computed(() => ROLE[auth.role] || auth.role)

function logout() {
  clearAuth()
  router.push('/login')
}
</script>
