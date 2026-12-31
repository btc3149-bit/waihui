<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">跨租户风控</h1>
        <p class="page-desc">扫描同源节点与打款异常，逐条处置风险旗标；同源聚类按共用地址 / 共用券商账户成组展示。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" :loading="scanning" @click="scan">
          <AppIcon name="shield" :size="16" />
          <span>重新扫描</span>
        </el-button>
        <el-button @click="load">刷新</el-button>
      </div>
    </div>

    <p class="muted note">
      扫描：同一收款地址绑定多个节点/租户、同一券商账户挂在多个租户、打款异常（打款集中 / 地址复用 / 金额突增）。
      同源命中即标记 suspect（不计入活跃直推）；打款异常只建旗标不置 suspect。
      处置：解除 = 撤销嫌疑；没收 = 该节点指定周期的未打款佣金归平台（已打款周期不可没收，没收后该周期不可重算）。
    </p>

    <div class="stat-grid">
      <StatTile label="风险旗标" :value="stats.total" :loading="loading" />
      <StatTile label="待处理" :value="stats.open" :tone="stats.open > 0 ? 'danger' : ''" :loading="loading" />
      <StatTile label="已解除" :value="stats.dismissed" :loading="loading" />
      <StatTile label="已没收" :value="stats.forfeited" tone="warn" :loading="loading" />
      <StatTile label="疑似同源节点" :value="suspects.length" :loading="loading" />
      <StatTile label="同源聚类" :value="clusters.length" :loading="loading" />
    </div>

    <SectionCard title="风险旗标" desc="待处理旗标可「没收」或「解除」；已处置旗标仅作留痕">
      <template #actions>
        <span class="chip" :class="stats.open > 0 ? 'is-danger' : ''">待处理 {{ stats.open }} / 共 {{ stats.total }}</span>
      </template>

      <div class="table-wrap">
        <el-table :data="flags" v-loading="loading">
          <el-table-column prop="id" label="ID" width="64" align="right">
            <template #default="{ row }"><span class="num">{{ row.id }}</span></template>
          </el-table-column>
          <el-table-column label="租户" width="130">
            <template #default="{ row }">
              <span class="mono-code">{{ row.tenant_code }}</span>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="150">
            <template #default="{ row }">
              <span class="chip" :class="kindClass(row.kind)">{{ KIND_LABEL[row.kind] || row.kind }}</span>
            </template>
          </el-table-column>
          <el-table-column label="成员" min-width="130">
            <template #default="{ row }">
              <span class="entity">{{ row.username }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="detail" label="详情" min-width="220">
            <template #default="{ row }">
              <span class="detail-text">{{ row.detail }}</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="104">
            <template #default="{ row }">
              <span class="chip" :class="statusClass(row.status)">{{ statusLabel(row.status) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150">
            <template #default="{ row }">
              <template v-if="row.status === 'open'">
                <div class="row-actions">
                  <el-button size="small" type="danger" plain @click="openForfeit(row)">没收</el-button>
                  <el-button size="small" @click="dismiss(row)">解除</el-button>
                </div>
              </template>
              <span v-else class="muted">已处置</span>
            </template>
          </el-table-column>

          <template #empty>
            <EmptyState
              title="暂无风险旗标"
              desc="没有命中任何风控规则。可点右上角「重新扫描」按最新数据再查一次。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <div class="split">
      <SectionCard title="疑似同源节点" desc="不计入活跃直推">
        <div class="table-wrap">
          <el-table :data="suspects" v-loading="loading">
            <el-table-column prop="tenant_id" label="租户ID" width="86">
              <template #default="{ row }"><span class="num">{{ row.tenant_id }}</span></template>
            </el-table-column>
            <el-table-column prop="member_node_id" label="节点ID" width="86">
              <template #default="{ row }"><span class="num">{{ row.member_node_id }}</span></template>
            </el-table-column>
            <el-table-column prop="username" label="成员" min-width="120">
              <template #default="{ row }"><span class="entity">{{ row.username }}</span></template>
            </el-table-column>
            <template #empty>
              <EmptyState title="没有疑似同源节点" desc="当前没有被标记 suspect 的节点。" />
            </template>
          </el-table>
        </div>
      </SectionCard>

      <SectionCard title="同源聚类" desc="共用收款地址 / 共用券商账户的节点成组">
        <div v-loading="loading" class="cluster-wrap">
          <EmptyState
            v-if="!clusters.length && !loading"
            title="暂无同源聚类"
            desc="扫描后若发现多个节点共用同一收款地址或券商账户，会在这里按组列出。"
          />
          <article v-for="(c, i) in clusters" :key="`${c.kind}-${c.key}-${i}`" class="cluster">
            <header class="cluster-head">
              <span class="chip" :class="c.kind === 'shared_address' ? 'is-warn' : 'is-danger'">
                {{ c.kind === 'shared_address' ? '共用收款地址' : '跨租户同券商账户' }}
              </span>
              <span class="chip">{{ c.tenants.length }} 个租户 · {{ c.nodes.length }} 个节点</span>
            </header>
            <p class="cluster-key num">{{ c.key }}</p>
            <div class="cluster-nodes">
              <span
                v-for="n in c.nodes"
                :key="n.member_node_id"
                class="chip"
                :class="n.suspect ? 'is-danger' : 'is-info'"
              >
                {{ n.tenant_code }}/{{ n.username }}
              </span>
            </div>
          </article>
        </div>
      </SectionCard>
    </div>

    <el-dialog v-model="forfeitDlg" title="没收佣金（归平台）" width="480px">
      <div class="dlg-meta">
        <div class="dlg-meta-row">
          <span class="muted">节点</span>
          <span class="mono-code">#{{ forfeitRow && forfeitRow.member_node_id }}（{{ forfeitRow && forfeitRow.username }}）</span>
        </div>
        <div class="dlg-meta-row dlg-meta-row--wrap">
          <span class="muted">旗标</span>
          <span class="dlg-flag">
            {{ forfeitRow ? (KIND_LABEL[forfeitRow.kind] || forfeitRow.kind) : '' }}：{{ forfeitRow && forfeitRow.detail }}
          </span>
        </div>
      </div>

      <div class="warn-box">
        <AppIcon name="alert-triangle" :size="16" />
        <div>
          <p class="warn-title">没收后果</p>
          <p class="muted">该节点在所选周期的未打款佣金将划归平台，成员该周期不再获得这部分收入。</p>
          <p class="muted">已打款的周期不可没收；没收后该周期不可重算。</p>
        </div>
      </div>

      <label class="field-label" for="forfeit-period">没收周期（YYYY-MM）</label>
      <el-input
        id="forfeit-period"
        v-model="forfeitPeriod"
        placeholder="周期 YYYY-MM（没收该周期未打款佣金）"
      />

      <template #footer>
        <el-button @click="forfeitDlg = false">取消</el-button>
        <el-button type="danger" :loading="resolving" @click="doForfeit">确认没收</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const flags = ref([])
const suspects = ref([])
const clusters = ref([])
const loading = ref(false)
const scanning = ref(false)
const forfeitDlg = ref(false)
const forfeitRow = ref(null)
const forfeitPeriod = ref('')
const resolving = ref(false)

const KIND_LABEL = {
  shared_address: '同地址',
  cross_tenant_account: '跨租户同账户',
  payout_concentration: '打款集中',
  payout_address_reuse: '打款地址复用',
  payout_amount_spike: '金额突增',
}

// 仅展示用汇总，取自现有 flags 列表
const stats = computed(() => {
  const f = flags.value || []
  return {
    total: f.length,
    open: f.filter((x) => x.status === 'open').length,
    dismissed: f.filter((x) => x.status === 'dismissed').length,
    forfeited: f.filter((x) => x.status === 'forfeited').length,
  }
})

function statusLabel(s) {
  return { open: '待处理', dismissed: '已解除', forfeited: '已没收' }[s] || s
}

function statusClass(s) {
  return { open: 'is-danger', dismissed: 'is-info', forfeited: 'is-warn' }[s] || ''
}

function kindClass(kind) {
  return kind === 'shared_address' || kind === 'cross_tenant_account' ? 'is-danger' : 'is-warn'
}

function apply(d) {
  flags.value = d.flags || []
  suspects.value = d.suspect_nodes || []
}

async function load() {
  loading.value = true
  try {
    apply((await api.get('/platform/risk/cross-tenant-scan')).data)
    clusters.value = (await api.get('/platform/risk/clusters')).data.clusters || []
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function scan() {
  scanning.value = true
  try {
    const d = (await api.post('/platform/risk/scan')).data
    apply(d)
    // 扫描可能新增同源命中，聚类表一起刷新
    clusters.value = (await api.get('/platform/risk/clusters')).data.clusters || []
    ElMessage.success(d.created ? `扫描完成，新增 ${d.created} 条旗标` : '扫描完成，无新增旗标')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    scanning.value = false
  }
}

function openForfeit(row) {
  forfeitRow.value = row
  forfeitPeriod.value = ''
  forfeitDlg.value = true
}

async function doForfeit() {
  if (!/^\d{4}-\d{2}$/.test(forfeitPeriod.value)) {
    ElMessage.warning('请填写周期 YYYY-MM')
    return
  }
  resolving.value = true
  try {
    const r = (
      await api.patch(`/platform/risk/flags/${forfeitRow.value.id}`, {
        action: 'forfeit',
        period: forfeitPeriod.value,
      })
    ).data
    ElMessage.success(`已没收 ${forfeitPeriod.value} 佣金 ${r.forfeited_amount}`)
    forfeitDlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    resolving.value = false
  }
}

async function dismiss(row) {
  try {
    await ElMessageBox.confirm(`解除节点 #${row.member_node_id}（${row.username}）的旗标？`, '提示')
    await api.patch(`/platform/risk/flags/${row.id}`, { action: 'dismiss' })
    ElMessage.success('已解除')
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(errMsg(e))
  }
}

onMounted(load)
</script>

<style scoped>
.note {
  max-width: 96ch;
  line-height: 1.6;
}

.stat-grid {
  margin-bottom: 0;
}

.mono-code {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  letter-spacing: -0.01em;
  color: var(--text-1);
}

.entity {
  font-weight: 500;
  color: var(--text-1);
}

.detail-text {
  color: var(--text-2);
  overflow-wrap: anywhere;
}

.row-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.page-actions .el-button + .el-button {
  margin-left: 0;
}

.page-actions .el-button :deep(.app-icon) {
  margin-right: var(--sp-1);
}

.row-actions .el-button + .el-button {
  margin-left: 0;
}

/* 双栏：疑似同源节点 + 同源聚类 */
.split {
  display: grid;
  grid-template-columns: minmax(0, 0.85fr) minmax(0, 1.15fr);
  gap: var(--sp-4);
  align-items: start;
}

@media (max-width: 1100px) {
  .split {
    grid-template-columns: minmax(0, 1fr);
  }
}

.cluster-wrap {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  min-height: 64px;
}

.cluster {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3);
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  min-width: 0;
}

.cluster-head {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.cluster-key {
  font-size: var(--fs-sm);
  color: var(--text-1);
  word-break: break-all;
  line-height: 1.45;
}

.cluster-nodes {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-1) var(--sp-2);
}

.cluster-nodes .chip {
  max-width: 100%;
  overflow: hidden;
}

/* 没收弹窗 */
.dlg-meta {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3);
  margin-bottom: var(--sp-3);
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.dlg-meta-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-3);
}

.dlg-meta-row--wrap {
  justify-content: flex-start;
}

.dlg-flag {
  font-size: var(--fs-sm);
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.warn-box {
  display: flex;
  gap: var(--sp-2);
  padding: var(--sp-3);
  margin-bottom: var(--sp-4);
  color: var(--danger);
  background: var(--surface-2);
  border: 1px solid var(--line-strong);
  border-left: 3px solid var(--danger);
  border-radius: var(--r-sm);
}

.warn-box .muted {
  line-height: 1.5;
}

.warn-title {
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--danger);
  margin-bottom: var(--sp-1);
}

.field-label {
  display: block;
  margin-bottom: var(--sp-2);
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--text-2);
}

@media (max-width: 768px) {
  .split {
    gap: var(--sp-3);
  }
}
</style>
