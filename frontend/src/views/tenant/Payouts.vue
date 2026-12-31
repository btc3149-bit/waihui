<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">USDT 打款</h1>
        <p class="page-desc">按周期生成打款批次，再按通道执行；金额以月结单应付为准，一个周期同时只能有一个草稿批次。</p>
      </div>
      <div class="page-actions">
        <el-button @click="loadBatches">
          <span class="btn-icon"><AppIcon name="refresh" :size="15" /><span>刷新批次</span></span>
        </el-button>
      </div>
    </header>

    <SectionCard title="生成打款批次" desc="先选通道与周期，再生成批次；批次里只包含未绑定有效地址之外的可打款节点。">
      <div class="stack">
        <div class="field">
          <div class="field-label">打款通道</div>
          <el-radio-group v-model="channel" class="segmented">
            <el-radio-button value="manual">手动导出（CSV + 确认单号）</el-radio-button>
            <el-radio-button value="exchange">交易所提币 API</el-radio-button>
            <el-radio-button value="hot_wallet">热钱包本地签名</el-radio-button>
          </el-radio-group>
          <p v-if="channelNote" class="field-note">{{ channelNote }}</p>
        </div>

        <div class="field">
          <div class="field-label">批次周期</div>
          <div class="row">
            <el-input v-model="period" placeholder="YYYY-MM" style="width: 150px" />
            <el-button type="primary" :loading="creating" @click="createBatch">
              <span class="btn-icon"><AppIcon name="layers" :size="15" /><span>生成打款批次</span></span>
            </el-button>
          </div>
        </div>

        <div class="hint-block">
          <span class="hint-icon"><AppIcon name="shield" :size="16" /></span>
          <p class="hint-text">
            地址首次绑定即生效并锁定；修改地址有 48h 冷静期；首笔打款小额试付（默认 10）；同一地址出现在多个节点会被标记同源嫌疑。
          </p>
        </div>
      </div>
    </SectionCard>

    <SectionCard title="打款批次" desc="批次状态随执行变化；含已打款明细的批次由后端拒绝取消。">
      <template #actions>
        <span class="muted">周期 {{ period || '—' }}</span>
      </template>

      <div v-if="batches.length || loading" class="table-wrap">
        <el-table :data="batches" v-loading="loading" stripe size="small">
          <el-table-column label="批次号" width="90">
            <template #default="{ row }"><span class="num batch-no">#{{ row.id }}</span></template>
          </el-table-column>
          <el-table-column prop="period" label="周期" width="100" class-name="num" />
          <el-table-column prop="broker" label="券商" width="120" />
          <el-table-column label="通道" width="120">
            <template #default="{ row }">
              <span class="chip" :class="channelClass(row.channel)">{{ channelLabel(row.channel) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="总额" align="right" min-width="130">
            <template #default="{ row }"><span class="num is-total">{{ fmt(row.total_amount) }}</span></template>
          </el-table-column>
          <el-table-column label="状态" width="170">
            <template #default="{ row }">
              <span class="chip" :class="statusClass(row.status)">{{ statusLabel(row.status) }}</span>
              <span v-if="row.anomalies && row.anomalies.length" class="chip is-warn anomaly-chip">
                <AppIcon name="alert-triangle" :size="12" />异常 {{ row.anomalies.length }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="创建时间" width="170">
            <template #default="{ row }"><span class="num">{{ fmtTime(row.created_at) }}</span></template>
          </el-table-column>
          <el-table-column label="操作" min-width="330">
            <template #default="{ row }">
              <div class="ops">
                <el-button size="small" link @click="showDetail(row)">明细</el-button>
                <template v-if="row.status === 'draft'">
                  <el-button v-if="row.channel === 'manual'" size="small" link @click="exportCsv(row)">导出 CSV</el-button>
                  <el-button v-if="row.channel === 'manual'" size="small" type="success" link @click="openExecute(row)">确认已打款</el-button>
                  <el-button v-if="row.channel === 'exchange'" size="small" type="success" link @click="openExecute(row)">执行打款</el-button>
                  <el-button v-if="row.channel === 'hot_wallet'" size="small" type="warning" link @click="openIntents(row)">转账单 / 上报</el-button>
                  <el-button size="small" type="danger" link @click="cancelBatch(row)">取消</el-button>
                </template>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <EmptyState
        v-else
        title="该周期还没有打款批次"
        desc="在上方选择通道与周期后点「生成打款批次」；节点没绑定收款地址会被跳过。"
      />
    </SectionCard>

    <SectionCard title="收款地址管理" desc="按成员节点查地址、绑新地址；改地址需走 48h 冷静期。">
      <div class="stack">
        <div class="row">
          <el-select v-model="addrNode" filterable placeholder="选择成员" style="width: 260px" @change="loadAddress">
            <el-option v-for="m in members" :key="m.node_id" :label="`${m.display_name}（${m.username}）`" :value="m.node_id" />
          </el-select>
          <el-button @click="loadAddress" :disabled="!addrNode">查询地址</el-button>
        </div>

        <el-descriptions v-if="addr" :column="2" border size="small">
          <el-descriptions-item label="当前生效地址">
            <span class="num addr" :title="addr.active_address || ''">{{ addr.active_address ? shortAddr(addr.active_address) : '未绑定' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="链">
            <span class="chip">{{ addr.chain || '—' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="待生效地址">
            <span class="num addr" :title="addr.pending_address || ''">{{ addr.pending_address ? shortAddr(addr.pending_address) : '—' }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="生效时间">
            <span class="num">{{ fmtTime(addr.pending_effective_at) }}</span>
          </el-descriptions-item>
        </el-descriptions>

        <div v-if="addrNode" class="field">
          <div class="field-label">绑定新地址</div>
          <div class="row">
            <el-input v-model="newAddr" placeholder="新的 USDT 收款地址" style="width: 380px" />
            <el-select v-model="chain" style="width: 120px">
              <el-option label="TRC20" value="TRC20" />
              <el-option label="ERC20" value="ERC20" />
              <el-option label="BEP20" value="BEP20" />
            </el-select>
            <el-button type="primary" :loading="savingAddr" @click="saveAddress">保存地址</el-button>
          </div>
          <p class="field-note">地址与链要匹配；改地址不会立刻生效，会先进入待生效状态。</p>
        </div>
      </div>
    </SectionCard>

    <SectionCard
      title="交易所提币 API 配置（Binance）"
      desc="API Key / Secret 加密存库、只写不读；生成批次与执行打款时由服务器签名调用。热钱包通道不需要这里。"
    >
      <div class="stack">
        <el-descriptions v-if="exCfg.configured" :column="3" border size="small">
          <el-descriptions-item label="交易所">{{ exCfg.exchange }}</el-descriptions-item>
          <el-descriptions-item label="网络">{{ exCfg.network }}</el-descriptions-item>
          <el-descriptions-item label="API Key"><span class="num">{{ exCfg.api_key_masked }}</span></el-descriptions-item>
        </el-descriptions>
        <el-descriptions v-else :column="1" border size="small">
          <el-descriptions-item label="状态">未配置</el-descriptions-item>
        </el-descriptions>

        <div class="field">
          <div class="field-label">更新凭证</div>
          <div class="row">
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
          <p class="field-note">Secret 不会回显；保存后只在服务端使用。</p>
        </div>
      </div>
    </SectionCard>

    <el-dialog v-model="detailDlg" title="批次明细" width="820px">
      <div class="table-wrap">
        <el-table :data="detail.items || []" size="small" stripe>
          <el-table-column prop="member_node_id" label="节点ID" width="70" class-name="num" />
          <el-table-column prop="chain" label="链" width="80">
            <template #default="{ row }"><span class="chip">{{ row.chain || '—' }}</span></template>
          </el-table-column>
          <el-table-column label="收款地址" min-width="240">
            <template #default="{ row }">
              <span class="num addr" :title="row.address || ''">{{ shortAddr(row.address) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="金额" align="right" min-width="120">
            <template #default="{ row }"><span class="num">{{ fmt(row.amount) }}</span></template>
          </el-table-column>
          <el-table-column label="首笔试付" width="90">
            <template #default="{ row }">
              <span class="chip" :class="row.is_first_payout ? 'is-warn' : ''">{{ row.is_first_payout ? '是' : '否' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <span class="chip" :class="itemStatusClass(row.status)">{{ itemStatusLabel(row.status) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="交易哈希 / 单号" min-width="200">
            <template #default="{ row }">
              <span class="num hash" :title="row.tx_hash || row.external_id || ''">{{ shortAddr(row.tx_hash || row.external_id) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="error" label="错误" min-width="140" show-overflow-tooltip />
        </el-table>
      </div>
    </el-dialog>

    <el-dialog v-model="execDlg" :title="execRow && execRow.channel === 'exchange' ? '确认执行交易所提币' : '确认已手动打款'" width="480px">
      <div class="stack">
        <p>
          批次 <span class="num batch-no">#{{ execRow && execRow.id }}</span>，总额
          <b class="num is-total">{{ fmt(execRow && execRow.total_amount) }}</b>。执行后不可撤销。
        </p>
        <p v-if="execRow && execRow.channel === 'exchange'" class="muted">
          将逐笔调用交易所提币 API；失败笔标记 failed，可再次执行重试。
        </p>
        <div class="field">
          <div class="field-label">交易哈希 / 提币单号（可选）</div>
          <el-input v-model="txRef" placeholder="链上交易哈希 / 提币单号（可选）" />
        </div>
      </div>
      <template #footer>
        <el-button @click="execDlg = false">取消</el-button>
        <el-button type="success" :loading="executing" @click="execute">确认执行</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="intentDlg" title="热钱包未签名转账单" width="860px">
      <div class="stack">
        <p class="muted">
          服务器只下发转账单，不碰私钥。团队长在本机运行签名器（私钥只从环境变量/终端读）：
          <code class="cmd">python -m wallet_signer sign --config signer.toml --batch-id {{ intentBatchId }}</code>
        </p>
        <div class="table-wrap">
          <el-table :data="intents.items || []" size="small" stripe>
            <el-table-column prop="item_id" label="明细ID" width="80" class-name="num" />
            <el-table-column prop="chain" label="链" width="80">
              <template #default="{ row }"><span class="chip">{{ row.chain || '—' }}</span></template>
            </el-table-column>
            <el-table-column label="收款地址" min-width="240">
              <template #default="{ row }">
                <span class="num addr" :title="row.to || ''">{{ shortAddr(row.to) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="金额" align="right" min-width="120">
              <template #default="{ row }"><span class="num">{{ fmt(row.amount) }}</span></template>
            </el-table-column>
            <el-table-column prop="amount_units" label="最小单位" width="150" show-overflow-tooltip />
            <el-table-column label="操作" width="140">
              <template #default="{ row }">
                <el-button size="small" link type="primary" @click="openReport(row)">手动上报 tx</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>
      <template #footer>
        <el-button @click="intentDlg = false">关闭</el-button>
        <el-button type="primary" @click="loadIntents">刷新</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reportDlg" title="上报交易哈希" width="480px">
      <div class="stack">
        <p>
          明细 <span class="num">#{{ reportItem && reportItem.item_id }}</span> →
          <span class="num addr" :title="(reportItem && reportItem.to) || ''">{{ shortAddr(reportItem && reportItem.to) }}</span>，
          <b class="num is-total">{{ fmt(reportItem && reportItem.amount) }}</b> USDT
        </p>
        <div class="field">
          <div class="field-label">交易哈希</div>
          <el-input v-model="reportHash" class="mono-input" placeholder="0x + 64 位十六进制交易哈希" />
        </div>
      </div>
      <template #footer>
        <el-button @click="reportDlg = false">取消</el-button>
        <el-button type="primary" :loading="reporting" @click="submitReport">上报</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt, fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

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

// 纯展示：当前通道一句话差异说明（文案取自各通道实际动作）
const CHANNEL_NOTE = {
  manual: '导出 CSV 线下转账，再回到批次里「确认已打款」并回填交易哈希 / 单号。',
  exchange: '逐笔调用交易所提币 API；需先在下方「交易所提币 API 配置」填好凭证并启用。',
  hot_wallet: '服务器只下发未签名转账单，本地签名器签名后手动上报 tx；该通道仅支持 ERC20 / BEP20 地址。',
}
const channelNote = computed(() => CHANNEL_NOTE[channel.value] || '')

function statusLabel(s) {
  return { draft: '草稿', executed: '已执行', cancelled: '已取消' }[s] || s
}
function statusClass(s) {
  return { draft: 'is-warn', executed: 'is-ok' }[s] || ''
}
function channelLabel(c) {
  return { manual: '手动导出', exchange: '交易所提币', hot_wallet: '热钱包签名' }[c] || c
}
function channelClass(c) {
  return { manual: '', exchange: 'is-brand', hot_wallet: 'is-gold' }[c] || ''
}
function itemStatusLabel(s) {
  return { pending: '待打款', paid: '已打款', failed: '失败', cancelled: '已取消' }[s] || s
}
function itemStatusClass(s) {
  return { pending: 'is-warn', paid: 'is-ok', failed: 'is-danger' }[s] || ''
}
// 纯展示：长地址 / 哈希中间省略，完整值放 title
function shortAddr(v) {
  const s = String(v || '').trim()
  if (!s) return '—'
  if (s.length <= 20) return s
  return `${s.slice(0, 10)}…${s.slice(-8)}`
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

<style scoped>
.btn-icon {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.field-label {
  margin-bottom: var(--sp-2);
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--text-2);
}

.field-note {
  margin-top: var(--sp-2);
  font-size: var(--fs-sm);
  color: var(--text-3);
  line-height: 1.55;
}

/* 分段式通道选择 */
.segmented {
  --el-radio-button-checked-bg-color: var(--brand-600);
  --el-radio-button-checked-border-color: var(--brand-600);
  --el-radio-button-checked-text-color: var(--el-color-white);
  flex-wrap: wrap;
}

.segmented :deep(.el-radio-button__inner) {
  border-radius: var(--r-sm);
  margin-right: var(--sp-2);
  margin-bottom: var(--sp-2);
  font-size: var(--fs-sm);
  padding: 7px 14px;
}

.segmented :deep(.el-radio-button:first-child .el-radio-button__inner),
.segmented :deep(.el-radio-button:last-child .el-radio-button__inner) {
  border-radius: var(--r-sm);
}

/* 白名单 / 冷静期提示块 */
.hint-block {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
  padding: var(--sp-3);
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--surface-2);
}

.hint-icon {
  display: inline-flex;
  margin-top: 1px;
  color: var(--brand-600);
  flex: none;
}

.hint-text {
  font-size: var(--fs-sm);
  color: var(--text-2);
  line-height: 1.6;
}

.batch-no {
  font-weight: 600;
  color: var(--text-1);
}

.is-total {
  color: var(--gold-600);
  font-weight: 600;
}

.anomaly-chip {
  margin-left: var(--sp-1);
  gap: var(--sp-1);
}

.ops {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  flex-wrap: wrap;
}

.ops :deep(.el-button + .el-button) {
  margin-left: 0;
}

.addr {
  word-break: break-all;
  font-size: var(--fs-xs);
  color: var(--text-1);
}

.hash {
  word-break: break-all;
  font-size: var(--fs-xs);
  color: var(--text-2);
}

.cmd {
  display: inline-block;
  margin-top: var(--sp-1);
  padding: 2px 6px;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--surface-2);
  font-family: var(--font-mono);
  font-size: var(--fs-xs);
  color: var(--text-1);
  word-break: break-all;
}

.mono-input :deep(.el-input__inner) {
  font-family: var(--font-mono);
}

@media (max-width: 768px) {
  .segmented :deep(.el-radio-button__inner) {
    padding: 6px 10px;
  }
}
</style>
