<template>
  <el-card>
    <div class="period-bar">
      <el-input v-model="period" placeholder="周期 YYYY-MM（留空看全部）" style="width: 220px" clearable />
      <el-button type="primary" @click="load">查询</el-button>
    </div>
    <h3>租户周期汇总</h3>
    <el-table :data="summaries" v-loading="loading" stripe>
      <el-table-column prop="tenant_code" label="租户" width="120" />
      <el-table-column prop="period" label="周期" width="100" />
      <el-table-column label="业绩费池"><template #default="{ row }">{{ fmt(row.pool_total) }}</template></el-table-column>
      <el-table-column label="级差"><template #default="{ row }">{{ fmt(row.grade_total) }}</template></el-table-column>
      <el-table-column label="匹配"><template #default="{ row }">{{ fmt(row.matching_total) }}</template></el-table-column>
      <el-table-column label="领导奖池"><template #default="{ row }">{{ fmt(row.leadership_total) }}</template></el-table-column>
      <el-table-column label="冲抵"><template #default="{ row }">{{ fmt(row.offset_total) }}</template></el-table-column>
      <el-table-column label="应付合计"><template #default="{ row }">{{ fmt(row.payable_total) }}</template></el-table-column>
      <el-table-column label="残差（归租户）"><template #default="{ row }">{{ fmt(row.residual_total) }}</template></el-table-column>
    </el-table>
    <h3 style="margin-top: 18px">成员月结单（全部租户）</h3>
    <el-table :data="statements" v-loading="loading" stripe>
      <el-table-column prop="tenant_code" label="租户" width="120" />
      <el-table-column prop="period" label="周期" width="100" />
      <el-table-column prop="username" label="成员" width="140" />
      <el-table-column label="级差"><template #default="{ row }">{{ fmt(row.grade_total) }}</template></el-table-column>
      <el-table-column label="匹配"><template #default="{ row }">{{ fmt(row.matching_total) }}</template></el-table-column>
      <el-table-column label="领导奖池"><template #default="{ row }">{{ fmt(row.leadership_total) }}</template></el-table-column>
      <el-table-column label="调整"><template #default="{ row }">{{ fmt(row.adjustment_total) }}</template></el-table-column>
      <el-table-column label="冲抵"><template #default="{ row }">{{ fmt(row.offset_total) }}</template></el-table-column>
      <el-table-column label="应付"><template #default="{ row }">{{ fmt(row.payable) }}</template></el-table-column>
      <el-table-column label="结转余额"><template #default="{ row }">{{ fmt(row.debt_balance) }}</template></el-table-column>
    </el-table>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmt } from '../../store'

const period = ref('')
const summaries = ref([])
const statements = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const q = period.value ? `?period=${encodeURIComponent(period.value)}` : ''
    summaries.value = (await api.get(`/platform/ledger${q}`)).data
    statements.value = (await api.get(`/platform/statements${q}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
