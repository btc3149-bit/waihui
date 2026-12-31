<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">我的账单</h1>
        <p class="page-desc">按月查看月结单与佣金明细；周期留空可查看全部历史。</p>
      </div>
    </div>

    <div class="period-bar">
      <span class="muted">周期</span>
      <el-input
        v-model="period"
        placeholder="YYYY-MM（留空看全部）"
        style="width: 200px"
        clearable
        @keyup.enter="load"
      />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
    </div>

    <div class="stat-grid">
      <StatTile
        v-for="t in tiles"
        :key="t.label"
        :label="t.label"
        :value="t.value"
        :hint="t.hint"
        :tone="t.tone"
        :loading="loading"
      />
    </div>

    <SectionCard title="我的月结单" desc="每个周期一张月结单，按周期倒序">
      <div class="table-wrap">
        <el-table :data="statements" v-loading="loading" stripe>
          <el-table-column prop="period" label="周期" width="100">
            <template #default="{ row }"><span class="num">{{ row.period }}</span></template>
          </el-table-column>
          <el-table-column label="级差" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.grade_total) }}</span></template>
          </el-table-column>
          <el-table-column label="匹配" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.matching_total) }}</span></template>
          </el-table-column>
          <el-table-column label="领导奖池" min-width="120" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.leadership_total) }}</span></template>
          </el-table-column>
          <el-table-column label="调整" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.adjustment_total) }}</span></template>
          </el-table-column>
          <el-table-column label="冲抵" min-width="110" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.offset_total) }}</span></template>
          </el-table-column>
          <el-table-column label="应付" min-width="120" align="right">
            <template #default="{ row }">
              <span class="num payable">{{ fmt(row.payable) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="结转余额" min-width="120" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.debt_balance) }}</span></template>
          </el-table-column>
          <template #empty>
            <EmptyState
              v-if="!loading"
              title="该周期没有月结单"
              desc="周期按 YYYY-MM 填写可精确查询，留空则展示全部历史周期。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <SectionCard title="我的佣金明细" desc="级差 / 匹配奖 / 领导奖池 / 调整 逐笔记录">
      <div class="table-wrap">
        <el-table :data="entries" v-loading="loading" size="small" stripe>
          <el-table-column prop="period" label="周期" width="100">
            <template #default="{ row }"><span class="num">{{ row.period }}</span></template>
          </el-table-column>
          <el-table-column label="类型" width="110">
            <template #default="{ row }">
              <span class="chip" :class="kindChip(row.kind)">{{ kindLabel(row.kind) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="broker" label="券商" min-width="110" />
          <el-table-column prop="generation" label="代数" width="80" align="right">
            <template #default="{ row }"><span class="num">{{ row.generation }}</span></template>
          </el-table-column>
          <el-table-column label="金额" min-width="130" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.amount) }}</span></template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <span class="chip" :class="statusChip(row.status)">{{ statusLabel(row.status) }}</span>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState
              v-if="!loading"
              title="该周期没有佣金明细"
              desc="月结单生成后，级差、匹配奖、领导奖池等逐笔明细会显示在这里。"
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
import { fmt } from '../../store'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref('')
const statements = ref([])
const entries = ref([])
const loading = ref(true)

function kindLabel(k) {
  return { grade: '级差', matching: '匹配奖', leadership: '领导奖池', adjustment: '调整' }[k] || k
}
function statusLabel(s) {
  return { payable: '待打款', paid: '已打款', forfeited: '已没收', applied: '已冲抵' }[s] || s
}
function kindChip(k) {
  return { matching: 'is-brand', leadership: 'is-gold', adjustment: 'is-info' }[k] || ''
}
function statusChip(s) {
  return { payable: 'is-warn', paid: 'is-ok', forfeited: 'is-danger', applied: 'is-info' }[s] || ''
}

// —— 展示用金额合计：按字符串定点加法（8 位小数），避免大额走 Number 丢精度 ——
const SCALE = 8
function toScaled(v) {
  const str = String(v ?? '').trim()
  if (!/^-?\d+(\.\d+)?$/.test(str)) return null
  const neg = str.startsWith('-')
  const body = neg ? str.slice(1) : str
  const [intPart, decRaw = ''] = body.split('.')
  const dec = (decRaw + '00000000').slice(0, SCALE)
  const n = BigInt(intPart + dec)
  return neg ? -n : n
}
function fromScaled(n) {
  const zero = BigInt(0)
  const neg = n < zero
  const abs = (neg ? -n : n).toString().padStart(SCALE + 1, '0')
  const intPart = abs.slice(0, abs.length - SCALE)
  const decPart = abs.slice(abs.length - SCALE).replace(/0+$/, '')
  return (neg ? '-' : '') + intPart + (decPart ? '.' + decPart : '')
}
function sumDec(list, pick, pred) {
  let total = BigInt(0)
  let hit = 0
  for (const it of list || []) {
    if (pred && !pred(it)) continue
    const n = toScaled(pick(it))
    if (n === null) continue
    total += n
    hit += 1
  }
  return hit ? fromScaled(total) : null
}

const tiles = computed(() => {
  const st = statements.value
  const en = entries.value
  const countBy = (status) => en.filter((e) => e.status === status).length
  return [
    {
      label: '月结应付合计',
      value: fmt(sumDec(st, (r) => r.payable)),
      hint: `共 ${st.length} 张月结单`,
      tone: 'gold',
    },
    {
      label: '待打款佣金',
      value: fmt(sumDec(en, (e) => e.amount, (e) => e.status === 'payable')),
      hint: `${countBy('payable')} 笔待打款`,
      tone: 'warn',
    },
    {
      label: '已打款佣金',
      value: fmt(sumDec(en, (e) => e.amount, (e) => e.status === 'paid')),
      hint: `${countBy('paid')} 笔已打款`,
      tone: 'brand',
    },
    {
      label: '已冲抵佣金',
      value: fmt(sumDec(en, (e) => e.amount, (e) => e.status === 'applied')),
      hint: `${countBy('applied')} 笔已冲抵`,
      tone: '',
    },
  ]
})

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
.payable {
  color: var(--gold-600);
  font-weight: 600;
}
</style>
