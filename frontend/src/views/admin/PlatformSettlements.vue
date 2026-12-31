<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">平台结算</h1>
        <p class="page-desc">按周期生成平台 20% 结算单：cascade 路线登记券商上报数对账，escrow 路线由平台代收代付。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="closePeriod" :loading="closing">
          月结（计算全部租户 + 生成平台结算）
        </el-button>
        <el-button @click="generate" :loading="saving">生成平台结算</el-button>
        <el-button @click="load">刷新</el-button>
      </div>
    </div>

    <div class="period-bar">
      <el-input v-model="period" placeholder="周期 YYYY-MM" style="width: 160px" @keyup.enter="load" />
      <span class="muted">月结与生成结算均按此周期执行；周期留空则查询全部结算单。</span>
    </div>

    <p class="muted note">
      平台收入 = 客户利润 20%；团队计酬池 = 结算单业绩费合计。cascade = 券商自动拆分，平台只对账（登记券商上报数，差额为 0 自动置「已对账」）；
      escrow = 平台代收后月结打给团队长。月结会跳过无数据 / 已打款 / 已没收的租户，可重复执行。
    </p>

    <SectionCard title="结算单列表" desc="展开行可查看客户利润、团队计酬池、券商上报池子与对账备注">
      <template #actions>
        <span class="chip">{{ rows.length }} 条</span>
      </template>

      <div class="table-wrap">
        <el-table :data="rows" v-loading="loading">
          <el-table-column type="expand" width="44">
            <template #default="{ row }">
              <div class="detail">
                <dl class="detail-grid">
                  <div class="detail-item">
                    <dt>结算单号</dt>
                    <dd class="num">#{{ row.id }}</dd>
                  </div>
                  <div class="detail-item">
                    <dt>租户 ID</dt>
                    <dd class="num">{{ row.tenant_id }}</dd>
                  </div>
                  <div class="detail-item">
                    <dt>客户利润</dt>
                    <dd class="num">{{ fmt(row.customer_profit) }}</dd>
                  </div>
                  <div class="detail-item">
                    <dt>团队计酬池</dt>
                    <dd class="num">{{ fmt(row.tenant_pool) }}</dd>
                  </div>
                  <div class="detail-item">
                    <dt>券商上报池子</dt>
                    <dd class="num">{{ row.reported_tenant_pool != null ? fmt(row.reported_tenant_pool) : '—' }}</dd>
                  </div>
                  <div class="detail-item">
                    <dt>对账时间</dt>
                    <dd class="num">{{ row.reconciled_at ? fmtTime(row.reconciled_at) : '—' }}</dd>
                  </div>
                  <div class="detail-item">
                    <dt>当前状态</dt>
                    <dd><span class="chip" :class="statusClass(row.status)">{{ statusLabel(row.status) }}</span></dd>
                  </div>
                </dl>
                <p v-if="row.reconcile_note" class="muted detail-note">对账备注：{{ row.reconcile_note }}</p>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="租户 / 周期" min-width="168">
            <template #default="{ row }">
              <div class="two-line">
                <span class="mono-code">{{ row.tenant_code }}</span>
                <span class="chip">{{ row.period }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="路线" width="150">
            <template #default="{ row }">
              <span class="chip" :class="row.route === 'cascade' ? 'is-brand' : ''">
                {{ row.route === 'cascade' ? '券商 cascade' : '平台代收代付' }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="平台收入(20%)" min-width="140" align="right">
            <template #default="{ row }"><span class="num is-strong">{{ fmt(row.platform_share) }}</span></template>
          </el-table-column>

          <el-table-column label="券商上报" min-width="130" align="right">
            <template #default="{ row }">
              <span class="num">{{ row.reported_platform_share != null ? fmt(row.reported_platform_share) : '—' }}</span>
            </template>
          </el-table-column>

          <el-table-column label="差额" width="120" align="right">
            <template #default="{ row }">
              <template v-if="row.reconcile_diff != null">
                <span class="num" :class="diffClass(row.reconcile_diff)">{{ fmt(row.reconcile_diff) }}</span>
              </template>
              <span v-else class="num muted">—</span>
            </template>
          </el-table-column>

          <el-table-column label="状态" width="150">
            <template #default="{ row }">
              <el-select :model-value="row.status" size="small" @change="(v) => setStatus(row, v)">
                <el-option label="待处理" value="pending" />
                <el-option label="已对账" value="reconciled" />
                <el-option label="已结算" value="paid" :disabled="row.route === 'cascade'" />
              </el-select>
            </template>
          </el-table-column>

          <el-table-column label="操作" width="96">
            <template #default="{ row }">
              <el-button
                v-if="row.route === 'cascade' && row.status !== 'paid'"
                size="small"
                type="primary"
                link
                @click="openReconcile(row)"
              >
                对账
              </el-button>
            </template>
          </el-table-column>

          <template #empty>
            <EmptyState
              title="暂无平台结算"
              desc="该周期还没有结算单。先点上方「月结」计算全部租户并生成平台结算，或用「生成平台结算」按周期单独生成。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <el-dialog v-model="reconcileDlg" title="cascade 对账（登记券商上报数）" width="480px">
      <div class="dlg-meta">
        <div class="dlg-meta-row">
          <span class="muted">租户</span>
          <span class="mono-code">{{ reconcileRow && reconcileRow.tenant_code }}</span>
        </div>
        <div class="dlg-meta-row">
          <span class="muted">周期</span>
          <span class="chip">{{ reconcileRow && reconcileRow.period }}</span>
        </div>
        <div class="dlg-meta-row">
          <span class="muted">本系统算出平台收入</span>
          <span class="num is-strong">{{ reconcileRow && fmt(reconcileRow.platform_share) }}</span>
        </div>
      </div>
      <el-form label-width="110px">
        <el-form-item label="券商上报收入">
          <el-input v-model="reconcileForm.reported_platform_share" placeholder="如 1000.00" />
        </el-form-item>
        <el-form-item label="券商上报池子">
          <el-input v-model="reconcileForm.reported_tenant_pool" placeholder="可留空" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="reconcileForm.note" placeholder="券商月报编号 / 差异说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reconcileDlg = false">取消</el-button>
        <el-button type="primary" :loading="reconciling" @click="doReconcile">提交对账</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt, fmtTime } from '../../store'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref(currentPeriod())
const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const closing = ref(false)
const reconcileDlg = ref(false)
const reconcileRow = ref(null)
const reconciling = ref(false)
const reconcileForm = reactive({ reported_platform_share: '', reported_tenant_pool: '', note: '' })

// 仅展示：差额为 0 视为已平（绿），否则提示差异（红）
function diffClass(v) {
  if (v === null || v === undefined || v === '') return ''
  return Number(v) === 0 ? 'is-ok' : 'is-danger'
}

// 仅展示：状态文案与语义色（状态变更仍走原 el-select + PATCH）
function statusLabel(s) {
  return { pending: '待处理', reconciled: '已对账', paid: '已结算' }[s] || s
}

function statusClass(s) {
  return { pending: 'is-warn', reconciled: 'is-info', paid: 'is-ok' }[s] || ''
}

async function load() {
  loading.value = true
  try {
    const q = period.value ? `?period=${encodeURIComponent(period.value)}` : ''
    rows.value = (await api.get(`/platform/settlements${q}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function generate() {
  if (!period.value) {
    ElMessage.warning('请填写周期')
    return
  }
  saving.value = true
  try {
    const r = await api.post('/platform/settlements/generate', { period: period.value })
    ElMessage.success(`已生成 ${r.data.length} 条平台结算`)
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function closePeriod() {
  if (!period.value) {
    ElMessage.warning('请填写周期')
    return
  }
  closing.value = true
  try {
    const d = (await api.post(`/platform/periods/${encodeURIComponent(period.value)}/close`)).data
    const skipped = d.skipped.length ? `，跳过 ${d.skipped.length} 个（${d.skipped.map((s) => s.tenant_code).join('、')}）` : ''
    ElMessage.success(`月结完成：计算 ${d.computed.length} 个租户${skipped}，平台结算 ${d.platform_settlements.length} 条`)
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    closing.value = false
  }
}

async function setStatus(row, status) {
  try {
    await api.patch(`/platform/settlements/${row.id}`, { status })
    ElMessage.success('状态已更新')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

function openReconcile(row) {
  reconcileRow.value = row
  reconcileForm.reported_platform_share = row.reported_platform_share ?? row.platform_share ?? ''
  reconcileForm.reported_tenant_pool = row.reported_tenant_pool ?? ''
  reconcileForm.note = row.reconcile_note || ''
  reconcileDlg.value = true
}

async function doReconcile() {
  if (!reconcileForm.reported_platform_share) {
    ElMessage.warning('请填写券商上报收入')
    return
  }
  reconciling.value = true
  try {
    const body = {
      reported_platform_share: reconcileForm.reported_platform_share,
      note: reconcileForm.note || null,
    }
    if (reconcileForm.reported_tenant_pool) body.reported_tenant_pool = reconcileForm.reported_tenant_pool
    const r = (await api.post(`/platform/settlements/${reconcileRow.value.id}/reconcile`, body)).data
    if (r.matched) {
      ElMessage.success('对账一致，已置「已对账」')
    } else {
      ElMessage.warning(`存在差额 ${r.diff}，保持待处理待查`)
    }
    reconcileDlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    reconciling.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.note {
  max-width: 92ch;
  line-height: 1.6;
}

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

.num.is-strong {
  font-weight: 600;
  color: var(--text-1);
}

.num.is-ok {
  color: var(--ok);
}

.num.is-danger {
  color: var(--danger);
  font-weight: 600;
}

/* 展开行明细 */
.detail {
  padding: var(--sp-1) var(--sp-4) var(--sp-2);
  background: var(--surface-2);
  border-radius: var(--r-sm);
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: var(--sp-3) var(--sp-4);
  margin: 0;
  padding: var(--sp-3) 0 0;
}

.detail-item {
  min-width: 0;
}

.detail-item dt {
  font-size: var(--fs-xs);
  color: var(--text-3);
  line-height: 1.4;
}

.detail-item dd {
  margin: var(--sp-1) 0 0;
  font-size: var(--fs-sm);
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.detail-note {
  margin-top: var(--sp-2);
  padding-top: var(--sp-2);
  border-top: 1px solid var(--line);
  overflow-wrap: anywhere;
}

/* 对账弹窗元信息 */
.dlg-meta {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3);
  margin-bottom: var(--sp-4);
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.dlg-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

@media (max-width: 768px) {
  .period-bar > .el-input {
    width: 100% !important;
  }

  .detail {
    padding: var(--sp-1) var(--sp-2) var(--sp-2);
  }

  /* 长按钮（月结）在窄屏允许折行，避免溢出 */
  .page-actions .el-button {
    white-space: normal;
    height: auto;
    min-height: 32px;
    padding-top: var(--sp-2);
    padding-bottom: var(--sp-2);
    text-align: left;
  }
}

.page-actions .el-button + .el-button {
  margin-left: 0;
}
</style>
