<template>
  <el-card>
    <div class="bar">
      <h3>信号源分成</h3>
      <span class="muted">平台 20% 服务费中单列给信号源的分成 · 比例在「信号源管理」里按信号源配置 · 线下结算，不影响团队计酬池与 99% 封顶</span>
    </div>

    <div class="period-bar">
      <span>周期</span>
      <el-input v-model="period" placeholder="YYYY-MM" style="width: 130px" />
      <el-select v-model="status" clearable placeholder="全部状态" style="width: 140px">
        <el-option label="已计提" value="accrued" />
        <el-option label="已线下结算" value="settled" />
      </el-select>
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
      <el-button type="success" :loading="generating" @click="generate">生成 / 刷新分成</el-button>
    </div>

    <el-row :gutter="12" style="margin-bottom: 12px">
      <el-col :xs="12" :sm="8" :md="4"><div class="sum-box"><div class="sum-label">记录数</div><div class="sum-val">{{ rows.length }}</div></div></el-col>
      <el-col :xs="12" :sm="8" :md="5"><div class="sum-box"><div class="sum-label">客户利润合计</div><div class="sum-val">{{ fmt(totals.profit) }}</div></div></el-col>
      <el-col :xs="12" :sm="8" :md="5"><div class="sum-box"><div class="sum-label">平台服务费（20%）</div><div class="sum-val">{{ fmt(totals.fee) }}</div></div></el-col>
      <el-col :xs="12" :sm="8" :md="5"><div class="sum-box"><div class="sum-label">信号源分成合计</div><div class="sum-val up">{{ fmt(totals.share) }}</div></div></el-col>
      <el-col :xs="12" :sm="8" :md="5"><div class="sum-box"><div class="sum-label">平台留存合计</div><div class="sum-val">{{ fmt(totals.retained) }}</div></div></el-col>
    </el-row>

    <el-table :data="rows" v-loading="loading" stripe size="small">
      <el-table-column type="expand">
        <template #default="{ row }">
          <div style="padding: 4px 16px">
            <el-table :data="row.details" size="small" border>
              <el-table-column prop="tenant_code" label="租户编码" width="140" />
              <el-table-column prop="tenant_id" label="租户ID" width="80" />
              <el-table-column label="客户利润"><template #default="{ row: d }">{{ fmt(d.customer_profit) }}</template></el-table-column>
              <el-table-column label="平台服务费（20%）"><template #default="{ row: d }">{{ fmt(d.platform_fee) }}</template></el-table-column>
              <el-table-column label="信号源分成"><template #default="{ row: d }">{{ fmt(d.share_amount) }}</template></el-table-column>
            </el-table>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="period" label="周期" width="90" />
      <el-table-column label="信号源" min-width="150">
        <template #default="{ row }">
          <div>{{ row.signal_name }}</div>
          <div class="muted">{{ row.signal_code }}</div>
        </template>
      </el-table-column>
      <el-table-column prop="broker_name" label="券商" width="120" />
      <el-table-column prop="master_account" label="master 账户" width="110" />
      <el-table-column label="客户利润" min-width="110"><template #default="{ row }">{{ fmt(row.customer_profit) }}</template></el-table-column>
      <el-table-column label="平台服务费（20%）" min-width="130"><template #default="{ row }">{{ fmt(row.platform_fee) }}</template></el-table-column>
      <el-table-column label="分成比例" width="90"><template #default="{ row }">{{ fmt(row.share_pct) }}%</template></el-table-column>
      <el-table-column label="信号源分成" min-width="110"><template #default="{ row }"><span class="up">{{ fmt(row.share_amount) }}</span></template></el-table-column>
      <el-table-column label="平台留存" min-width="110"><template #default="{ row }">{{ fmt(row.platform_retained) }}</template></el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="row.status === 'settled' ? 'success' : 'warning'" size="small">{{ row.status === 'settled' ? '已线下结算' : '已计提' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="结算信息" min-width="170">
        <template #default="{ row }">
          <template v-if="row.status === 'settled'">
            <div class="muted">{{ fmtTime(row.settled_at) }}</div>
            <div v-if="row.settled_note" style="overflow-wrap: anywhere">{{ row.settled_note }}</div>
          </template>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="130" fixed="right">
        <template #default="{ row }">
          <el-button v-if="row.status !== 'settled'" size="small" link type="success" @click="openSettle(row)">标记已结算</el-button>
          <el-button v-else size="small" link type="warning" @click="unsettle(row)">恢复未结算</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dlg" title="标记线下已结算" width="460px">
      <el-form label-width="90px">
        <el-form-item label="信号源">{{ cur ? `${cur.signal_name}（${cur.signal_code}）· ${cur.period}` : '' }}</el-form-item>
        <el-form-item label="分成金额">{{ cur ? fmt(cur.share_amount) : '' }}</el-form-item>
        <el-form-item label="结算备注">
          <el-input v-model="note" maxlength="200" placeholder="如：线下 USDT 转账，交易哈希/凭证号…" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="confirmSettle">确认已结算</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt, fmtTime } from '../../store'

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
.sum-box { background: #f7f9fb; border-radius: 6px; padding: 10px; text-align: center; margin-bottom: 8px; }
.sum-label { font-size: 12px; color: #8a95a3; margin-bottom: 4px; }
.sum-val { font-size: 16px; font-weight: 600; overflow-wrap: anywhere; }
.sum-val.up, .up { color: #e34d4d; }
</style>
