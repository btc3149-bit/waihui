<template>
  <el-card>
    <div class="period-bar">
      <el-input v-model="tenantId" placeholder="租户ID（留空 = 全部）" style="width: 160px" />
      <el-input v-model="action" placeholder="动作前缀，如 payout / tenant / risk" style="width: 240px" />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
    </div>
    <el-table :data="rows" v-loading="loading" stripe size="small">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column label="时间" width="160"><template #default="{ row }">{{ fmtTime(row.created_at) }}</template></el-table-column>
      <el-table-column prop="tenant_id" label="租户ID" width="80" />
      <el-table-column prop="actor_username" label="操作人" width="110" />
      <el-table-column prop="action" label="动作" width="220" />
      <el-table-column prop="detail" label="详情" />
    </el-table>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'

const tenantId = ref('')
const action = ref('')
const rows = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const q = new URLSearchParams()
    if (tenantId.value) q.set('tenant_id', tenantId.value)
    if (action.value) q.set('action', action.value)
    q.set('limit', '300')
    rows.value = (await api.get(`/platform/audit-logs?${q.toString()}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
