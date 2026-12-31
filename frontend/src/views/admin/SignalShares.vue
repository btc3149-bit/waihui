<template>
  <div class="page">
    <header class="page-head">
      <div class="page-heading">
        <h1 class="page-title">信号源分成</h1>
        <p class="page-desc">
          平台 20% 服务费中单列给信号源的分成 · 比例在「信号源管理」里按信号源配置 · 线下结算，不影响团队计酬池与 99% 封顶。
        </p>
      </div>
      <div class="page-actions">
        <el-button type="primary" :loading="generating" @click="generate">
          <AppIcon name="refresh" :size="16" />
          <span class="btn-label">生成 / 刷新分成</span>
        </el-button>
      </div>
    </header>

    <div class="period-bar">
      <span class="filter-label">周期</span>
      <el-input v-model="period" placeholder="YYYY-MM" style="width: 130px" @keyup.enter="load" />
      <el-select v-model="status" clearable placeholder="全部状态" style="width: 140px">
        <el-option label="已计提" value="accrued" />
        <el-option label="已线下结算" value="settled" />
      </el-select>
      <el-button :loading="loading" @click="load">查询</el-button>
      <span class="muted bar-hint">已线下结算的行不会被「生成 / 刷新分成」覆盖。</span>
    </div>

    <div class="stat-grid">
      <StatTile label="记录数" :value="rows.length" :loading="loading" />
      <StatTile label="客户利润合计" :value="fmt(totals.profit)" :loading="loading" />
      <StatTile label="平台服务费（20%）" :value="fmt(totals.fee)" :loading="loading" />
      <StatTile label="信号源分成合计" :value="fmt(totals.share)" tone="gold" :loading="loading" />
      <StatTile label="平台留存合计" :value="fmt(totals.retained)" :loading="loading" />
    </div>

    <div class="table-wrap">
      <el-table :data="rows" v-loading="loading" stripe size="small">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="expand-wrap">
              <el-table :data="row.details" size="small" class="sub-table">
                <el-table-column prop="tenant_code" label="租户编码" width="140" />
                <el-table-column prop="tenant_id" label="租户 ID" width="88" />
                <el-table-column label="客户利润" align="right">
                  <template #default="{ row: d }"><span class="num">{{ fmt(d.customer_profit) }}</span></template>
                </el-table-column>
                <el-table-column label="平台服务费（20%）" align="right">
                  <template #default="{ row: d }"><span class="num">{{ fmt(d.platform_fee) }}</span></template>
                </el-table-column>
                <el-table-column label="信号源分成" align="right">
                  <template #default="{ row: d }"><span class="num">{{ fmt(d.share_amount) }}</span></template>
                </el-table-column>
                <template #empty>
                  <span class="muted">该记录没有分摊明细</span>
                </template>
              </el-table>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="period" label="周期" width="90">
          <template #default="{ row }"><span class="num">{{ row.period }}</span></template>
        </el-table-column>
        <el-table-column label="信号源" min-width="150">
          <template #default="{ row }">
            <div class="sig-name">{{ row.signal_name }}</div>
            <div class="muted num sig-code">{{ row.signal_code }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="broker_name" label="券商" width="120" />
        <el-table-column prop="master_account" label="master 账户" width="130">
          <template #default="{ row }"><span class="num">{{ row.master_account }}</span></template>
        </el-table-column>
        <el-table-column label="客户利润" min-width="110" align="right">
          <template #default="{ row }"><span class="num">{{ fmt(row.customer_profit) }}</span></template>
        </el-table-column>
        <el-table-column label="平台服务费（20%）" min-width="136" align="right">
          <template #default="{ row }"><span class="num">{{ fmt(row.platform_fee) }}</span></template>
        </el-table-column>
        <el-table-column label="分成比例" width="92" align="right">
          <template #default="{ row }"><span class="num">{{ fmt(row.share_pct) }}%</span></template>
        </el-table-column>
        <el-table-column label="信号源分成" min-width="116" align="right">
          <template #default="{ row }"><span class="num up">{{ fmt(row.share_amount) }}</span></template>
        </el-table-column>
        <el-table-column label="平台留存" min-width="110" align="right">
          <template #default="{ row }"><span class="num">{{ fmt(row.platform_retained) }}</span></template>
        </el-table-column>
        <el-table-column label="状态" width="112">
          <template #default="{ row }">
            <span class="chip" :class="row.status === 'settled' ? 'is-ok' : 'is-warn'">
              {{ row.status === 'settled' ? '已线下结算' : '已计提' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="结算信息" min-width="170">
          <template #default="{ row }">
            <template v-if="row.status === 'settled'">
              <div class="muted num">{{ fmtTime(row.settled_at) }}</div>
              <div v-if="row.settled_note" class="settle-note">{{ row.settled_note }}</div>
            </template>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="126" fixed="right">
          <template #default="{ row }">
            <div class="ops">
              <el-button v-if="row.status !== 'settled'" size="small" link type="success" @click="openSettle(row)">
                标记已结算
              </el-button>
              <el-button v-else size="small" link type="warning" @click="unsettle(row)">恢复未结算</el-button>
            </div>
          </template>
        </el-table-column>

        <template #empty>
          <EmptyState
            title="该周期还没有信号源分成记录"
            desc="先到「信号源管理」给信号源配好分成比例（> 0）与 PAMM 链接，再回来点「生成 / 刷新分成」。"
          >
            <el-button @click="load">重新查询</el-button>
          </EmptyState>
        </template>
      </el-table>
    </div>

    <el-dialog v-model="dlg" title="标记线下已结算" width="480px">
      <el-form label-position="top">
        <div class="settle-grid">
          <el-form-item label="信号源">
            <div class="settle-val">
              {{ cur ? `${cur.signal_name}（${cur.signal_code}）· ${cur.period}` : '' }}
            </div>
          </el-form-item>
          <el-form-item label="分成金额">
            <div class="settle-val num up">{{ cur ? fmt(cur.share_amount) : '' }}</div>
          </el-form-item>
        </div>
        <el-form-item label="结算备注">
          <el-input v-model="note" maxlength="200" placeholder="如：线下 USDT 转账，交易哈希/凭证号…" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="confirmSettle">确认已结算</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt, fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref(currentPeriod())
const status = ref('')
const rows = ref([])
const loading = ref(false)
const generating = ref(false)
const saving = ref(false)
const dlg = ref(false)
const note = ref('')
const cur = ref(null)

// 定点（8 位小数）字符串加法：用 BigInt 累加，避免浮点误差（后端账本金额是 NUMERIC(20,8) 字符串）
const SCALE = 8
function toUnits(v) {
  const s = String(v ?? '0').trim()
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(s)
  if (!m) return 0n
  const frac = (m[3] || '').padEnd(SCALE, '0').slice(0, SCALE)
  const units = BigInt(m[2] + frac)
  return m[1] === '-' ? -units : units
}
function fromUnits(u) {
  const neg = u < 0n
  const s = (neg ? -u : u).toString().padStart(SCALE + 1, '0')
  const intPart = s.slice(0, -SCALE)
  const frac = s.slice(-SCALE).replace(/0+$/, '')
  return (neg ? '-' : '') + intPart + (frac ? '.' + frac : '')
}

const totals = computed(() => {
  let profit = 0n, fee = 0n, share = 0n, retained = 0n
  for (const r of rows.value) {
    profit += toUnits(r.customer_profit)
    fee += toUnits(r.platform_fee)
    share += toUnits(r.share_amount)
    retained += toUnits(r.platform_retained)
  }
  return { profit: fromUnits(profit), fee: fromUnits(fee), share: fromUnits(share), retained: fromUnits(retained) }
})

async function load() {
  loading.value = true
  try {
    const q = new URLSearchParams()
    if (period.value) q.set('period', period.value)
    if (status.value) q.set('status', status.value)
    rows.value = (await api.get(`/platform/signal-shares?${q.toString()}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function generate() {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(period.value || '')) {
    ElMessage.warning('请填写周期 YYYY-MM')
    return
  }
  generating.value = true
  try {
    const r = await api.post('/platform/signal-shares/generate', { period: period.value })
    if (r.data.length) ElMessage.success(`已生成/刷新 ${r.data.length} 条信号源分成（已结算的跳过不改）`)
    else ElMessage.warning('该周期没有可生成的信号源分成（需信号源已上架、分成比例 > 0、且有匹配的券商 + master 流水）')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    generating.value = false
  }
}

function openSettle(row) {
  cur.value = row
  note.value = ''
  dlg.value = true
}

async function confirmSettle() {
  saving.value = true
  try {
    await api.patch(`/platform/signal-shares/${cur.value.id}`, { status: 'settled', note: note.value })
    ElMessage.success('已标记为线下结算')
    dlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function unsettle(row) {
  try {
    await ElMessageBox.confirm(`恢复「${row.signal_name} · ${row.period}」为未结算？恢复后重新生成会按最新数据/比例刷新该行。`, '恢复未结算', { type: 'warning' })
  } catch (e) { return }
  try {
    await api.patch(`/platform/signal-shares/${row.id}`, { status: 'accrued' })
    ElMessage.success('已恢复为未结算')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

onMounted(load)
</script>

<style scoped>
.page-heading {
  min-width: 0;
}

.btn-label {
  margin-left: 6px;
}

.filter-label {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.bar-hint {
  white-space: nowrap;
}

.sig-name {
  font-weight: 600;
  color: var(--text-1);
  line-height: 1.35;
}

.sig-code {
  font-size: var(--fs-xs);
  line-height: 1.4;
}

.settle-note {
  margin-top: 2px;
  overflow-wrap: anywhere;
  color: var(--text-2);
}

.ops {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--sp-1);
}

.ops :deep(.el-button) {
  height: 22px;
  padding: 0 var(--sp-1);
}

.ops :deep(.el-button + .el-button) {
  margin-left: 0;
}

.expand-wrap {
  padding: var(--sp-2) var(--sp-3) var(--sp-3);
  background: var(--surface-2);
}

.sub-table {
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: transparent;
  --el-table-header-bg-color: transparent;
  --el-table-row-hover-bg-color: transparent;
  background: transparent;
}

.sub-table :deep(.el-table__inner-wrapper::before) {
  background-color: transparent;
}

.settle-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 var(--sp-3);
}

.settle-val {
  font-weight: 600;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

@media (max-width: 768px) {
  .bar-hint {
    white-space: normal;
  }
}

@media (max-width: 520px) {
  .settle-grid {
    grid-template-columns: 1fr;
  }
}
</style>
