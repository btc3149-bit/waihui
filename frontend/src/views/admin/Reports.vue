<template>
  <el-card>
    <div class="period-bar">
      <el-input v-model="period" placeholder="周期 YYYY-MM（留空 = 全部）" style="width: 210px" />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
    </div>
    <h4>规模</h4>
    <el-descriptions :column="4" border size="small">
      <el-descriptions-item label="租户（启用/总数）">{{ d.tenants.active }} / {{ d.tenants.total }}</el-descriptions-item>
      <el-descriptions-item label="推广节点">{{ d.nodes }}</el-descriptions-item>
      <el-descriptions-item label="推广员">{{ d.members }}</el-descriptions-item>
      <el-descriptions-item label="未处理风险旗标">{{ d.risk.open_flags }}（疑似同源节点 {{ d.risk.suspect_nodes }}）</el-descriptions-item>
    </el-descriptions>

    <h4 style="margin-top: 16px">周期资金</h4>
    <el-descriptions :column="4" border size="small">
      <el-descriptions-item label="业绩费池">{{ fmt(d.funds.pool_total) }}</el-descriptions-item>
      <el-descriptions-item label="级差">{{ fmt(d.funds.grade_total) }}</el-descriptions-item>
      <el-descriptions-item label="匹配">{{ fmt(d.funds.matching_total) }}</el-descriptions-item>
      <el-descriptions-item label="领导奖池">{{ fmt(d.funds.leadership_total) }}</el-descriptions-item>
      <el-descriptions-item label="应付合计">{{ fmt(d.funds.payable_total) }}</el-descriptions-item>
      <el-descriptions-item label="残差（归租户）">{{ fmt(d.funds.residual_total) }}</el-descriptions-item>
      <el-descriptions-item label="没收（归平台）">{{ fmt(d.funds.forfeited_total) }}</el-descriptions-item>
    </el-descriptions>

    <h4 style="margin-top: 16px">平台结算（20%）</h4>
    <el-descriptions :column="4" border size="small">
      <el-descriptions-item label="客户利润合计">{{ fmt(d.platform.customer_profit) }}</el-descriptions-item>
      <el-descriptions-item label="平台收入">{{ fmt(d.platform.platform_share) }}</el-descriptions-item>
      <el-descriptions-item label="团队计酬池">{{ fmt(d.platform.tenant_pool) }}</el-descriptions-item>
      <el-descriptions-item label="结算状态">
        待处理 {{ d.platform.by_status.pending }} / 已对账 {{ d.platform.by_status.reconciled }} / 已结算 {{ d.platform.by_status.paid }}
      </el-descriptions-item>
    </el-descriptions>

    <h4 style="margin-top: 16px">USDT 打款</h4>
    <el-descriptions :column="3" border size="small">
      <el-descriptions-item label="批次（草稿/已执行/已取消）">
        {{ d.payouts.batches }}（{{ d.payouts.by_status.draft || 0 }} / {{ d.payouts.by_status.executed || 0 }} / {{ d.payouts.by_status.cancelled || 0 }}）
      </el-descriptions-item>
      <el-descriptions-item label="已打款笔数">{{ d.payouts.paid_items }}</el-descriptions-item>
      <el-descriptions-item label="已打款金额">{{ fmt(d.payouts.paid_amount) }}</el-descriptions-item>
    </el-descriptions>

    <h4 style="margin-top: 16px">租户用量（计费留位）</h4>
    <el-table :data="usage" size="small" stripe>
      <el-table-column prop="tenant_code" label="租户" width="160" />
      <el-table-column label="套餐" width="110">
        <template #default="{ row }">{{ planLabel(row.billing_plan) }}</template>
      </el-table-column>
      <el-table-column label="推广员（已用 / 配额）">
        <template #default="{ row }">{{ row.members.used }} / {{ row.members.quota }}</template>
      </el-table-column>
      <el-table-column label="节点（已用 / 配额）">
        <template #default="{ row }">{{ row.nodes.used }} / {{ row.nodes.quota }}</template>
      </el-table-column>
    </el-table>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmt, planLabel } from '../../store'

const period = ref('')
const loading = ref(false)
const usage = ref([])
const d = ref({
  tenants: { total: 0, active: 0 },
  nodes: 0,
  members: 0,
  funds: { pool_total: '0', grade_total: '0', matching_total: '0', leadership_total: '0', payable_total: '0', residual_total: '0', forfeited_total: '0' },
  platform: { customer_profit: '0', platform_share: '0', tenant_pool: '0', by_status: { pending: 0, reconciled: 0, paid: 0 } },
  payouts: { batches: 0, by_status: {}, paid_items: 0, paid_amount: '0' },
  risk: { open_flags: 0, suspect_nodes: 0 },
})

async function load() {
  loading.value = true
  try {
    const q = period.value ? `?period=${encodeURIComponent(period.value)}` : ''
    d.value = (await api.get(`/platform/reports/overview${q}`)).data
    usage.value = (await api.get('/platform/usage')).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
