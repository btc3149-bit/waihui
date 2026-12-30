<template>
  <el-card>
    <div class="bar">
      <h3>跨租户风控</h3>
      <el-button type="primary" :loading="scanning" @click="scan">重新扫描</el-button>
      <el-button @click="load">刷新</el-button>
    </div>
    <p class="muted">
      扫描：同一收款地址绑定多个节点/租户、同一券商账户挂在多个租户、打款异常（打款集中 / 地址复用 / 金额突增）。
      同源命中即标记 suspect（不计入活跃直推）；打款异常只建旗标不置 suspect。
      处置：解除 = 撤销嫌疑；没收 = 该节点指定周期的未打款佣金归平台（已打款周期不可没收，没收后该周期不可重算）。
    </p>
    <h4>风险旗标</h4>
    <el-table :data="flags" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="tenant_code" label="租户" width="120" />
      <el-table-column label="类型" width="150">
        <template #default="{ row }">{{ KIND_LABEL[row.kind] || row.kind }}</template>
      </el-table-column>
      <el-table-column prop="username" label="成员" width="140" />
      <el-table-column prop="detail" label="详情" />
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'open' ? 'danger' : row.status === 'forfeited' ? 'warning' : 'info'" size="small">
            {{ statusLabel(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="160">
        <template #default="{ row }">
          <template v-if="row.status === 'open'">
            <el-button size="small" link type="warning" @click="openForfeit(row)">没收</el-button>
            <el-button size="small" link type="danger" @click="dismiss(row)">解除</el-button>
          </template>
        </template>
      </el-table-column>
    </el-table>
    <h4 style="margin-top: 16px">疑似同源节点（不计入活跃直推）</h4>
    <el-table :data="suspects" v-loading="loading" stripe>
      <el-table-column prop="tenant_id" label="租户ID" width="90" />
      <el-table-column prop="member_node_id" label="节点ID" width="90" />
      <el-table-column prop="username" label="成员" />
    </el-table>

    <h4 style="margin-top: 16px">同源聚类（共用地址 / 共用券商账户的节点成组）</h4>
    <el-table :data="clusters" v-loading="loading" stripe>
      <el-table-column label="类型" width="150">
        <template #default="{ row }">{{ row.kind === 'shared_address' ? '共用收款地址' : '跨租户同券商账户' }}</template>
      </el-table-column>
      <el-table-column prop="key" label="关键值" min-width="200" />
      <el-table-column label="节点" min-width="260">
        <template #default="{ row }">
          <el-tag
            v-for="n in row.nodes"
            :key="n.member_node_id"
            size="small"
            :type="n.suspect ? 'danger' : 'info'"
            style="margin: 2px 4px 2px 0"
          >
            {{ n.tenant_code }}/{{ n.username }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="租户数" width="80">
        <template #default="{ row }">{{ row.tenants.length }}</template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="forfeitDlg" title="没收佣金（归平台）" width="460px">
      <p>
        节点 #{{ forfeitRow && forfeitRow.member_node_id }}（{{ forfeitRow && forfeitRow.username }}）<br />
        旗标 {{ forfeitRow ? (KIND_LABEL[forfeitRow.kind] || forfeitRow.kind) : '' }}：{{ forfeitRow && forfeitRow.detail }}
      </p>
      <el-input v-model="forfeitPeriod" placeholder="周期 YYYY-MM（没收该周期未打款佣金）" />
      <template #footer>
        <el-button @click="forfeitDlg = false">取消</el-button>
        <el-button type="danger" :loading="resolving" @click="doForfeit">确认没收</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'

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

function statusLabel(s) {
  return { open: '待处理', dismissed: '已解除', forfeited: '已没收' }[s] || s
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
