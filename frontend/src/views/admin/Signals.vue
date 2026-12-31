<template>
  <el-card>
    <div class="bar">
      <h3>信号源管理</h3>
      <span class="muted">仅平台超管可上架；上架后全平台团队长 / 会员在「信号源广场」可见；会员点按钮跳转券商 PAMM 分享链接</span>
    </div>
    <div class="bar">
      <span class="muted">共 {{ rows.length }} 个信号源</span>
      <span>
        <el-button :loading="recomputingAll" @click="recomputeAll">全部重算业绩</el-button>
        <el-button type="primary" @click="openForm()">新增信号源</el-button>
      </span>
    </div>
    <el-table :data="rows" v-loading="loading" stripe size="small">
      <el-table-column prop="sort_order" label="排序" width="64" />
      <el-table-column label="名称" min-width="180">
        <template #default="{ row }">
          <div style="display: flex; align-items: center; gap: 8px">
            <img v-if="row.logo_url" :src="row.logo_url" alt="" class="sig-logo" />
            <span v-else class="sig-logo sig-logo-fallback">{{ row.name.slice(0, 1) }}</span>
            <div>
              <div>{{ row.name }}</div>
              <div class="muted">{{ row.code }}</div>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="STATUS_TAG[row.status] || 'info'" size="small">{{ STATUS_LABEL[row.status] || row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="券商" width="130">
        <template #default="{ row }">{{ row.broker ? row.broker.name : '—' }}</template>
      </el-table-column>
      <el-table-column label="风险" width="74">
        <template #default="{ row }">
          <el-tag :type="RISK_TAG[row.risk_level] || 'info'" size="small" effect="plain">{{ RISK_LABEL[row.risk_level] || row.risk_level }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="strategy_type" label="策略" width="100" />
      <el-table-column label="业绩来源" width="90">
        <template #default="{ row }">{{ STATS_SOURCE_LABEL[row.stats_source] || row.stats_source }}</template>
      </el-table-column>
      <el-table-column label="分成%" width="76">
        <template #default="{ row }">{{ Number(row.platform_share_pct || 0) }}%</template>
      </el-table-column>
      <el-table-column label="PAMM 链接" min-width="160">
        <template #default="{ row }">
          <a v-if="row.pamm_url" :href="row.pamm_url" target="_blank" rel="noopener noreferrer">{{ row.pamm_url }}</a>
          <span v-else class="muted">未填写</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="290" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openForm(row)">编辑</el-button>
          <el-button size="small" link @click="router.push(`/signals/${row.id}`)">详情</el-button>
          <el-button size="small" link type="success" @click="recompute(row)">重算业绩</el-button>
          <el-button v-if="row.status === 'draft' || row.status === 'offline'" size="small" link type="success" @click="quickStatus(row, 'raising')">上架</el-button>
          <el-button v-else size="small" link type="warning" @click="quickStatus(row, 'offline')">下线</el-button>
          <el-button size="small" link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dlg" :title="form.id ? '编辑信号源' : '新增信号源'" width="720px" top="4vh">
      <el-form :model="form" label-width="110px">
        <el-divider content-position="left">基本信息</el-divider>
        <el-form-item label="名称" required><el-input v-model="form.name" maxlength="80" placeholder="如 山海稳健 1 号" /></el-form-item>
        <el-form-item label="编号" required><el-input v-model="form.code" maxlength="40" placeholder="小写字母/数字/_/-，如 zfx-alpha-1" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 200px">
            <el-option v-for="(label, key) in STATUS_LABEL" :key="key" :label="label" :value="key" />
          </el-select>
          <span class="muted" style="margin-left: 10px">草稿 / 已下线仅后台可见；上架需先选券商并填 PAMM 链接</span>
        </el-form-item>
        <el-form-item label="提供方">
          <el-select v-model="form.provider" style="width: 140px">
            <el-option label="平台自营" value="platform" />
            <el-option label="第三方" value="third_party" />
            <el-option value="other" label="其他" />
          </el-select>
          <el-input v-model="form.provider_name" maxlength="80" placeholder="提供方名称（可选，如 XX 资管）" style="width: 240px; margin-left: 10px" />
        </el-form-item>
        <el-form-item label="Logo 地址"><el-input v-model="form.logo_url" maxlength="500" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="一句话简介"><el-input v-model="form.summary" maxlength="300" /></el-form-item>
        <el-form-item label="详细介绍"><el-input v-model="form.description" type="textarea" :rows="3" maxlength="4000" /></el-form-item>

        <el-divider content-position="left">对接与跳转</el-divider>
        <el-form-item label="所属券商">
          <el-select v-model="form.broker_id" clearable filterable placeholder="选择券商（来自接入管理）" style="width: 260px">
            <el-option v-for="b in brokers" :key="b.id" :label="b.status === 'enabled' ? b.name : `${b.name}（已停用）`" :value="b.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="master 账户"><el-input v-model="form.master_account" maxlength="64" placeholder="券商 master 账户（步骤 3 按它聚合业绩）" /></el-form-item>
        <el-form-item label="PAMM 链接" required>
          <el-input v-model="form.pamm_url" maxlength="500" placeholder="券商 PAMM 系统分享链接 https://…（会员点「选择该信号源」直接跳转）" />
        </el-form-item>
        <el-form-item label="公告"><el-input v-model="form.notice" type="textarea" :rows="2" maxlength="4000" /></el-form-item>

        <el-divider content-position="left">策略与门槛</el-divider>
        <el-form-item label="策略类型"><el-input v-model="form.strategy_type" maxlength="40" placeholder="如 趋势 / 网格 / 套利 / 多策略" /></el-form-item>
        <el-form-item label="交易品种">
          <el-select v-model="form.symbols" multiple filterable allow-create default-first-option :reserve-keyword="false" placeholder="输入后回车添加，如 XAUUSD" style="width: 100%">
            <el-option v-for="x in form.symbols" :key="x" :label="x" :value="x" />
          </el-select>
        </el-form-item>
        <el-form-item label="风险等级">
          <el-radio-group v-model="form.risk_level">
            <el-radio value="low">低</el-radio>
            <el-radio value="medium">中</el-radio>
            <el-radio value="high">高</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="运行起始日"><el-input v-model="form.start_date" maxlength="10" placeholder="YYYY-MM-DD（可留空）" style="width: 200px" /></el-form-item>
        <el-form-item label="最低跟随金额"><el-input v-model="form.min_follow_amount" maxlength="20" placeholder="如 500（USDT）" style="width: 200px" /></el-form-item>
        <el-form-item label="费用说明"><el-input v-model="form.fee_note" maxlength="300" placeholder="如 盈利分成按券商 PAMM 协议" /></el-form-item>
        <el-form-item label="标签">
          <el-select v-model="form.tags" multiple filterable allow-create default-first-option :reserve-keyword="false" placeholder="输入后回车添加" style="width: 100%">
            <el-option v-for="x in form.tags" :key="x" :label="x" :value="x" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序"><el-input-number v-model="form.sort_order" :min="-9999" :max="9999" /></el-form-item>

        <el-divider content-position="left">信号源分成（从平台 20% 服务费中单列，线下结算）</el-divider>
        <el-form-item label="分成比例">
          <el-input v-model="form.platform_share_pct" style="width: 160px" placeholder="0" />
          <span class="muted" style="margin-left: 10px">占平台 20% 服务费的百分比（0~100）；0 = 不分成；改完到「信号源分成」页重算该周期</span>
        </el-form-item>

        <el-divider content-position="left">业绩（自动按结算流水计算；人工录入作为兜底）</el-divider>
        <el-form-item label="基准资金">
          <el-input v-model="form.base_capital" style="width: 200px" placeholder="10000" />
          <span class="muted" style="margin-left: 10px">收益率 = 盈亏 ÷ 基准资金；默认 10000</span>
        </el-form-item>
        <p class="muted" style="font-size: 12px; margin: 0 0 10px 110px">以下业绩项可人工填写兜底（留空 = 暂不展示）；流水导入或点「重算业绩」时会被自动计算结果覆盖。</p>
        <el-row :gutter="12">
          <el-col :span="8"><el-form-item label="累计收益率%"><el-input v-model="form.stat_return_total" placeholder="如 12.5" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="近1月%"><el-input v-model="form.stat_return_1m" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="近3月%"><el-input v-model="form.stat_return_3m" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="近6月%"><el-input v-model="form.stat_return_6m" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="近12月%"><el-input v-model="form.stat_return_12m" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="最大回撤%"><el-input v-model="form.stat_max_drawdown" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="胜率%"><el-input v-model="form.stat_win_rate" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="运行天数"><el-input v-model="form.stat_running_days" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="跟单人数"><el-input v-model="form.stat_followers" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="跟单规模"><el-input v-model="form.stat_aum" placeholder="USDT" /></el-form-item></el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'

const STATUS_LABEL = { draft: '草稿', raising: '募集中', running: '运行中', paused: '暂停', offline: '已下线' }
const STATUS_TAG = { draft: 'info', raising: 'warning', running: 'success', paused: 'warning', offline: 'info' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }
const RISK_TAG = { low: 'success', medium: 'warning', high: 'danger' }
const STATS_SOURCE_LABEL = { none: '无', manual: '人工录入', auto: '自动计算' }
const STAT_KEYS = [
  'stat_return_total', 'stat_return_1m', 'stat_return_3m', 'stat_return_6m', 'stat_return_12m',
  'stat_max_drawdown', 'stat_win_rate', 'stat_running_days', 'stat_followers', 'stat_aum',
]

const router = useRouter()
const rows = ref([])
const brokers = ref([])
const loading = ref(false)
const saving = ref(false)
const recomputingAll = ref(false)
const dlg = ref(false)

const emptyForm = () => ({
  id: null, name: '', code: '', status: 'draft', broker_id: null, master_account: '', pamm_url: '', logo_url: '',
  provider: 'platform', provider_name: '', strategy_type: '', symbols: [], risk_level: 'medium', start_date: '',
  min_follow_amount: '0', fee_note: '', summary: '', description: '', notice: '', tags: [], sort_order: 0, base_capital: '10000', platform_share_pct: '0',
  stat_return_total: '', stat_return_1m: '', stat_return_3m: '', stat_return_6m: '', stat_return_12m: '',
  stat_max_drawdown: '', stat_win_rate: '', stat_running_days: '', stat_followers: '', stat_aum: '',
})
const form = reactive(emptyForm())

async function load() {
  loading.value = true
  try {
    const [s, b] = await Promise.all([api.get('/platform/signals'), api.get('/platform/brokers')])
    rows.value = s.data
    brokers.value = b.data
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

function openForm(row) {
  Object.assign(form, emptyForm())
  if (row) {
    Object.assign(form, {
      id: row.id, name: row.name, code: row.code, status: row.status, broker_id: row.broker_id, master_account: row.master_account,
      pamm_url: row.pamm_url, logo_url: row.logo_url, provider: row.provider, provider_name: row.provider_name,
      strategy_type: row.strategy_type, symbols: [...row.symbols], risk_level: row.risk_level, start_date: row.start_date,
      min_follow_amount: row.min_follow_amount, fee_note: row.fee_note, summary: row.summary, description: row.description,
      notice: row.notice, tags: [...row.tags], sort_order: row.sort_order, base_capital: row.base_capital ?? '10000', platform_share_pct: row.platform_share_pct ?? '0',
      stat_return_total: row.stats.return_total ?? '', stat_return_1m: row.stats.return_1m ?? '',
      stat_return_3m: row.stats.return_3m ?? '', stat_return_6m: row.stats.return_6m ?? '',
      stat_return_12m: row.stats.return_12m ?? '', stat_max_drawdown: row.stats.max_drawdown ?? '',
      stat_win_rate: row.stats.win_rate ?? '', stat_running_days: row.stats.running_days ?? '',
      stat_followers: row.stats.followers ?? '', stat_aum: row.stats.aum ?? '',
    })
  }
  dlg.value = true
}

function buildPayload() {
  const p = {
    name: form.name.trim(), code: form.code.trim(), status: form.status, broker_id: form.broker_id || null,
    master_account: form.master_account.trim(), pamm_url: form.pamm_url.trim(), logo_url: form.logo_url.trim(),
    provider: form.provider, provider_name: form.provider_name.trim(), strategy_type: form.strategy_type.trim(),
    symbols: form.symbols, risk_level: form.risk_level, start_date: form.start_date.trim(),
    min_follow_amount: String(form.min_follow_amount || '0').trim() || '0', fee_note: form.fee_note,
    summary: form.summary, description: form.description, notice: form.notice, tags: form.tags,
    sort_order: form.sort_order || 0, base_capital: String(form.base_capital || '10000').trim() || '10000',
    platform_share_pct: String(form.platform_share_pct || '0').trim() || '0',
  }
  for (const k of STAT_KEYS) {
    const v = form[k]
    p[k] = v === '' || v === null || v === undefined ? null : String(v).trim()
  }
  return p
}

async function save() {
  if (!form.name.trim() || !form.code.trim()) {
    ElMessage.warning('请填写名称和编号')
    return
  }
  saving.value = true
  try {
    const payload = buildPayload()
    if (form.id) await api.patch(`/platform/signals/${form.id}`, payload)
    else await api.post('/platform/signals', payload)
    ElMessage.success('信号源已保存')
    dlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function quickStatus(row, status) {
  if (status === 'raising') {
    try {
      await ElMessageBox.confirm(`上架「${row.name}」？上架后全平台团队长与会员都能在信号源广场看到。`, '确认上架', { type: 'warning' })
    } catch (e) { return }
  }
  try {
    await api.patch(`/platform/signals/${row.id}`, { status })
    ElMessage.success(status === 'raising' ? '已上架' : '已下线（三端隐藏）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function recompute(row) {
  try {
    const r = await api.post(`/platform/signals/${row.id}/recompute-stats`)
    const n = (r.data.equity_curve || []).length
    ElMessage.success(`业绩已自动重算：${n} 个周期，跟单人数 ${r.data.stats.followers ?? '—'}，累计收益 ${r.data.stats.return_total ?? '—'}%`)
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function recomputeAll() {
  recomputingAll.value = true
  try {
    const r = await api.post('/platform/signals/recompute-stats')
    ElMessage.success(`已重算 ${r.data.computed} / ${r.data.total} 个信号源（无匹配流水的跳过，人工录入保持不变）`)
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    recomputingAll.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`删除信号源「${row.name}」？删除后不可恢复（建议用「下线」保留记录）。`, '确认删除', { type: 'warning' })
  } catch (e) { return }
  try {
    await api.delete(`/platform/signals/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

onMounted(load)
</script>

<style scoped>
.sig-logo { width: 30px; height: 30px; border-radius: 6px; object-fit: contain; flex: none; }
.sig-logo-fallback { display: inline-flex; align-items: center; justify-content: center; background: #eef2f7; color: #4a5a6a; font-weight: 600; }
</style>
