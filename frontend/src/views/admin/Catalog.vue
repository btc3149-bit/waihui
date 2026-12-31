<template>
  <el-card>
    <div class="bar">
      <h3>接入管理（券商 / 交易所）</h3>
      <span class="muted">全平台所有成员可见；停用后对三端隐藏</span>
    </div>

    <el-tabs v-model="tab">
      <!-- ============ 券商 ============ -->
      <el-tab-pane label="券商" name="brokers">
        <div class="bar">
          <span class="muted">已接入 {{ brokers.length }} 家券商</span>
          <el-button type="primary" @click="openBroker()">新增券商</el-button>
        </div>
        <el-table :data="brokers" v-loading="loading" stripe size="small">
          <el-table-column label="Logo" width="72">
            <template #default="{ row }">
              <img v-if="row.logo_url" :src="row.logo_url" alt="" class="cat-logo" />
              <span v-else class="cat-logo cat-logo-fallback">{{ row.name.slice(0, 1) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="名称" min-width="140" />
          <el-table-column prop="code" label="编码" width="120" />
          <el-table-column label="对接方式" min-width="220">
            <template #default="{ row }">
              <el-tag v-for="m in row.access_modes" :key="m" size="small" style="margin-right: 4px">{{ modeLabel(m) }}</el-tag>
              <span v-if="!row.access_modes.length" class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column label="官网" min-width="180">
            <template #default="{ row }">
              <a v-if="row.website" :href="row.website" target="_blank" rel="noopener noreferrer">{{ row.website }}</a>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="sort_order" label="排序" width="70" />
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" size="small">{{ row.status === 'enabled' ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openBroker(row)">编辑</el-button>
              <el-button size="small" link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggleBroker(row)">
                {{ row.status === 'enabled' ? '停用' : '启用' }}
              </el-button>
              <el-button size="small" link type="danger" @click="removeBroker(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============ 交易所 ============ -->
      <el-tab-pane label="交易所" name="exchanges">
        <div class="bar">
          <span class="muted">已接入 {{ exchanges.length }} 家交易所</span>
          <el-button type="primary" @click="openExchange()">新增交易所</el-button>
        </div>
        <el-table :data="exchanges" v-loading="loading" stripe size="small">
          <el-table-column label="Logo" width="72">
            <template #default="{ row }">
              <img v-if="row.logo_url" :src="row.logo_url" alt="" class="cat-logo" />
              <span v-else class="cat-logo cat-logo-fallback">{{ row.name.slice(0, 1) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="名称" min-width="140" />
          <el-table-column prop="code" label="编码" width="120" />
          <el-table-column label="支持打款链" min-width="220">
            <template #default="{ row }">
              <el-tag v-for="c in row.payout_chains" :key="c" size="small" type="warning" style="margin-right: 4px">{{ c }}</el-tag>
              <span v-if="!row.payout_chains.length" class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column label="官网" min-width="180">
            <template #default="{ row }">
              <a v-if="row.website" :href="row.website" target="_blank" rel="noopener noreferrer">{{ row.website }}</a>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="sort_order" label="排序" width="70" />
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" size="small">{{ row.status === 'enabled' ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openExchange(row)">编辑</el-button>
              <el-button size="small" link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggleExchange(row)">
                {{ row.status === 'enabled' ? '停用' : '启用' }}
              </el-button>
              <el-button size="small" link type="danger" @click="removeExchange(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>

        <el-divider content-position="left">租户交易所配置（只读，团队长在子端配置，API Key 只显示掩码）</el-divider>
        <el-table :data="exchangeCfgs" size="small" stripe>
          <el-table-column label="租户" min-width="150">
            <template #default="{ row }">{{ row.tenant_name }}（{{ row.tenant_code }}）</template>
          </el-table-column>
          <el-table-column prop="exchange" label="交易所" width="100" />
          <el-table-column prop="network" label="网络" width="90" />
          <el-table-column prop="api_key_masked" label="API Key" min-width="160" />
          <el-table-column label="启用" width="70">
            <template #default="{ row }">
              <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" width="150">
            <template #default="{ row }">{{ fmtTime(row.updated_at) }}</template>
          </el-table-column>
        </el-table>
        <p v-if="!loading && !exchangeCfgs.length" class="muted" style="margin: 8px 0 0">暂无租户配置交易所提币密钥</p>
      </el-tab-pane>

      <!-- ============ 接入实例 ============ -->
      <el-tab-pane label="接入实例" name="connections">
        <div class="bar">
          <span class="muted">已登记 {{ connections.length }} 个接入实例 · connector 只需 API Key 即可从后台拉取券商 / master / 费率 / 正则配置</span>
          <el-button type="primary" @click="openConn()">新增接入实例</el-button>
        </div>
        <el-table :data="connections" v-loading="loading" stripe size="small">
          <el-table-column label="名称" min-width="160">
            <template #default="{ row }">
              <div>{{ row.name }}</div>
              <div class="muted">{{ row.note || '—' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="100">
            <template #default="{ row }">
              <el-tag :type="row.kind === 'mt5' ? 'primary' : 'warning'" size="small">{{ KIND_LABEL[row.kind] || row.kind }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="租户 / 券商 / master" min-width="200">
            <template #default="{ row }">
              <div>{{ row.tenant_code }} · {{ row.broker_name }}</div>
              <div class="muted">master：{{ row.master_account || '—' }}<span v-if="row.mt5_server"> · {{ row.mt5_server }}</span></div>
            </template>
          </el-table-column>
          <el-table-column label="健康状态" min-width="200">
            <template #default="{ row }">
              <el-tag :type="connHealth(row).type" size="small">{{ connHealth(row).label }}</el-tag>
              <div v-if="row.last_seen_at" class="muted">最近连接 {{ fmtTime(row.last_seen_at) }}</div>
              <div v-if="row.last_push_at" class="muted">最近推送 {{ fmtTime(row.last_push_at) }}（{{ row.last_push_period }}）</div>
            </template>
          </el-table-column>
          <el-table-column label="凭证" width="130">
            <template #default="{ row }">
              <template v-if="row.key_prefix">
                <div class="mono">{{ row.key_prefix }}…</div>
                <div class="muted">{{ row.credential_status === 'active' ? '有效' : '已吊销' }}</div>
              </template>
              <span v-else class="muted">未绑定凭证</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="290" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openConn(row)">编辑</el-button>
              <el-button size="small" link type="warning" @click="rotateKey(row)">轮换密钥</el-button>
              <el-button size="small" link :type="row.enabled ? 'warning' : 'success'" @click="toggleConn(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
              <el-button size="small" link type="danger" @click="removeConn(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- ============ 券商编辑弹窗 ============ -->
    <el-dialog v-model="bDlg" :title="bForm.id ? '编辑券商' : '新增券商'" width="540px">
      <el-form :model="bForm" label-width="90px">
        <el-form-item label="名称" required><el-input v-model="bForm.name" maxlength="80" placeholder="如 EC Markets" /></el-form-item>
        <el-form-item label="编码" required><el-input v-model="bForm.code" maxlength="40" placeholder="小写字母/数字/_/-，如 ecmarkets" /></el-form-item>
        <el-form-item label="Logo 地址"><el-input v-model="bForm.logo_url" maxlength="500" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="官网"><el-input v-model="bForm.website" maxlength="300" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="对接方式">
          <el-checkbox-group v-model="bForm.access_modes">
            <el-checkbox v-for="(label, key) in MODE_LABEL" :key="key" :value="key">{{ label }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="排序"><el-input-number v-model="bForm.sort_order" :min="-9999" :max="9999" /></el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="bForm.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="简介"><el-input v-model="bForm.description" type="textarea" :rows="3" maxlength="2000" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveBroker">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 交易所编辑弹窗 ============ -->
    <el-dialog v-model="eDlg" :title="eForm.id ? '编辑交易所' : '新增交易所'" width="540px">
      <el-form :model="eForm" label-width="100px">
        <el-form-item label="名称" required><el-input v-model="eForm.name" maxlength="80" placeholder="如 Binance 币安" /></el-form-item>
        <el-form-item label="编码" required><el-input v-model="eForm.code" maxlength="40" placeholder="小写字母/数字/_/-，如 binance" /></el-form-item>
        <el-form-item label="Logo 地址"><el-input v-model="eForm.logo_url" maxlength="500" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="官网"><el-input v-model="eForm.website" maxlength="300" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="支持打款链">
          <el-checkbox-group v-model="eForm.payout_chains">
            <el-checkbox v-for="c in CHAINS" :key="c" :value="c">{{ c }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="排序"><el-input-number v-model="eForm.sort_order" :min="-9999" :max="9999" /></el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="eForm.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="简介"><el-input v-model="eForm.description" type="textarea" :rows="3" maxlength="2000" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="eDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveExchange">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 接入实例编辑弹窗 ============ -->
    <el-dialog v-model="connDlg" :title="connForm.id ? '编辑接入实例' : '新增接入实例'" width="640px" top="4vh">
      <el-form :model="connForm" label-width="120px">
        <el-form-item label="名称" required><el-input v-model="connForm.name" maxlength="80" placeholder="如 EC Markets 主账户 1" /></el-form-item>
        <el-form-item label="对接类型">
          <el-radio-group v-model="connForm.kind">
            <el-radio value="mt5">MT5 只读 connector</el-radio>
            <el-radio value="pamm_api">PAMM API 推送</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="租户" required>
          <el-select v-model="connForm.tenant_id" filterable placeholder="选择租户" style="width: 260px">
            <el-option v-for="t in tenants" :key="t.id" :label="`${t.name}（${t.code}）`" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="券商" required>
          <el-select v-model="connForm.broker_id" filterable placeholder="选择券商（接入目录）" style="width: 260px">
            <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="master 账户" required>
          <el-input v-model="connForm.master_account" maxlength="64" placeholder="MT5 master 账号 / PAMM master 标识" />
        </el-form-item>
        <el-form-item label="MT5 服务器"><el-input v-model="connForm.mt5_server" maxlength="80" placeholder="如 ECMarkets-Live（MT5 只读时下发）" /></el-form-item>
        <el-form-item label="业绩费率">
          <el-input v-model="connForm.fee_rate" style="width: 120px" placeholder="0.20" />
          <span class="muted" style="margin-left: 10px">(0, 1]，净利润 = 业绩费 ÷ 费率</span>
        </el-form-item>
        <el-form-item label="业绩费注释正则">
          <el-input v-model="connForm.comment_regex" maxlength="200" placeholder="(?i)(performance|profit\s*fee|pamm|业绩费)" />
        </el-form-item>
        <el-form-item label="投资者账号正则">
          <el-input v-model="connForm.investor_login_regex" maxlength="120" placeholder="(\d{5,})" />
        </el-form-item>
        <el-form-item label="deal_types">
          <el-input v-model="connForm.deal_types_text" style="width: 160px" placeholder="2" />
          <span class="muted" style="margin-left: 10px">逗号分隔；2 = MT5 余额类入账</span>
        </el-form-item>
        <el-form-item label="HWM 标记"><el-switch v-model="connForm.hwm_flag" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="connForm.enabled" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="connForm.note" maxlength="300" /></el-form-item>
        <el-form-item v-if="!connForm.id" label="签发 API 凭证">
          <el-checkbox v-model="connForm.issue_key">同时签发绑定该实例的 API Key（明文只显示一次）</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="connDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveConn">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ API Key 明文弹窗 ============ -->
    <el-dialog v-model="keyDlg" :title="keyInfo.title" width="600px">
      <el-alert type="warning" :closable="false" style="margin-bottom: 10px">
        <template #title>API Key 明文只显示这一次，请立即保存；泄露后可在「接入实例」里点「轮换密钥」。</template>
      </el-alert>
      <el-input :model-value="keyInfo.key" readonly style="font-family: monospace; margin-bottom: 10px" />
      <div class="muted" style="margin-bottom: 6px">connector 本机只需保留 API Key（环境变量）与 MT5 终端路径，券商 / master / 费率 / 正则等由后台下发：</div>
      <pre class="snippet">[mt5]
terminal_path = 'C:\Program Files\MetaTrader 5\terminal64.exe'
password_env = 'MT5_MASTER_PASSWORD'

[push]
api_base_url = 'https://updusk.com'
api_key_env = 'FOREX_CONNECTOR_API_KEY'
use_server_config = true</pre>
      <template #footer>
        <el-button type="primary" @click="keyDlg = false">我已保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'

const MODE_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API', csv: 'CSV 导入', manual: '手动录入' }
const KIND_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API' }
const CHAINS = ['TRC20', 'ERC20', 'BEP20']

const tab = ref('brokers')
const loading = ref(false)
const saving = ref(false)
const brokers = ref([])
const exchanges = ref([])
const connections = ref([])
const exchangeCfgs = ref([])
const tenants = ref([])
const bDlg = ref(false)
const eDlg = ref(false)
const connDlg = ref(false)
const keyDlg = ref(false)
const keyInfo = reactive({ title: '', key: '' })

const connForm = reactive({
  id: null, name: '', kind: 'mt5', tenant_id: null, broker_id: null, master_account: '', mt5_server: '',
  fee_rate: '0.20', comment_regex: '(?i)(performance|profit\\s*fee|pamm|业绩费)', investor_login_regex: '(\\d{5,})',
  deal_types_text: '2', hwm_flag: true, enabled: true, note: '', issue_key: true,
})

const bForm = reactive({
  id: null, name: '', code: '', logo_url: '', website: '', access_modes: [], status: 'enabled', description: '', sort_order: 0,
})
const eForm = reactive({
  id: null, name: '', code: '', logo_url: '', website: '', payout_chains: [], status: 'enabled', description: '', sort_order: 0,
})

function modeLabel(m) {
  return MODE_LABEL[m] || m
}

async function load() {
  loading.value = true
  try {
    const [b, e, c, x, t] = await Promise.all([
      api.get('/platform/brokers'),
      api.get('/platform/exchanges'),
      api.get('/platform/connections'),
      api.get('/platform/exchange-configs'),
      api.get('/tenants'),
    ])
    brokers.value = b.data
    exchanges.value = e.data
    connections.value = c.data
    exchangeCfgs.value = x.data
    tenants.value = t.data
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

function connHealth(row) {
  if (!row.enabled) return { label: '已停用', type: 'info' }
  if (!row.last_seen_at) return { label: '未连接', type: 'info' }
  const ts = new Date(row.last_seen_at).getTime()
  if (Number.isFinite(ts) && Date.now() - ts <= 24 * 3600 * 1000) return { label: '在线', type: 'success' }
  return { label: '离线（超过 24h 未连接）', type: 'warning' }
}

function showKey(title, key) {
  keyInfo.title = title
  keyInfo.key = key
  keyDlg.value = true
}

function openConn(row) {
  Object.assign(connForm, {
    id: row ? row.id : null,
    name: row ? row.name : '',
    kind: row ? row.kind : 'mt5',
    tenant_id: row ? row.tenant_id : (tenants.value[0] ? tenants.value[0].id : null),
    broker_id: row ? row.broker_id : (brokers.value[0] ? brokers.value[0].id : null),
    master_account: row ? row.master_account : '',
    mt5_server: row ? row.mt5_server : '',
    fee_rate: row ? row.fee_rate : '0.20',
    comment_regex: row ? row.comment_regex : '(?i)(performance|profit\\s*fee|pamm|业绩费)',
    investor_login_regex: row ? row.investor_login_regex : '(\\d{5,})',
    deal_types_text: row ? (row.deal_types || []).join(',') : '2',
    hwm_flag: row ? row.hwm_flag : true,
    enabled: row ? row.enabled : true,
    note: row ? row.note : '',
    issue_key: !row,
  })
  connDlg.value = true
}

async function saveConn() {
  if (!connForm.name.trim() || !connForm.tenant_id || !connForm.broker_id || !connForm.master_account.trim()) {
    ElMessage.warning('请填写名称、租户、券商与 master 账户')
    return
  }
  const dealTypes = String(connForm.deal_types_text || '2').split(/[,，\s]+/).filter(Boolean).map((x) => parseInt(x, 10)).filter((n) => Number.isInteger(n))
  const payload = {
    name: connForm.name.trim(), kind: connForm.kind, tenant_id: connForm.tenant_id, broker_id: connForm.broker_id,
    master_account: connForm.master_account.trim(), mt5_server: connForm.mt5_server.trim(), fee_rate: String(connForm.fee_rate || '0.20').trim(),
    comment_regex: connForm.comment_regex, investor_login_regex: connForm.investor_login_regex,
    deal_types: dealTypes.length ? dealTypes : [2], hwm_flag: connForm.hwm_flag, enabled: connForm.enabled, note: connForm.note,
  }
  saving.value = true
  try {
    if (connForm.id) {
      await api.patch(`/platform/connections/${connForm.id}`, payload)
      ElMessage.success('接入实例已保存（connector 下次拉取配置即生效）')
    } else {
      const r = await api.post('/platform/connections', { ...payload, issue_key: connForm.issue_key })
      if (r.data.api_key) showKey('接入实例已创建 · API Key 明文只显示一次', r.data.api_key)
      else ElMessage.success('接入实例已创建（未签发凭证）')
    }
    connDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function rotateKey(row) {
  try {
    await ElMessageBox.confirm(`轮换「${row.name}」的 API Key？旧 Key 会立即吊销，使用旧 Key 的 connector 将无法连接。`, '确认轮换密钥', { type: 'warning' })
  } catch (e) { return }
  try {
    const r = await api.post(`/platform/connections/${row.id}/rotate-key`)
    showKey('新 API Key 明文只显示一次（旧 Key 已吊销）', r.data.key)
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function toggleConn(row) {
  try {
    await api.patch(`/platform/connections/${row.id}`, { enabled: !row.enabled })
    ElMessage.success(row.enabled ? '已停用（connector 拉取配置将返回 403）' : '已启用')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeConn(row) {
  try {
    await ElMessageBox.confirm(`删除接入实例「${row.name}」？绑定的 API 凭证会同时吊销。`, '确认删除', { type: 'warning' })
  } catch (e) { return }
  try {
    await api.delete(`/platform/connections/${row.id}`)
    ElMessage.success('已删除，绑定凭证已吊销')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

function openBroker(row) {
  Object.assign(bForm, row
    ? { id: row.id, name: row.name, code: row.code, logo_url: row.logo_url, website: row.website, access_modes: [...row.access_modes], status: row.status, description: row.description, sort_order: row.sort_order }
    : { id: null, name: '', code: '', logo_url: '', website: '', access_modes: ['mt5'], status: 'enabled', description: '', sort_order: 0 })
  bDlg.value = true
}

async function saveBroker() {
  if (!bForm.name.trim() || !bForm.code.trim()) {
    ElMessage.warning('请填写名称和编码')
    return
  }
  const payload = {
    name: bForm.name.trim(), code: bForm.code.trim(), logo_url: bForm.logo_url.trim(), website: bForm.website.trim(),
    access_modes: bForm.access_modes, status: bForm.status, description: bForm.description, sort_order: bForm.sort_order || 0,
  }
  saving.value = true
  try {
    if (bForm.id) await api.patch(`/platform/brokers/${bForm.id}`, payload)
    else await api.post('/platform/brokers', payload)
    ElMessage.success('券商已保存')
    bDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function toggleBroker(row) {
  try {
    await api.patch(`/platform/brokers/${row.id}`, { status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    ElMessage.success(row.status === 'enabled' ? '已停用（三端隐藏）' : '已启用（三端可见）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeBroker(row) {
  try {
    await ElMessageBox.confirm(`删除券商「${row.name}」？删除后不可恢复（历史结算单里的券商文本不受影响）。`, '确认删除', { type: 'warning' })
  } catch (e) {
    return
  }
  try {
    await api.delete(`/platform/brokers/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

function openExchange(row) {
  Object.assign(eForm, row
    ? { id: row.id, name: row.name, code: row.code, logo_url: row.logo_url, website: row.website, payout_chains: [...row.payout_chains], status: row.status, description: row.description, sort_order: row.sort_order }
    : { id: null, name: '', code: '', logo_url: '', website: '', payout_chains: ['TRC20', 'ERC20', 'BEP20'], status: 'enabled', description: '', sort_order: 0 })
  eDlg.value = true
}

async function saveExchange() {
  if (!eForm.name.trim() || !eForm.code.trim()) {
    ElMessage.warning('请填写名称和编码')
    return
  }
  const payload = {
    name: eForm.name.trim(), code: eForm.code.trim(), logo_url: eForm.logo_url.trim(), website: eForm.website.trim(),
    payout_chains: eForm.payout_chains, status: eForm.status, description: eForm.description, sort_order: eForm.sort_order || 0,
  }
  saving.value = true
  try {
    if (eForm.id) await api.patch(`/platform/exchanges/${eForm.id}`, payload)
    else await api.post('/platform/exchanges', payload)
    ElMessage.success('交易所已保存')
    eDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function toggleExchange(row) {
  try {
    await api.patch(`/platform/exchanges/${row.id}`, { status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    ElMessage.success(row.status === 'enabled' ? '已停用（三端隐藏）' : '已启用（三端可见）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeExchange(row) {
  try {
    await ElMessageBox.confirm(`删除交易所「${row.name}」？删除后不可恢复。`, '确认删除', { type: 'warning' })
  } catch (e) {
    return
  }
  try {
    await api.delete(`/platform/exchanges/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

onMounted(load)
</script>

<style scoped>
.cat-logo {
  width: 32px;
  height: 32px;
  border-radius: 6px;
  object-fit: contain;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  vertical-align: middle;
}
.cat-logo-fallback {
  background: #eef2f7;
  color: #4a5a6a;
  font-weight: 600;
}
.mono { font-family: monospace; }
.snippet { background: #f7f9fb; border-radius: 6px; padding: 10px; font-size: 12px; line-height: 1.5; margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
