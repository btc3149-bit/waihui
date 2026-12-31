<template>
  <el-card>
    <div class="period-bar">
      <span>周期</span>
      <el-input v-model="period" placeholder="YYYY-MM" style="width: 130px" />
      <el-select v-model="channel" style="width: 190px">
        <el-option label="手动导出（CSV + 确认单号）" value="manual" />
        <el-option label="交易所提币 API" value="exchange" />
        <el-option label="热钱包本地签名" value="hot_wallet" />
      </el-select>
      <el-button type="primary" :loading="creating" @click="createBatch">生成打款批次</el-button>
      <el-button @click="loadBatches">刷新批次</el-button>
    </div>
    <p class="muted">
      地址首次绑定即生效并锁定；修改地址有 48h 冷静期；首笔打款小额试付（默认 10）；同一地址出现在多个节点会被标记同源嫌疑。
    </p>

    <h4>收款地址管理</h4>
    <div class="period-bar">
      <el-select v-model="addrNode" filterable placeholder="选择成员" style="width: 240px" @change="loadAddress">
        <el-option v-for="m in members" :key="m.node_id" :label="`${m.display_name}（${m.username}）`" :value="m.node_id" />
      </el-select>
      <el-button @click="loadAddress" :disabled="!addrNode">查询地址</el-button>
    </div>
    <el-descriptions v-if="addr" :column="2" border size="small" style="margin-bottom: 10px">
      <el-descriptions-item label="当前生效地址">{{ addr.active_address || '未绑定' }}</el-descriptions-item>
      <el-descriptions-item label="链">{{ addr.chain }}</el-descriptions-item>
      <el-descriptions-item label="待生效地址">{{ addr.pending_address || '—' }}</el-descriptions-item>
      <el-descriptions-item label="生效时间">{{ fmtTime(addr.pending_effective_at) }}</el-descriptions-item>
    </el-descriptions>
    <div class="period-bar" v-if="addrNode">
      <el-input v-model="newAddr" placeholder="新的 USDT 收款地址" style="width: 380px" />
      <el-select v-model="chain" style="width: 120px">
        <el-option label="TRC20" value="TRC20" />
        <el-option label="ERC20" value="ERC20" />
        <el-option label="BEP20" value="BEP20" />
      </el-select>
      <el-button type="primary" :loading="savingAddr" @click="saveAddress">保存地址</el-button>
    </div>

    <el-collapse style="margin-top: 16px">
      <el-collapse-item title="交易所提币 API 配置（Binance）">
        <p class="muted">
          API Key / Secret 加密存库、只写不读；生成批次与执行打款时由服务器签名调用。热钱包通道不需要这里。
        </p>
        <el-descriptions v-if="exCfg.configured" :column="3" border size="small" style="margin-bottom: 10px">
          <el-descriptions-item label="交易所">{{ exCfg.exchange }}</el-descriptions-item>
          <el-descriptions-item label="网络">{{ exCfg.network }}</el-descriptions-item>
          <el-descriptions-item label="API Key">{{ exCfg.api_key_masked }}</el-descriptions-item>
        </el-descriptions>
        <el-descriptions v-else :column="1" border size="small" style="margin-bottom: 10px">
          <el-descriptions-item label="状态">未配置</el-descriptions-item>
        </el-descriptions>
        <div class="period-bar">
          <el-input v-model="exForm.api_key" placeholder="API Key" style="width: 300px" />
          <el-input v-model="exForm.api_secret" placeholder="API Secret" type="password" show-password style="width: 300px" />
          <el-select v-model="exForm.network" style="width: 120px">
            <el-option label="TRC20" value="TRC20" />
            <el-option label="ERC20" value="ERC20" />
            <el-option label="BEP20" value="BEP20" />
          </el-select>
          <el-switch v-model="exForm.enabled" active-text="启用" />
          <el-button type="primary" :loading="savingEx" @click="saveExchange">保存配置</el-button>
        </div>
      </el-collapse-item>
    </el-collapse>

    <h4 style="margin-top: 18px">打款批次</h4>
    <el-table :data="batches" v-loading="loading" stripe size="small">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="period" label="周期" width="100" />
      <el-table-column prop="broker" label="券商" width="110" />
      <el-table-column label="通道" width="130">
        <template #default="{ row }">{{ channelLabel(row.channel) }}</template>
      </el-table-column>
      <el-table-column label="总额"><template #default="{ row }">{{ fmt(row.total_amount) }}</template></el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'executed' ? 'success' : row.status === 'cancelled' ? 'info' : 'warning'" size="small">{{ statusLabel(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="160"><template #default="{ row }">{{ fmtTime(row.created_at) }}</template></el-table-column>
      <el-table-column label="操作" width="320">
        <template #default="{ row }">
          <el-button size="small" link @click="showDetail(row)">明细</el-button>
          <template v-if="row.status === 'draft'">
            <el-button v-if="row.channel === 'manual'" size="small" link @click="exportCsv(row)">导出 CSV</el-button>
            <el-button v-if="row.channel === 'manual'" size="small" type="success" link @click="openExecute(row)">确认已打款</el-button>
            <el-button v-if="row.channel === 'exchange'" size="small" type="success" link @click="openExecute(row)">执行打款</el-button>
            <el-button v-if="row.channel === 'hot_wallet'" size="small" type="warning" link @click="openIntents(row)">转账单 / 上报</el-button>
            <el-button size="small" type="danger" link @click="cancelBatch(row)">取消</el-button>
          </template>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="detailDlg" title="批次明细" width="820px">
      <el-table :data="detail.items || []" size="small" stripe>
        <el-table-column prop="member_node_id" label="节点ID" width="70" />
        <el-table-column prop="chain" label="链" width="70" />
        <el-table-column prop="address" label="收款地址" min-width="240" />
        <el-table-column label="金额"><template #default="{ row }">{{ fmt(row.amount) }}</template></el-table-column>
        <el-table-column label="首笔试付" width="80"><template #default="{ row }">{{ row.is_first_payout ? '是' : '否' }}</template></el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">{{ itemStatusLabel(row.status) }}</template>
        </el-table-column>
        <el-table-column label="交易哈希 / 单号" min-width="200">
          <template #default="{ row }">{{ row.tx_hash || row.external_id || '—' }}</template>
        </el-table-column>
        <el-table-column prop="error" label="错误" min-width="140" show-overflow-tooltip />
      </el-table>
    </el-dialog>

    <el-dialog v-model="execDlg" :title="execRow && execRow.channel === 'exchange' ? '确认执行交易所提币' : '确认已手动打款'" width="460px">
      <p>批次 #{{ execRow && execRow.id }}，总额 {{ fmt(execRow && execRow.total_amount) }}。执行后不可撤销。</p>
      <p v-if="execRow && execRow.channel === 'exchange'" class="muted">将逐笔调用交易所提币 API；失败笔标记 failed，可再次执行重试。</p>
      <el-input v-model="txRef" placeholder="链上交易哈希 / 提币单号（可选）" />
      <template #footer>
        <el-button @click="execDlg = false">取消</el-button>
        <el-button type="success" :loading="executing" @click="execute">确认执行</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="intentDlg" title="热钱包未签名转账单" width="860px">
      <p class="muted">
        服务器只下发转账单，不碰私钥。团队长在本机运行签名器（私钥只从环境变量/终端读）：
        <code>python -m wallet_signer sign --config signer.toml --batch-id {{ intentBatchId }}</code>
      </p>
      <el-table :data="intents.items || []" size="small" stripe>
        <el-table-column prop="item_id" label="明细ID" width="70" />
        <el-table-column prop="chain" label="链" width="70" />
        <el-table-column prop="to" label="收款地址" min-width="240" />
        <el-table-column label="金额"><template #default="{ row }">{{ fmt(row.amount) }}</template></el-table-column>
        <el-table-column prop="amount_units" label="最小单位" width="150" show-overflow-tooltip />
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button size="small" link type="primary" @click="openReport(row)">手动上报 tx</el-button>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="intentDlg = false">关闭</el-button>
        <el-button type="primary" @click="loadIntents">刷新</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reportDlg" title="上报交易哈希" width="460px">
      <p>明细 #{{ reportItem && reportItem.item_id }} → {{ reportItem && reportItem.to }}，{{ fmt(reportItem && reportItem.amount) }} USDT</p>
      <el-input v-model="reportHash" placeholder="0x + 64 位十六进制交易哈希" />
      <template #footer>
        <el-button @click="reportDlg = false">取消</el-button>
        <el-button type="primary" :loading="reporting" @click="submitReport">上报</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt, fmtTime } from '../../store'

const period = ref(currentPeriod())
const channel = ref('manual')
const members = ref([])
const addrNode = ref(null)
const addr = ref(null)
const newAddr = ref('')
const chain = ref('TRC20')
const batches = ref([])
const loading = ref(false)
const creating = ref(false)
const detailDlg = ref(false)
const detail = ref({})
const execDlg = ref(false)
const execRow = ref(null)
const txRef = ref('')
const executing = ref(false)
const intentDlg = ref(false)
const intentBatchId = ref(null)
const intents = ref({})
const reportDlg = ref(false)
const reportItem = ref(null)
const reportHash = ref('')
const reporting = ref(false)
const exCfg = ref({ configured: false })
const exForm = reactive({ api_key: '', api_secret: '', network: 'TRC20', enabled: true })
const savingEx = ref(false)
const savingAddr = ref(false)

const ANOMALY_LABEL = {
  payout_concentration: '打款集中',
  payout_address_reuse: '打款地址复用',
  payout_amount_spike: '金额突增',
}

function statusLabel(s) {
  return { draft: '草稿', executed: '已执行', cancelled: '已取消' }[s] || s
}
function channelLabel(c) {
  return { manual: '手动导出', exchange: '交易所提币', hot_wallet: '热钱包签名' }[c] || c
}
function itemStatusLabel(s) {
  return { pending: '待打款', paid: '已打款', failed: '失败', cancelled: '已取消' }[s] || s
}

async function loadMembers() {
  members.value = (await api.get('/members')).data
}

async function loadAddress() {
  if (!addrNode.value) return
  try {
    addr.value = (await api.get(`/payouts/address/${addrNode.value}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function saveAddress() {
  if (!addrNode.value || !newAddr.value.trim()) {
    ElMessage.warning('请填写地址')
    return
  }
  savingAddr.value = true
  try {
    addr.value = (await api.put(`/payouts/address/${addrNode.value}`, { address: newAddr.value.trim(), chain: chain.value })).data
    newAddr.value = ''
    ElMessage.success('地址已保存')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    savingAddr.value = false
  }
}

async function loadExchange() {
  try {
    exCfg.value = (await api.get('/payouts/exchange-config')).data
    if (exCfg.value.configured) {
      exForm.network = exCfg.value.network
      exForm.enabled = exCfg.value.enabled
    }
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function saveExchange() {
  if (!exForm.api_key.trim() || !exForm.api_secret.trim()) {
    ElMessage.warning('请填写 API Key 和 Secret')
    return
  }
  savingEx.value = true
  try {
    exCfg.value = (
      await api.put('/payouts/exchange-config', {
        exchange: 'binance',
        api_key: exForm.api_key.trim(),
        api_secret: exForm.api_secret.trim(),
        network: exForm.network,
        enabled: exForm.enabled,
      })
    ).data
    exForm.api_key = ''
    exForm.api_secret = ''
    ElMessage.success('交易所配置已保存（Secret 不会回显）')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    savingEx.value = false
  }
}

async function loadBatches() {
  loading.value = true
  try {
    batches.value = (await api.get(`/payouts/batches?period=${encodeURIComponent(period.value)}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function createBatch() {
  if (!period.value) {
    ElMessage.warning('请填写周期 YYYY-MM')
    return
  }
  creating.value = true
  try {
    const r = (await api.post('/payouts/batches', { period: period.value, channel: channel.value })).data
    ElMessage.success(`批次 #${r.id}（${channelLabel(r.channel)}）已生成：${r.items} 笔，合计 ${fmt(r.total_amount)}`)
    if (r.skipped && r.skipped.length) ElMessage.warning(`跳过 ${r.skipped.length} 人（未绑定收款地址）`)
    if (r.anomalies && r.anomalies.length) {
      const kinds = [...new Set(r.anomalies.map((a) => ANOMALY_LABEL[a.kind] || a.kind))]
      ElMessage.warning({ message: `异常提示：${kinds.join('、')}（已记入平台风控）`, duration: 6000 })
    }
    await loadBatches()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    creating.value = false
  }
}

async function exportCsv(row) {
  try {
    const r = await api.get(`/payouts/batches/${row.id}/export.csv`, { responseType: 'blob' })
    const url = URL.createObjectURL(new Blob([r.data], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `payout-batch-${row.id}.csv`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function showDetail(row) {
  try {
    detail.value = (await api.get(`/payouts/batches/${row.id}`)).data
    detailDlg.value = true
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

function openExecute(row) {
  execRow.value = row
  txRef.value = ''
  execDlg.value = true
}

async function execute() {
  executing.value = true
  try {
    const r = (await api.post(`/payouts/batches/${execRow.value.id}/execute`, { tx_ref: txRef.value || null })).data
    if (r.results) {
      const ok = r.results.filter((x) => x.ok).length
      const fail = r.results.length - ok
      if (fail) ElMessage.warning(`成功 ${ok} 笔，失败 ${fail} 笔（可再次执行重试）`)
      else ElMessage.success(`全部 ${ok} 笔已提交交易所`)
    } else {
      ElMessage.success('批次已执行')
    }
    execDlg.value = false
    await loadBatches()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    executing.value = false
  }
}

async function cancelBatch(row) {
  try {
    await ElMessageBox.confirm(`确认取消批次 #${row.id}？`, '提示')
    await api.post(`/payouts/batches/${row.id}/cancel`)
    ElMessage.success('已取消')
    await loadBatches()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(errMsg(e))
  }
}

async function loadIntents() {
  try {
    intents.value = (await api.get(`/payouts/batches/${intentBatchId.value}/intents`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function openIntents(row) {
  intentBatchId.value = row.id
  intents.value = {}
  intentDlg.value = true
  await loadIntents()
}

function openReport(it) {
  reportItem.value = it
  reportHash.value = ''
  reportDlg.value = true
}

async function submitReport() {
  const tx = reportHash.value.trim()
  if (!/^(0x)?[0-9a-fA-F]{64}$/.test(tx)) {
    ElMessage.warning('请填写正确的交易哈希（0x + 64 位十六进制）')
    return
  }
  reporting.value = true
  try {
    const r = (
      await api.post(`/payouts/batches/${intentBatchId.value}/report`, {
        item_id: reportItem.value.item_id,
        tx_hash: tx,
      })
    ).data
    ElMessage.success(r.duplicate ? '该笔已上报过（幂等）' : '已上报')
    reportDlg.value = false
    await Promise.all([loadIntents(), loadBatches()])
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    reporting.value = false
  }
}

onMounted(async () => {
  try {
    await Promise.all([loadMembers(), loadExchange()])
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
  await loadBatches()
})
</script>
