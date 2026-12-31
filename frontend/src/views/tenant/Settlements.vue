<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">结算接入</h1>
        <p class="page-desc">先把本周期结算单入库（手工录入或 CSV），再计算本期佣金；计算结果决定台账与打款金额。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="computing" @click="compute">
          <span class="btn-icon"><AppIcon name="chart" :size="15" /><span>计算本期佣金</span></span>
        </el-button>
        <el-button type="primary" :loading="saving" @click="submit">
          <span class="btn-icon"><AppIcon name="check" :size="15" /><span>提交结算单</span></span>
        </el-button>
      </div>
    </header>

    <div class="period-bar">
      <span class="filter-label">周期</span>
      <el-input v-model="period" placeholder="YYYY-MM" style="width: 130px" />
      <span class="filter-label">券商</span>
      <el-select v-model="broker" filterable allow-create default-first-option placeholder="选择或输入券商" style="width: 190px">
        <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.name" />
      </el-select>
      <span class="filter-label">master 账户</span>
      <el-input v-model="master" placeholder="可选" style="width: 150px" />
    </div>

    <el-alert v-if="result" type="success" :closable="true">
      <template #title>
        <span class="alert-line">
          <span class="alert-period num">{{ result.period }}</span> 已计算：池子 <b class="num">{{ fmt(result.pool_total) }}</b> ｜
          级差 <b class="num">{{ fmt(result.grade_total) }}</b> ｜ 匹配 <b class="num">{{ fmt(result.matching_total) }}</b> ｜
          应付 <b class="num is-payable">{{ fmt(result.payable_total) }}</b> ｜ 残差 <b class="num">{{ fmt(result.residual_total) }}</b>
        </span>
      </template>
    </el-alert>

    <SectionCard title="录入本周期结算单" desc="周期与券商取上方筛选条的值；三条录入方式都提交到同一周期。">
      <el-tabs v-model="tab">
        <el-tab-pane label="投资人明细" name="items">
          <div class="table-wrap">
            <el-table :data="items" border size="small">
              <el-table-column label="investor 账户号" min-width="150">
                <template #default="{ row }"><el-input v-model="row.investor_account" size="small" /></template>
              </el-table-column>
              <el-table-column label="归属成员" min-width="170">
                <template #default="{ row }">
                  <el-select v-model="row.member_username" filterable allow-create default-first-option size="small" style="width: 100%">
                    <el-option v-for="m in members" :key="m.node_id" :label="m.username" :value="m.username" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column label="本期净利润" min-width="120">
                <template #default="{ row }"><el-input v-model="row.net_profit" size="small" /></template>
              </el-table-column>
              <el-table-column label="本期业绩费" min-width="120">
                <template #default="{ row }"><el-input v-model="row.performance_fee" size="small" /></template>
              </el-table-column>
              <el-table-column label="HWM" width="80">
                <template #default="{ row }"><el-switch v-model="row.hwm_flag" size="small" /></template>
              </el-table-column>
              <el-table-column width="70">
                <template #default="{ $index }"><el-button size="small" type="danger" link @click="items.splice($index, 1)">删除</el-button></template>
              </el-table-column>
            </el-table>
          </div>
          <div class="table-foot">
            <el-button size="small" @click="addItem">
              <span class="btn-icon"><AppIcon name="plus" :size="14" /><span>添加明细行</span></span>
            </el-button>
            <span class="muted">账户号与归属成员都填写后才会入库。</span>
          </div>
        </el-tab-pane>

        <el-tab-pane label="调整项（回冲/更正）" name="adjustments">
          <div class="table-wrap">
            <el-table :data="adjustments" border size="small">
              <el-table-column label="归属成员" min-width="170">
                <template #default="{ row }">
                  <el-select v-model="row.member_username" filterable allow-create default-first-option size="small" style="width: 100%">
                    <el-option v-for="m in members" :key="m.node_id" :label="m.username" :value="m.username" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column label="类型" width="170">
                <template #default="{ row }">
                  <el-select v-model="row.type" size="small">
                    <el-option label="出金冲正" value="withdrawal_reversal" />
                    <el-option label="结算修正" value="settlement_correction" />
                    <el-option label="更正" value="correction" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column label="金额（负数为回冲）" min-width="140">
                <template #default="{ row }"><el-input v-model="row.amount" size="small" /></template>
              </el-table-column>
              <el-table-column label="关联周期" width="120">
                <template #default="{ row }"><el-input v-model="row.related_period" size="small" placeholder="YYYY-MM" /></template>
              </el-table-column>
              <el-table-column label="备注" min-width="140">
                <template #default="{ row }"><el-input v-model="row.note" size="small" /></template>
              </el-table-column>
              <el-table-column width="70">
                <template #default="{ $index }"><el-button size="small" type="danger" link @click="adjustments.splice($index, 1)">删除</el-button></template>
              </el-table-column>
            </el-table>
          </div>
          <div class="table-foot">
            <el-button size="small" @click="addAdjustment">
              <span class="btn-icon"><AppIcon name="plus" :size="14" /><span>添加调整项</span></span>
            </el-button>
            <span class="muted">成员与金额都填写后才会入库。</span>
          </div>
        </el-tab-pane>

        <el-tab-pane label="CSV 导入" name="csv">
          <div class="import-card">
            <div class="import-head">
              <span class="import-icon"><AppIcon name="upload" :size="18" /></span>
              <div class="import-text">
                <div class="import-title">粘贴 CSV 内容导入</div>
                <p class="muted">周期与券商取上方筛选条的值；导入后用「计算本期佣金」出账。</p>
              </div>
            </div>
            <p class="muted import-cols">
              列：record_type(默认 item),investor_account,member_username,net_profit,performance_fee,hwm_flag,adjustment_type,adjustment_amount,related_period,note
            </p>
            <div class="field">
              <label class="field-label">CSV 内容</label>
              <el-input
                v-model="csv"
                type="textarea"
                :rows="8"
                class="mono-input"
                placeholder="investor_account,member_username,net_profit,performance_fee,hwm_flag"
              />
            </div>
            <div class="import-foot">
              <el-button type="primary" :loading="saving" @click="submitCsv">导入 CSV</el-button>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </SectionCard>

    <SectionCard title="本期结算单" :desc="`周期 ${period || '—'} 已入库的结算单`">
      <div v-if="list.length || loading" class="table-wrap">
        <el-table :data="list" v-loading="loading" stripe size="small">
          <el-table-column prop="id" label="ID" width="70" class-name="num" />
          <el-table-column prop="period" label="周期" width="100" class-name="num" />
          <el-table-column prop="broker" label="券商" width="140" />
          <el-table-column label="master 账户" min-width="180">
            <template #default="{ row }"><span class="num">{{ row.master_account || '—' }}</span></template>
          </el-table-column>
          <el-table-column label="来源" width="120">
            <template #default="{ row }">
              <span class="chip" :class="sourceClass(row.source)">{{ sourceLabel(row.source) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="导入时间" width="170">
            <template #default="{ row }"><span class="num">{{ fmtTime(row.created_at) }}</span></template>
          </el-table-column>
        </el-table>
      </div>
      <EmptyState
        v-else
        title="本期还没有结算单"
        desc="在上面录入明细/调整项后点「提交结算单」，或切到「CSV 导入」粘贴批量数据。"
      />
    </SectionCard>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt, fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref(currentPeriod())
const brokers = ref([])
const broker = ref('')
const master = ref('')
const tab = ref('items')
const members = ref([])
const items = ref([{ investor_account: '', member_username: '', net_profit: '0', performance_fee: '0', hwm_flag: false }])
const adjustments = ref([])
const csv = ref('')
const list = ref([])
const result = ref(null)
const loading = ref(false)
const saving = ref(false)
const computing = ref(false)

function addItem() {
  items.value.push({ investor_account: '', member_username: '', net_profit: '0', performance_fee: '0', hwm_flag: false })
}
function sourceLabel(s) {
  return { manual: '手工录入', csv: 'CSV 导入', mt5: 'MT5 connector', pamm_api: 'PAMM API' }[s] || s || '—'
}
function sourceClass(s) {
  return { manual: '', csv: 'is-info', mt5: 'is-brand', pamm_api: 'is-brand' }[s] || ''
}
function addAdjustment() {
  adjustments.value.push({ member_username: '', type: 'withdrawal_reversal', amount: '0', related_period: '', note: '' })
}

async function loadList() {
  loading.value = true
  try {
    list.value = (await api.get(`/settlements?period=${encodeURIComponent(period.value)}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (!period.value || !broker.value) {
    ElMessage.warning('请填写周期和券商')
    return
  }
  const payload = {
    period: period.value,
    broker: broker.value,
    master_account: master.value,
    source: 'manual',
    items: items.value.filter((x) => x.investor_account && x.member_username),
    adjustments: adjustments.value.filter((x) => x.member_username && x.amount),
  }
  if (!payload.items.length && !payload.adjustments.length) {
    ElMessage.warning('至少填写一条明细或调整项')
    return
  }
  saving.value = true
  try {
    const r = await api.post('/settlements/import', payload)
    ElMessage.success(`已导入：明细 ${r.data.items} 条，调整 ${r.data.adjustments} 条`)
    items.value = [{ investor_account: '', member_username: '', net_profit: '0', performance_fee: '0', hwm_flag: false }]
    adjustments.value = []
    await loadList()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function submitCsv() {
  if (!period.value || !broker.value || !csv.value.trim()) {
    ElMessage.warning('请填写周期、券商和 CSV 内容')
    return
  }
  saving.value = true
  try {
    const r = await api.post('/settlements/import-csv', { period: period.value, broker: broker.value, master_account: master.value, csv: csv.value })
    ElMessage.success(`CSV 已导入：明细 ${r.data.items} 条，调整 ${r.data.adjustments} 条`)
    csv.value = ''
    await loadList()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function compute() {
  if (!period.value) {
    ElMessage.warning('请填写周期 YYYY-MM')
    return
  }
  computing.value = true
  try {
    result.value = (await api.post('/settlements/compute', { period: period.value })).data
    ElMessage.success('计酬已完成')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    computing.value = false
  }
}

onMounted(async () => {
  try {
    const [m, b] = await Promise.all([api.get('/members'), api.get('/catalog/brokers')])
    members.value = m.data
    brokers.value = b.data
    if (!broker.value && brokers.value.length) broker.value = brokers.value[0].name
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
  await loadList()
})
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

.alert-line {
  font-size: var(--fs-sm);
  line-height: 1.6;
}

.alert-period {
  font-weight: 600;
}

.is-payable {
  color: var(--gold-600);
}

.table-foot {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
  margin-top: var(--sp-3);
}

/* CSV 导入区：上传/粘贴卡片 */
.import-card {
  border: 1px dashed var(--line-strong);
  border-radius: var(--r-md);
  background: var(--surface-2);
  padding: var(--sp-4);
}

.import-head {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
}

.import-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--brand-600);
}

.import-text {
  min-width: 0;
}

.import-title {
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-1);
  line-height: 1.35;
}

.import-cols {
  margin-top: var(--sp-3);
  word-break: break-all;
  font-family: var(--font-mono);
  font-size: var(--fs-xs);
  line-height: 1.6;
}

.field {
  margin-top: var(--sp-3);
}

.field-label {
  display: block;
  margin-bottom: var(--sp-1);
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--text-2);
}

.mono-input :deep(.el-textarea__inner),
.mono-input :deep(.el-input__inner) {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  line-height: 1.6;
}

.import-foot {
  display: flex;
  justify-content: flex-end;
  margin-top: var(--sp-3);
}
</style>
