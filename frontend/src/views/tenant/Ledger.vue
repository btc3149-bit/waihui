<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">结算台账</h1>
        <p class="page-desc">月结单是每个成员每期的应付结果，佣金明细是这笔金额的来源账。周期留空看全部。</p>
      </div>
    </header>

    <div class="period-bar">
      <span class="filter-label">周期</span>
      <el-input v-model="period" placeholder="YYYY-MM（留空看全部）" style="width: 200px" clearable />
      <el-button type="primary" @click="load">
        <span class="btn-icon"><AppIcon name="search" :size="15" /><span>查询</span></span>
      </el-button>
    </div>

    <div class="stat-grid">
      <StatTile label="月结单" :value="statements.length" :hint="period ? `周期 ${period}` : '全部周期'" :loading="loading" />
      <StatTile label="佣金明细" :value="entries.length" hint="当前筛选范围" :loading="loading" />
      <StatTile label="待打款" :value="pendingCount" tone="warn" hint="状态 payable" :loading="loading" />
      <StatTile label="已打款" :value="paidCount" tone="brand" hint="状态 paid" :loading="loading" />
      <StatTile label="已没收" :value="forfeitedCount" tone="danger" hint="状态 forfeited" :loading="loading" />
    </div>

    <SectionCard title="台账明细" :desc="tab === 'statements' ? '按成员与周期汇总的应付结果' : '按受益人逐笔展开的计酬来源'">
      <el-tabs v-model="tab">
        <el-tab-pane label="月结单" name="statements">
          <div v-if="statements.length || loading" class="table-wrap">
            <el-table :data="statements" v-loading="loading" stripe>
              <el-table-column prop="period" label="周期" width="100" class-name="num" />
              <el-table-column prop="username" label="成员" width="130" />
              <el-table-column label="级差" align="right" min-width="110">
                <template #default="{ row }"><span class="num">{{ fmt(row.grade_total) }}</span></template>
              </el-table-column>
              <el-table-column label="匹配" align="right" min-width="110">
                <template #default="{ row }"><span class="num">{{ fmt(row.matching_total) }}</span></template>
              </el-table-column>
              <el-table-column label="领导奖池" align="right" min-width="110">
                <template #default="{ row }"><span class="num">{{ fmt(row.leadership_total) }}</span></template>
              </el-table-column>
              <el-table-column label="调整" align="right" min-width="100">
                <template #default="{ row }"><span class="num">{{ fmt(row.adjustment_total) }}</span></template>
              </el-table-column>
              <el-table-column label="冲抵" align="right" min-width="100">
                <template #default="{ row }"><span class="num">{{ fmt(row.offset_total) }}</span></template>
              </el-table-column>
              <el-table-column label="应付" align="right" min-width="120">
                <template #default="{ row }"><span class="num is-payable">{{ fmt(row.payable) }}</span></template>
              </el-table-column>
              <el-table-column label="结转余额" align="right" min-width="120">
                <template #default="{ row }"><span class="num">{{ fmt(row.debt_balance) }}</span></template>
              </el-table-column>
            </el-table>
          </div>
          <EmptyState
            v-else
            title="还没有月结单"
            desc="月结单在「结算接入」计算本期佣金后生成。先导入结算单并计算，再回来核对。"
          >
            <el-button type="primary" @click="$router.push('/tenant/settlements')">
              <span class="btn-icon"><AppIcon name="plug" :size="15" /><span>前往结算接入</span></span>
            </el-button>
          </EmptyState>
        </el-tab-pane>

        <el-tab-pane label="佣金明细" name="entries">
          <div v-if="entries.length || loading" class="table-wrap">
            <el-table :data="entries" v-loading="loading" stripe size="small">
              <el-table-column prop="period" label="周期" width="100" class-name="num" />
              <el-table-column prop="broker" label="券商" width="120" />
              <el-table-column label="类型" width="110">
                <template #default="{ row }">
                  <span class="chip" :class="kindClass(row.kind)">{{ kindLabel(row.kind) }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="beneficiary_username" label="受益人" width="130" />
              <el-table-column prop="generation" label="代数" width="70" class-name="num" />
              <el-table-column label="基数" align="right" min-width="120">
                <template #default="{ row }"><span class="num">{{ fmt(row.base_amount) }}</span></template>
              </el-table-column>
              <el-table-column label="比例" align="right" width="100">
                <template #default="{ row }">
                  <span class="num">{{ row.rate ? (Number(row.rate) * 100).toFixed(2) + '%' : '—' }}</span>
                </template>
              </el-table-column>
              <el-table-column label="金额" align="right" min-width="120">
                <template #default="{ row }"><span class="num is-amount">{{ fmt(row.amount) }}</span></template>
              </el-table-column>
              <el-table-column label="状态" width="100">
                <template #default="{ row }">
                  <span class="chip" :class="statusClass(row.status)">{{ statusLabel(row.status) }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
          <EmptyState
            v-else
            title="还没有佣金明细"
            desc="佣金明细随「计算本期佣金」一起生成；若已计算过，换一个周期或清空周期看全部。"
          />
        </el-tab-pane>
      </el-tabs>
    </SectionCard>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmt } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref('')
const tab = ref('statements')
const statements = ref([])
const entries = ref([])
const loading = ref(false)

const countBy = (status) => computed(() => entries.value.filter((e) => e.status === status).length)
const pendingCount = countBy('payable')
const paidCount = countBy('paid')
const forfeitedCount = countBy('forfeited')

function kindLabel(k) {
  return { grade: '级差', matching: '匹配奖', leadership: '领导奖池', adjustment: '调整' }[k] || k
}
function kindClass(k) {
  return { grade: 'is-brand', matching: 'is-info', leadership: 'is-gold', adjustment: 'is-warn' }[k] || ''
}
function statusLabel(s) {
  return { payable: '待打款', paid: '已打款', forfeited: '已没收', applied: '已冲抵' }[s] || s
}
function statusClass(s) {
  return { payable: 'is-warn', paid: 'is-ok', forfeited: 'is-danger', applied: 'is-info' }[s] || ''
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

<style scoped>
.filter-label {
  font-size: var(--fs-sm);
  color: var(--text-3);
}

.btn-icon {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.is-payable {
  color: var(--gold-600);
  font-weight: 600;
}

.is-amount {
  font-weight: 600;
}
</style>
