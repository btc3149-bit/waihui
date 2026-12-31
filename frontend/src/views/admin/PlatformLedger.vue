<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">全局台账</h1>
        <p class="page-desc">跨租户的周期资金汇总与成员月结单明细。周期留空可查看全部历史。</p>
      </div>
    </div>

    <div class="period-bar">
      <el-input
        v-model="period"
        placeholder="周期 YYYY-MM（留空看全部）"
        clearable
        style="width: 240px"
        @keyup.enter="load"
      />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
      <span class="muted">汇总行在上、成员明细在下；同一周期两表口径一致。</span>
    </div>

    <SectionCard title="租户周期汇总" desc="按租户 + 周期聚合的资金拆分">
      <div class="table-wrap">
        <el-table :data="summaries" v-loading="loading">
          <el-table-column label="租户 / 周期" min-width="170">
            <template #default="{ row }">
              <div class="two-line">
                <span class="mono-code">{{ row.tenant_code }}</span>
                <span class="chip">{{ row.period }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="业绩费池" min-width="130" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.pool_total) }}</span></template>
          </el-table-column>
          <el-table-column label="级差" min-width="120" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.grade_total) }}</span></template>
          </el-table-column>
          <el-table-column label="匹配" min-width="120" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.matching_total) }}</span></template>
          </el-table-column>
          <el-table-column label="领导奖池" min-width="120" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.leadership_total) }}</span></template>
          </el-table-column>
          <el-table-column label="冲抵" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.offset_total) }}</span></template>
          </el-table-column>
          <el-table-column label="应付合计" min-width="130" align="right">
            <template #default="{ row }"><span class="num is-strong">{{ fmt(row.payable_total) }}</span></template>
          </el-table-column>
          <el-table-column label="残差（归租户）" min-width="130" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.residual_total) }}</span></template>
          </el-table-column>
          <template #empty>
            <EmptyState
              title="暂无周期汇总"
              desc="还没有该周期的数据。先在「平台结算」执行月结，或清空周期查看全部历史。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <SectionCard title="成员月结单（全部租户）" desc="逐成员应付、调整与结转余额">
      <div class="table-wrap">
        <el-table :data="statements" v-loading="loading">
          <el-table-column label="租户 / 周期" min-width="170">
            <template #default="{ row }">
              <div class="two-line">
                <span class="mono-code">{{ row.tenant_code }}</span>
                <span class="chip">{{ row.period }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="username" label="成员" min-width="140">
            <template #default="{ row }">
              <span class="entity">{{ row.username }}</span>
            </template>
          </el-table-column>
          <el-table-column label="级差" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.grade_total) }}</span></template>
          </el-table-column>
          <el-table-column label="匹配" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.matching_total) }}</span></template>
          </el-table-column>
          <el-table-column label="领导奖池" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.leadership_total) }}</span></template>
          </el-table-column>
          <el-table-column label="调整" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.adjustment_total) }}</span></template>
          </el-table-column>
          <el-table-column label="冲抵" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.offset_total) }}</span></template>
          </el-table-column>
          <el-table-column label="应付" min-width="130" align="right">
            <template #default="{ row }"><span class="num is-strong">{{ fmt(row.payable) }}</span></template>
          </el-table-column>
          <el-table-column label="结转余额" min-width="130" align="right">
            <template #default="{ row }">
              <span class="num" :class="{ 'is-neg': isNeg(row.debt_balance) }">{{ fmt(row.debt_balance) }}</span>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState
              title="暂无成员月结单"
              desc="月结执行后才会生成成员月结单。到「平台结算」按周期执行月结，再回到本页查看。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmt } from '../../store'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref('')
const summaries = ref([])
const statements = ref([])
const loading = ref(false)

// 仅用于展示：判断余额是否为负（用字符串判断，避免大额 Decimal 走 Number 丢精度）
function isNeg(v) {
  return typeof v === 'string' && v.trim().startsWith('-')
}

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

<style scoped>
.two-line {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--sp-1);
  min-width: 0;
}

.mono-code {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  color: var(--text-1);
  letter-spacing: -0.01em;
}

.entity {
  color: var(--text-1);
  font-weight: 500;
}

.num {
  white-space: nowrap;
}

.num.is-strong {
  font-weight: 600;
  color: var(--text-1);
}

.num.is-neg {
  color: var(--danger);
  font-weight: 600;
}

@media (max-width: 768px) {
  .period-bar > .el-input {
    width: 100% !important;
  }
}
</style>
