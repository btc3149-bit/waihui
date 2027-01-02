<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">全局报表</h1>
        <p class="page-desc">平台维度的规模、周期资金、平台结算与 USDT 打款汇总。周期留空即查看累计。</p>
      </div>
    </div>

    <div class="period-bar">
      <el-input
        v-model="period"
        placeholder="周期 YYYY-MM（留空 = 全部）"
        clearable
        style="width: 240px"
        @keyup.enter="load"
      />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
      <span class="muted">金额按后端 Decimal 字符串格式化，不做二次取整。</span>
    </div>

    <SectionCard title="规模" desc="租户、推广网络与未处理风险旗标">
      <div class="stat-grid">
        <StatTile
          label="租户（启用 / 总数）"
          :value="`${d.tenants.active} / ${d.tenants.total}`"
          :loading="loading"
        />
        <StatTile label="推广节点" :value="d.nodes" :loading="loading" />
        <StatTile label="推广员" :value="d.members" :loading="loading" />
        <StatTile
          label="未处理风险旗标"
          :value="d.risk.open_flags"
          :tone="flagTone"
          :hint="`疑似同源节点 ${d.risk.suspect_nodes}`"
          :loading="loading"
        />
      </div>
    </SectionCard>

    <SectionCard title="周期资金" desc="业绩费池拆分与应付、残差、没收合计">
      <div class="stat-grid">
        <StatTile label="业绩费池" :value="fmt(d.funds.pool_total)" tone="gold" :loading="loading" />
        <StatTile label="级差" :value="fmt(d.funds.grade_total)" :loading="loading" />
        <StatTile label="匹配" :value="fmt(d.funds.matching_total)" :loading="loading" />
        <StatTile label="领导奖池" :value="fmt(d.funds.leadership_total)" :loading="loading" />
        <StatTile label="应付合计" :value="fmt(d.funds.payable_total)" tone="gold" :loading="loading" />
        <StatTile label="残差（归租户）" :value="fmt(d.funds.residual_total)" :loading="loading" />
        <StatTile label="没收（归平台）" :value="fmt(d.funds.forfeited_total)" tone="warn" :loading="loading" />
      </div>
    </SectionCard>

    <SectionCard title="平台结算（20%）" desc="客户利润按 20% 计提平台收入，其余为团队计酬池">
      <div class="stat-grid">
        <StatTile label="客户利润合计" :value="fmt(d.platform.customer_profit)" :loading="loading" />
        <StatTile label="平台收入" :value="fmt(d.platform.platform_share)" tone="gold" :loading="loading" />
        <StatTile label="团队计酬池" :value="fmt(d.platform.tenant_pool)" :loading="loading" />
        <StatTile
          label="结算单（待处理 / 已对账 / 已结算）"
          :value="settleCounts"
          :loading="loading"
        />
      </div>
    </SectionCard>

    <SectionCard title="USDT 打款" desc="打款批次与已执行打款金额">
      <div class="stat-grid">
        <StatTile
          label="批次"
          :value="d.payouts.batches"
          :hint="`草稿 ${statusOf('draft')} · 已执行 ${statusOf('executed')} · 已取消 ${statusOf('cancelled')}`"
          :loading="loading"
        />
        <StatTile label="已打款笔数" :value="d.payouts.paid_items" :loading="loading" />
        <StatTile label="已打款金额" :value="fmt(d.payouts.paid_amount)" tone="gold" :loading="loading" />
      </div>
    </SectionCard>

    <SectionCard
      title="信号转化漏斗（P2-1）"
      desc="广场曝光 → 详情访问 → 跟单点击 / 合作意向；按合作/非合作券商分组，比率分母为 0 时显示 0"
    >
      <div class="table-wrap">
        <el-table :data="funnelGroups" v-loading="loading" size="small" border>
          <el-table-column prop="label" label="分组" width="140" />
          <el-table-column label="广场曝光" width="100" align="right">
            <template #default="{ row }"><span class="num">{{ row.events.square_view }}</span></template>
          </el-table-column>
          <el-table-column label="详情访问" width="100" align="right">
            <template #default="{ row }"><span class="num">{{ row.events.detail_view }}</span></template>
          </el-table-column>
          <el-table-column label="跟单点击" width="100" align="right">
            <template #default="{ row }"><span class="num">{{ row.events.follow_click }}</span></template>
          </el-table-column>
          <el-table-column label="合作意向" width="100" align="right">
            <template #default="{ row }"><span class="num">{{ row.events.cooperation_contact }}</span></template>
          </el-table-column>
          <el-table-column label="曝光 → 详情" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ pct(row.rates.detail_view_per_square_view) }}</span></template>
          </el-table-column>
          <el-table-column label="详情 → 跟单" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ pct(row.rates.follow_click_per_detail_view) }}</span></template>
          </el-table-column>
          <el-table-column label="详情 → 合作意向" min-width="120" align="right">
            <template #default="{ row }"><span class="num">{{ pct(row.rates.cooperation_per_detail_view) }}</span></template>
          </el-table-column>
          <template #empty>
            <EmptyState title="暂无埋点数据" desc="信号广场与详情页被访问后会自动记录（超管浏览不计入）。" />
          </template>
        </el-table>
      </div>
      <p class="form-tip">
        口径：同会话同事件同信号当日幂等去重；super_admin 浏览不计入；period 留空 = 全部累计。
      </p>
    </SectionCard>

    <SectionCard title="租户用量（计费留位）" desc="各租户当前套餐与配额占用">
      <div class="table-wrap">
        <el-table :data="usage" v-loading="loading" size="small">
          <el-table-column prop="tenant_code" label="租户" min-width="160">
            <template #default="{ row }">
              <span class="mono-code">{{ row.tenant_code }}</span>
            </template>
          </el-table-column>
          <el-table-column label="套餐" width="120">
            <template #default="{ row }">
              <span class="chip">{{ planLabel(row.billing_plan) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="推广员（已用 / 配额）" min-width="180">
            <template #default="{ row }">
              <span class="num">{{ row.members.used }}</span>
              <span class="muted"> / {{ row.members.quota }}</span>
            </template>
          </el-table-column>
          <el-table-column label="节点（已用 / 配额）" min-width="180">
            <template #default="{ row }">
              <span class="num">{{ row.nodes.used }}</span>
              <span class="muted"> / {{ row.nodes.quota }}</span>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState
              title="暂无租户用量"
              desc="先到「租户管理」创建租户并配置配额，配额占用会在这里按租户汇总。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmt, planLabel } from '../../store'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref('')
const loading = ref(false)
const usage = ref([])
const funnel = ref(null)
const funnelGroups = computed(() => {
  const f = funnel.value
  if (!f) return []
  return [...(f.groups || []), f.totals].filter(Boolean)
})
const d = ref({
  tenants: { total: 0, active: 0 },
  nodes: 0,
  members: 0,
  funds: { pool_total: '0', grade_total: '0', matching_total: '0', leadership_total: '0', payable_total: '0', residual_total: '0', forfeited_total: '0' },
  platform: { customer_profit: '0', platform_share: '0', tenant_pool: '0', by_status: { pending: 0, reconciled: 0, paid: 0 } },
  payouts: { batches: 0, by_status: {}, paid_items: 0, paid_amount: '0' },
  risk: { open_flags: 0, suspect_nodes: 0 },
})

const flagTone = computed(() => (Number(d.value.risk.open_flags) > 0 ? 'danger' : ''))

const settleCounts = computed(() => {
  const s = d.value.platform.by_status || {}
  return `${s.pending || 0} / ${s.reconciled || 0} / ${s.paid || 0}`
})

function statusOf(key) {
  return (d.value.payouts.by_status || {})[key] || 0
}

function pct(v) {
  if (v === null || v === undefined) return '—'
  return `${(Number(v) * 100).toFixed(1)}%`
}

async function load() {
  loading.value = true
  try {
    const q = period.value ? `?period=${encodeURIComponent(period.value)}` : ''
    d.value = (await api.get(`/platform/reports/overview${q}`)).data
    usage.value = (await api.get('/platform/usage')).data
    funnel.value = (await api.get(`/platform/funnels${q}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.stat-grid {
  margin-bottom: 0;
}

.form-tip {
  margin-top: var(--sp-2);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}

.mono-code {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  color: var(--text-1);
  letter-spacing: -0.01em;
}

@media (max-width: 768px) {
  .period-bar > .el-input {
    width: 100% !important;
  }
}
</style>
