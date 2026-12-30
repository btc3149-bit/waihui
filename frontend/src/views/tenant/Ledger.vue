<template>
  <el-card>
    <div class="period-bar">
      <span>周期</span>
      <el-input v-model="period" placeholder="YYYY-MM（留空看全部）" style="width: 200px" clearable />
      <el-button type="primary" @click="load">查询</el-button>
    </div>
    <el-tabs v-model="tab">
      <el-tab-pane label="月结单" name="statements">
        <el-table :data="statements" v-loading="loading" stripe>
          <el-table-column prop="period" label="周期" width="100" />
          <el-table-column prop="username" label="成员" width="130" />
          <el-table-column label="级差"><template #default="{ row }">{{ fmt(row.grade_total) }}</template></el-table-column>
          <el-table-column label="匹配"><template #default="{ row }">{{ fmt(row.matching_total) }}</template></el-table-column>
          <el-table-column label="领导奖池"><template #default="{ row }">{{ fmt(row.leadership_total) }}</template></el-table-column>
          <el-table-column label="调整"><template #default="{ row }">{{ fmt(row.adjustment_total) }}</template></el-table-column>
          <el-table-column label="冲抵"><template #default="{ row }">{{ fmt(row.offset_total) }}</template></el-table-column>
          <el-table-column label="应付"><template #default="{ row }">{{ fmt(row.payable) }}</template></el-table-column>
          <el-table-column label="结转余额"><template #default="{ row }">{{ fmt(row.debt_balance) }}</template></el-table-column>
        </el-table>
      </el-tab-pane>
      <el-tab-pane label="佣金明细" name="entries">
        <el-table :data="entries" v-loading="loading" stripe size="small">
          <el-table-column prop="period" label="周期" width="100" />
          <el-table-column prop="broker" label="券商" width="110" />
          <el-table-column label="类型" width="100">
            <template #default="{ row }">{{ kindLabel(row.kind) }}</template>
          </el-table-column>
          <el-table-column prop="beneficiary_username" label="受益人" width="130" />
          <el-table-column prop="generation" label="代数" width="70" />
          <el-table-column label="基数"><template #default="{ row }">{{ fmt(row.base_amount) }}</template></el-table-column>
          <el-table-column label="比例"><template #default="{ row }">{{ row.rate ? (Number(row.rate) * 100).toFixed(2) + '%' : '—' }}</template></el-table-column>
          <el-table-column label="金额"><template #default="{ row }">{{ fmt(row.amount) }}</template></el-table-column>
          <el-table-column label="状态" width="90">
            <template #default="{ row }">{{ statusLabel(row.status) }}</template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmt } from '../../store'

const period = ref('')
const tab = ref('statements')
const statements = ref([])
const entries = ref([])
const loading = ref(false)

function kindLabel(k) {
  return { grade: '级差', matching: '匹配奖', leadership: '领导奖池', adjustment: '调整' }[k] || k
}
function statusLabel(s) {
  return { payable: '待打款', paid: '已打款', forfeited: '已没收', applied: '已冲抵' }[s] || s
}

async function load() {
  loading.value = true
  try {
    const q = period.value ? `?period=${encodeURIComponent(period.value)}` : ''
    statements.value = (await api.get(`/ledger/statements${q}`)).data
    entries.value = (await api.get(`/ledger/entries${q}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
