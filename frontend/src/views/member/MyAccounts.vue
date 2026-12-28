<template>
  <el-card>
    <h3>我的交易账户</h3>
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="broker" label="券商" width="150" />
      <el-table-column prop="account_no" label="账户号" />
      <el-table-column prop="master_account" label="master 账户" />
    </el-table>
    <p class="muted" style="margin-top: 10px">账户由团队长统一挂载，如需新增请联系你的团队长。</p>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'

const rows = ref([])
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    rows.value = (await api.get('/accounts')).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
})
</script>
