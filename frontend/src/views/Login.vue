<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2>外汇会员系统</h2>
      <p class="sub">EA 盈利分成 · 团队计酬 SaaS</p>
      <el-form :model="form" label-position="top" @submit.prevent="submit">
        <el-form-item label="账号">
          <el-input v-model="form.username" placeholder="用户名" autocomplete="username" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" type="password" show-password placeholder="密码" autocomplete="current-password" @keyup.enter="submit" />
        </el-form-item>
        <el-button type="primary" :loading="loading" style="width: 100%" @click="submit">登录</el-button>
      </el-form>
      <p class="muted" style="margin-top: 12px">超管 = 平台总端 ｜ 团队长 = 子端 ｜ 推广员/客户 = 成员端</p>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { doLogin, homeFor } from '../store'
import { errMsg } from '../api'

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
