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
          <el-button size="small" @click="openPwd">修改密码</el-button>
          <el-button size="small" @click="logout">退出</el-button>
        </span>
      </el-header>
      <el-main><router-view /></el-main>
    </el-container>

    <el-dialog v-model="pwdDlg" title="修改密码" width="420px">
      <el-form :model="pwdForm" label-width="100px">
        <el-form-item label="原密码"><el-input v-model="pwdForm.old_password" show-password /></el-form-item>
        <el-form-item label="新密码"><el-input v-model="pwdForm.new_password" show-password placeholder="至少 8 位，含字母与数字" /></el-form-item>
        <el-form-item label="确认新密码"><el-input v-model="pwdForm.confirm" show-password /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pwdDlg = false">取消</el-button>
        <el-button type="primary" :loading="pwdSaving" @click="submitPwd">保存</el-button>
      </template>
    </el-dialog>
  </el-container>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { auth, clearAuth } from '../store'
import { passwordError } from '../password'

const route = useRoute()
const router = useRouter()

const MENUS = {
  super_admin: [
    { path: '/admin/tenants', label: '租户管理' },
    { path: '/admin/catalog', label: '接入管理' },
    { path: '/admin/signals', label: '信号源管理' },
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
    { path: '/member/team', label: '我的团队' },
    { path: '/member/address', label: '收款地址' },
    { path: '/member/accounts', label: '我的账户' },
  ],
}
const ROLE = { super_admin: '平台超管', tenant_leader: '团队长', promoter: '推广员' }
const menus = computed(() => MENUS[auth.role] || [])
const roleLabel = computed(() => ROLE[auth.role] || auth.role)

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
