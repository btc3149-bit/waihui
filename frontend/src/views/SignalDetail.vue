<template>
  <div v-loading="loading">
    <el-card v-if="s" style="margin-bottom: 16px">
      <div class="bar">
        <el-button size="small" @click="goBack">← 返回</el-button>
        <div style="flex: 1"></div>
        <a v-if="s.pamm_url" :href="s.pamm_url" target="_blank" rel="noopener noreferrer" style="text-decoration: none">
          <el-button type="primary">选择该信号源（前往券商 PAMM ↗）</el-button>
        </a>
      </div>
      <div class="sd-head">
        <img v-if="s.logo_url" :src="s.logo_url" alt="" class="sd-logo" />
        <span v-else class="sd-logo sd-logo-fallback">{{ s.name.slice(0, 1) }}</span>
        <div class="sd-title">
          <div class="sd-name">{{ s.name }}</div>
          <div class="sd-tags">
            <el-tag :type="STATUS_TAG[s.status] || 'info'" size="small" style="margin-right: 6px">{{ STATUS_LABEL[s.status] || s.status }}</el-tag>
            <el-tag :type="RISK_TAG[s.risk_level]" size="small" effect="plain" style="margin-right: 6px">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</el-tag>
            <el-tag v-if="s.broker" size="small" type="info" style="margin-right: 6px">{{ s.broker.name }}</el-tag>
            <el-tag v-for="t in s.tags" :key="t" size="small" style="margin-right: 4px">{{ t }}</el-tag>
          </div>
          <div class="muted" style="margin-top: 6px">{{ s.summary || '—' }}</div>
        </div>
      </div>
    </el-card>

    <template v-if="s">
      <el-card style="margin-bottom: 16px" header="基本情况">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="编号">{{ s.code }}</el-descriptions-item>
          <el-descriptions-item label="提供方">{{ providerText }}</el-descriptions-item>
          <el-descriptions-item label="所属券商">
            <template v-if="s.broker">
              {{ s.broker.name }}
              <a v-if="s.broker.website" :href="s.broker.website" target="_blank" rel="noopener noreferrer" style="margin-left: 8px">官网 ↗</a>
            </template>
            <span v-else>—</span>
          </el-descriptions-item>
          <el-descriptions-item label="master 账户">{{ s.master_account || '—' }}</el-descriptions-item>
          <el-descriptions-item label="策略类型">{{ s.strategy_type || '—' }}</el-descriptions-item>
          <el-descriptions-item label="交易品种">
            <template v-if="s.symbols.length">
              <el-tag v-for="x in s.symbols" :key="x" size="small" style="margin-right: 4px">{{ x }}</el-tag>
            </template>
            <span v-else>—</span>
          </el-descriptions-item>
          <el-descriptions-item label="运行起始日">{{ s.start_date || '—' }}</el-descriptions-item>
          <el-descriptions-item label="最低跟随金额">{{ fmt(s.min_follow_amount) }} USDT</el-descriptions-item>
          <el-descriptions-item label="费用说明" :span="2">{{ s.fee_note || '—' }}</el-descriptions-item>
          <el-descriptions-item label="风险等级">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ STATUS_LABEL[s.status] || s.status }}</el-descriptions-item>
          <el-descriptions-item label="详细介绍" :span="2">
            <div style="white-space: pre-wrap; overflow-wrap: anywhere">{{ s.description || '—' }}</div>
          </el-descriptions-item>
          <el-descriptions-item label="公告" :span="2">
            <div style="white-space: pre-wrap; overflow-wrap: anywhere">{{ s.notice || '—' }}</div>
          </el-descriptions-item>
        </el-descriptions>
      </el-card>

      <el-card style="margin-bottom: 16px">
        <template #header>
          <span>业绩表现</span>
          <span class="muted" style="margin-left: 10px; font-size: 12px">{{ statsNote }}</span>
        </template>
        <template v-if="s.has_stats">
          <div class="sd-stats">
            <div v-for="m in metrics" :key="m.label" class="sd-stat">
              <div class="sd-stat-label">{{ m.label }}</div>
              <div class="sd-stat-val" :class="m.cls">{{ m.value }}</div>
            </div>
          </div>
          <p v-if="s.stats_source === 'manual'" class="muted" style="margin-top: 10px; font-size: 12px">
            以上业绩为平台人工录入，仅供参考。
          </p>
          <p v-else-if="s.stats_source === 'auto'" class="muted" style="margin-top: 10px; font-size: 12px">
            业绩由系统按信号源绑定的券商 + master 账户对应的结算流水自动聚合（跨租户），收益率以基准资金 {{ fmt(s.base_capital) }} USDT 为分母，仅供参考。
          </p>

          <template v-if="curve.length > 1">
            <h4 style="margin: 18px 0 8px">净值曲线</h4>
            <div class="curve-wrap">
              <svg :viewBox="`0 0 ${CHART_W} ${CHART_H}`" preserveAspectRatio="none" class="curve-svg">
                <line x1="0" :y1="oneY" :x2="CHART_W" :y2="oneY" stroke="#d6dde6" stroke-dasharray="4 4" stroke-width="1" />
                <polyline :points="polyPoints" fill="none" stroke="#409eff" stroke-width="2" vector-effect="non-scaling-stroke" />
                <circle v-for="(p, i) in chartPts" :key="i" :cx="p.x" :cy="p.y" r="2.5" fill="#409eff" />
              </svg>
              <div class="curve-axis">
                <span>{{ curve[0].period }}</span>
                <span>基准 1.0000</span>
                <span>{{ curve[curve.length - 1].period }}</span>
              </div>
            </div>
            <el-table :data="curve" size="small" border max-height="240" style="margin-top: 8px">
              <el-table-column prop="period" label="周期" width="100" />
              <el-table-column label="当期盈亏"><template #default="{ row }">{{ fmt(row.pnl) }}</template></el-table-column>
              <el-table-column label="当期收益率"><template #default="{ row }"><span :class="retClass(row.return_pct)">{{ pct(row.return_pct) }}</span></template></el-table-column>
              <el-table-column label="期末净值"><template #default="{ row }">{{ fmt(row.nav) }}</template></el-table-column>
            </el-table>
          </template>
          <p v-else-if="curve.length === 1" class="muted" style="margin-top: 10px; font-size: 12px">
            目前仅 1 个周期（{{ curve[0].period }}）流水，至少 2 个周期后展示净值曲线。
          </p>
        </template>
        <el-empty v-else description="业绩数据待接入（后续按接入的 MT5/PAMM 结算流水自动计算）" :image-size="60" />
      </el-card>
    </template>

    <el-result v-else-if="!loading" icon="warning" title="信号源不存在或未上架" sub-title="可能已下线，请返回信号源广场查看其他信号源">
      <template #extra><el-button type="primary" @click="goBack">返回</el-button></template>
    </el-result>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { fmt, fmtTime } from '../store'

const STATUS_LABEL = { raising: '募集中', running: '运行中', paused: '暂停', offline: '已下线', draft: '草稿' }
const STATUS_TAG = { raising: 'warning', running: 'success', paused: 'info', offline: 'info', draft: 'info' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }
const RISK_TAG = { low: 'success', medium: 'warning', high: 'danger' }
const PROVIDER_LABEL = { platform: '平台自营', third_party: '第三方', other: '其他' }

const route = useRoute()
const router = useRouter()
const s = ref(null)
const loading = ref(false)

const CHART_W = 600
const CHART_H = 160
const curve = computed(() => (s.value && Array.isArray(s.value.equity_curve) ? s.value.equity_curve : []))
const chartPts = computed(() => {
  const c = curve.value
  if (!c.length) return []
  const navs = c.map((x) => Number(x.nav))
  let lo = Math.min(...navs, 1)
  let hi = Math.max(...navs, 1)
  if (hi === lo) { hi = lo + 0.01; lo = lo - 0.01 }
  const pad = (hi - lo) * 0.12
  lo -= pad; hi += pad
  const n = c.length
  return c.map((x, i) => ({
    x: n === 1 ? CHART_W / 2 : (i / (n - 1)) * (CHART_W - 12) + 6,
    y: CHART_H - ((Number(x.nav) - lo) / (hi - lo)) * (CHART_H - 16) - 8,
  }))
})
const polyPoints = computed(() => chartPts.value.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' '))
const oneY = computed(() => {
  const c = curve.value
  if (!c.length) return CHART_H - 8
  const navs = c.map((x) => Number(x.nav))
  let lo = Math.min(...navs, 1)
  let hi = Math.max(...navs, 1)
  if (hi === lo) { hi = lo + 0.01; lo = lo - 0.01 }
  const pad = (hi - lo) * 0.12
  lo -= pad; hi += pad
  return CHART_H - ((1 - lo) / (hi - lo)) * (CHART_H - 16) - 8
})

const providerText = computed(() => {
  if (!s.value) return '—'
  const base = PROVIDER_LABEL[s.value.provider] || s.value.provider
  return s.value.provider_name ? `${base} · ${s.value.provider_name}` : base
})

function pct(v) {
  if (v === null || v === undefined || v === '') return '—'
  return `${fmt(v)}%`
}
function retClass(v) {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  if (!Number.isFinite(n) || n === 0) return ''
  return n > 0 ? 'up' : 'down'
}

const metrics = computed(() => {
  if (!s.value) return []
  const st = s.value.stats
  return [
    { label: '累计收益率', value: pct(st.return_total), cls: retClass(st.return_total) },
    { label: '近 1 月', value: pct(st.return_1m), cls: retClass(st.return_1m) },
    { label: '近 3 月', value: pct(st.return_3m), cls: retClass(st.return_3m) },
    { label: '近 6 月', value: pct(st.return_6m), cls: retClass(st.return_6m) },
    { label: '近 12 月', value: pct(st.return_12m), cls: retClass(st.return_12m) },
    { label: '最大回撤', value: pct(st.max_drawdown), cls: '' },
    { label: '胜率', value: pct(st.win_rate), cls: '' },
    { label: '运行天数', value: st.running_days ?? '—', cls: '' },
    { label: '跟单人数', value: st.followers ?? '—', cls: '' },
    { label: '跟单规模（USDT）', value: st.aum != null ? fmt(st.aum) : '—', cls: '' },
  ]
})

const statsNote = computed(() => {
  if (!s.value) return ''
  if (s.value.stats_source === 'auto') return `自动计算（按结算流水聚合）${s.value.stats_updated_at ? ' · 更新于 ' + fmtTime(s.value.stats_updated_at) : ''}`
  if (s.value.stats_source === 'manual') return `人工录入${s.value.stats_updated_at ? ' · 更新于 ' + fmtTime(s.value.stats_updated_at) : ''}`
  return ''
})

function goBack() {
  if (window.history.length > 1) router.back()
  else router.push('/')
}

onMounted(async () => {
  loading.value = true
  try {
    s.value = (await api.get(`/catalog/signals/${route.params.id}`)).data
  } catch (e) {
    if (!(e && e.response && e.response.status === 404)) ElMessage.error(errMsg(e))
    s.value = null
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.sd-head { display: flex; align-items: flex-start; gap: 14px; margin-top: 12px; }
.sd-logo { width: 56px; height: 56px; border-radius: 10px; object-fit: contain; flex: none; }
.sd-logo-fallback {
  display: inline-flex; align-items: center; justify-content: center;
  background: #eef2f7; color: #4a5a6a; font-weight: 600; font-size: 24px;
}
.sd-title { min-width: 0; }
.sd-name { font-weight: 600; font-size: 20px; margin-bottom: 6px; overflow-wrap: anywhere; }
.sd-tags { margin-bottom: 4px; }
.sd-stats { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }
@media (max-width: 900px) { .sd-stats { grid-template-columns: repeat(2, 1fr); } }
.sd-stat { background: #f7f9fb; border-radius: 6px; padding: 10px; text-align: center; }
.sd-stat-label { font-size: 12px; color: #8a95a3; margin-bottom: 4px; }
.sd-stat-val { font-size: 16px; font-weight: 600; overflow-wrap: anywhere; }
.sd-stat-val.up { color: #e34d4d; }
.sd-stat-val.down { color: #2f9e44; }
.curve-wrap { background: #f7f9fb; border-radius: 6px; padding: 10px 10px 6px; }
.curve-svg { width: 100%; height: 160px; display: block; }
.curve-axis { display: flex; justify-content: space-between; font-size: 12px; color: #8a95a3; margin-top: 4px; }
.up { color: #e34d4d; }
.down { color: #2f9e44; }
</style>
