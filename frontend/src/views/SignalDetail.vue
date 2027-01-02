<template>
  <div class="page">
    <!-- 加载态 -->
    <template v-if="loading">
      <div class="sk-block" style="height: 96px"></div>
      <div class="stat-grid">
        <div v-for="i in 4" :key="i" class="stat">
          <div class="sk sk-line" style="width: 46%"></div>
          <div class="sk" style="width: 64%; height: 22px; margin-top: 10px"></div>
        </div>
      </div>
      <div class="sk-block" style="height: 200px"></div>
    </template>

    <template v-else-if="s">
      <!-- 结论区 -->
      <div class="page-head">
        <div class="sd-head">
          <img v-if="s.logo_url" :src="s.logo_url" alt="" class="sd-logo" />
          <span v-else class="sd-logo sd-logo-fb">{{ initialOf(s.name) }}</span>
          <div class="sd-headmain">
            <h1 class="page-title">{{ s.name }}</h1>
            <div class="sd-tags">
              <span class="chip" :class="statusChip(s.status)">{{ STATUS_LABEL[s.status] || s.status }}</span>
              <span class="chip" :class="riskChip(s.risk_level)">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</span>
              <span v-if="s.broker" class="chip">{{ s.broker.name }}</span>
              <span v-if="s.broker" class="chip" :class="s.followable ? 'is-ok' : 'is-info'">{{ s.followable ? '合作券商 · 可跟单' : '仅业绩展示' }}</span>
              <span v-if="s.history_source === 'imported_verified'" class="chip is-ok">历史导入 · 已核验</span>
              <span v-else-if="s.history_source === 'imported_unverified'" class="chip is-warn">历史导入 · 待核验</span>
              <span v-for="t in s.tags || []" :key="t" class="chip">{{ t }}</span>
            </div>
            <p class="page-desc">{{ s.summary || '—' }}</p>
          </div>
        </div>
        <div class="page-actions">
          <el-button @click="goBack">返回</el-button>
          <el-button v-if="canInteract" plain @click="openReport">举报</el-button>
          <a
            v-if="s.pamm_url && s.followable"
            class="pamm-link"
            :href="s.pamm_url"
            target="_blank"
            rel="noopener noreferrer"
            @click="onFollowClick"
          >
            <el-button type="primary">
              选择该信号源（前往券商 PAMM）<AppIcon name="link" :size="14" />
            </el-button>
          </a>
        </div>
      </div>

      <el-alert
        v-if="!s.stats_locked && s.followable === false"
        type="info"
        :closable="false"
        show-icon
        class="lock-alert"
      >
        <template #title>
          <span>该信号业绩来自非合作券商（{{ s.broker?.name || '—' }}），仅作业绩展示；跟单执行与收益分成需在平台合作券商环境下进行。</span>
          <el-button size="small" type="primary" plain class="lock-btn" @click="onCooperationContact">合作开户咨询</el-button>
        </template>
      </el-alert>

      <el-alert
        v-if="s.history_source === 'imported_unverified'"
        type="warning"
        :closable="false"
        show-icon
        class="lock-alert"
      >
        <template #title>
          <span>该信号的部分历史业绩由作者上传对账单导入，尚未经平台人工核验，仅供展示参考；核验通过后会亮出「历史导入 · 已核验」标识。</span>
        </template>
      </el-alert>

      <el-alert v-if="s.stats_locked" type="warning" :closable="false" show-icon class="lock-alert">
        <template #title>
          <span>你尚未签署《信号广场风险揭示书》：当前只展示目录级信息，业绩数字、净值曲线与跟单链接已隐藏。</span>
          <el-button size="small" type="primary" class="lock-btn" @click="goDisclosure">阅读并签署</el-button>
        </template>
      </el-alert>

      <!-- 关键指标 -->
      <div v-if="s.has_stats && s.stats" class="stat-grid">
        <StatTile
          v-for="t in keyTiles"
          :key="t.label"
          :label="t.label"
          :value="t.value"
          :hint="t.hint"
          :tone="t.tone"
        />
      </div>

      <!-- 业绩表现 -->
      <SectionCard title="业绩表现" :desc="statsNote">
        <template v-if="s.has_stats">
          <div v-if="detailMetrics.length" class="metric-grid">
            <div v-for="m in detailMetrics" :key="m.key" class="metric-cell">
              <div class="metric-label">{{ m.label }}</div>
              <div class="metric-val num" :class="m.cls">{{ m.value }}</div>
            </div>
          </div>
          <p v-if="s.stats_source === 'manual'" class="note">
            以上业绩为平台人工录入，仅供参考。
          </p>
          <p v-else-if="s.stats_source === 'auto'" class="note">
            业绩由系统按信号源绑定的券商 + master 账户对应的结算流水自动聚合（跨租户），收益率以基准资金
            {{ fmt(s.base_capital) }} USDT 为分母，仅供参考。
          </p>
        </template>
        <EmptyState
          v-else
          title="业绩数据待接入"
          desc="后续按接入的 MT5/PAMM 结算流水自动计算。"
        />
      </SectionCard>

      <!-- 净值曲线 -->
      <SectionCard v-if="s.has_stats && curve.length" title="净值曲线" desc="基准 1.0000 为虚线参考">
        <template v-if="curve.length > 1">
          <div class="curve-wrap">
            <svg :viewBox="`0 0 ${CHART_W} ${CHART_H}`" preserveAspectRatio="none" class="curve-svg">
              <line
                x1="0"
                :y1="oneY"
                :x2="CHART_W"
                :y2="oneY"
                class="curve-base"
                stroke-dasharray="4 4"
                stroke-width="1"
              />
              <polyline
                :points="polyPoints"
                class="curve-line"
                fill="none"
                stroke-width="2"
                vector-effect="non-scaling-stroke"
              />
              <circle v-for="(p, i) in chartPts" :key="i" :cx="p.x" :cy="p.y" r="2.5" class="curve-dot" />
            </svg>
            <div class="curve-axis num">
              <span>{{ curve[0].period }}</span>
              <span>基准 1.0000</span>
              <span>{{ curve[curve.length - 1].period }}</span>
            </div>
          </div>

          <div class="table-wrap curve-table">
            <el-table :data="curve" size="small" border max-height="240">
              <el-table-column prop="period" label="周期" width="100">
                <template #default="{ row }"><span class="num">{{ row.period }}</span></template>
              </el-table-column>
              <el-table-column label="当期盈亏" min-width="120" align="right">
                <template #default="{ row }"><span class="num">{{ fmt(row.pnl) }}</span></template>
              </el-table-column>
              <el-table-column label="当期收益率" min-width="120" align="right">
                <template #default="{ row }">
                  <span class="num" :class="retClass(row.return_pct)">{{ pct(row.return_pct) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="期末净值" min-width="120" align="right">
                <template #default="{ row }"><span class="num">{{ fmt(row.nav) }}</span></template>
              </el-table-column>
            </el-table>
          </div>
        </template>
        <p v-else class="note">
          目前仅 1 个周期（{{ curve[0].period }}）流水，至少 2 个周期后展示净值曲线。
        </p>
      </SectionCard>

      <!-- 基本情况 -->
      <SectionCard title="基本情况">
        <div class="kv-wrap">
          <el-descriptions :column="descCols" border size="small">
            <el-descriptions-item label="编号">
              <span class="num">{{ s.code }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="提供方">{{ providerText }}</el-descriptions-item>
            <el-descriptions-item label="所属券商">
              <template v-if="s.broker">
                <span>{{ s.broker.name }}</span>
                <a
                  v-if="s.broker.website"
                  class="inline-link"
                  :href="s.broker.website"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <AppIcon name="link" :size="13" /><span>官网</span>
                </a>
              </template>
              <span v-else>—</span>
            </el-descriptions-item>
            <el-descriptions-item label="master 账户">
              <span class="num">{{ s.master_account || '—' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="策略类型">{{ s.strategy_type || '—' }}</el-descriptions-item>
            <el-descriptions-item label="交易品种">
              <template v-if="s.symbols && s.symbols.length">
                <span v-for="x in s.symbols" :key="x" class="chip sym">{{ x }}</span>
              </template>
              <span v-else>—</span>
            </el-descriptions-item>
            <el-descriptions-item label="运行起始日">
              <span class="num">{{ s.start_date || '—' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="最低跟随金额">
              <span class="num">{{ fmt(s.min_follow_amount) }}</span> USDT
            </el-descriptions-item>
            <el-descriptions-item label="费用说明" :span="descCols">
              <span class="wrap-any">{{ s.fee_note || '—' }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="风险等级">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</el-descriptions-item>
            <el-descriptions-item label="状态">{{ STATUS_LABEL[s.status] || s.status }}</el-descriptions-item>
          </el-descriptions>
        </div>
      </SectionCard>

      <!-- 说明与公告 -->
      <SectionCard title="说明与公告">
        <div class="stack">
          <div>
            <h4 class="prose-title">详细介绍</h4>
            <div class="prose">{{ s.description || '—' }}</div>
          </div>
          <div>
            <h4 class="prose-title">公告</h4>
            <div class="prose">{{ s.notice || '—' }}</div>
          </div>
        </div>
      </SectionCard>

      <!-- 评价 -->
      <SectionCard title="用户评价" :desc="ratingDesc">
        <div class="rate-head">
          <div class="rate-avg">
            <span class="num rate-num">{{ ratings.avg }}</span>
            <el-rate :model-value="Math.round(Number(ratings.avg) || 0)" disabled />
            <span class="muted">{{ ratings.count }} 条评价</span>
          </div>
        </div>

        <div v-if="canInteract" class="rate-form">
          <div class="rate-form-row">
            <span class="rate-label">我的评分</span>
            <el-rate v-model="rateForm.score" :max="5" />
          </div>
          <el-input
            v-model="rateForm.comment"
            type="textarea"
            :rows="2"
            maxlength="500"
            placeholder="可选评语（仅在本团队有该策略结算流水的成员可评价，匿名展示）"
          />
          <div class="rate-form-foot">
            <span class="muted">同一信号重复提交会更新你的评分；匿名展示，不显示身份。</span>
            <el-button type="primary" size="small" :loading="rateSaving" @click="submitRating">提交评价</el-button>
          </div>
        </div>

        <div v-if="ratings.items && ratings.items.length" class="rate-list">
          <div v-for="(r, i) in ratings.items" :key="i" class="rate-item">
            <el-rate :model-value="r.score" disabled size="small" />
            <span class="muted rate-time">{{ fmtTime(r.created_at) }}</span>
            <p v-if="r.comment" class="rate-comment">{{ r.comment }}</p>
          </div>
        </div>
        <p v-else class="note">还没有评价。</p>
      </SectionCard>
    </template>

    <!-- 错误 / 未找到 -->
    <SectionCard v-else>
      <EmptyState title="信号源不存在或未上架" desc="可能已下线，请返回信号源广场查看其他信号源">
        <el-button type="primary" @click="goBack">返回</el-button>
      </EmptyState>
    </SectionCard>

    <!-- 举报 -->
    <el-dialog v-model="reportDlg" title="举报该信号源" width="480px">
      <el-form :model="reportForm" label-position="top">
        <el-form-item label="举报类型">
          <el-select v-model="reportForm.kind" style="width: 100%">
            <el-option label="垃圾广告 / 引流" value="spam" />
            <el-option label="涉嫌欺诈 / 虚假宣传" value="fraud" />
            <el-option label="夸大 / 误导性表述" value="misleading" />
            <el-option label="其他" value="other" />
          </el-select>
        </el-form-item>
        <el-form-item label="补充说明">
          <el-input
            v-model="reportForm.detail"
            type="textarea"
            :rows="4"
            maxlength="1000"
            placeholder="请描述具体问题（例如承诺收益、冒充他人策略等）"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reportDlg = false">取消</el-button>
        <el-button type="primary" :loading="reportSaving" @click="submitReport">提交举报</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../api'
import { trackEvents } from '../tracking'
import { auth, fmt, fmtTime } from '../store'
import AppIcon from '../components/AppIcon.vue'
import StatTile from '../components/StatTile.vue'
import SectionCard from '../components/SectionCard.vue'
import EmptyState from '../components/EmptyState.vue'

const STATUS_LABEL = { raising: '募集中', running: '运行中', paused: '暂停', offline: '已下线', draft: '草稿' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }
const PROVIDER_LABEL = { platform: '平台自营', third_party: '第三方', other: '其他' }

const route = useRoute()
const router = useRouter()
const s = ref(null)
const loading = ref(true)

// 窄屏把基本情况降为单列，避免长 mono 值把表格挤破
const descCols = ref(2)
function syncCols() {
  descCols.value = typeof window !== 'undefined' && window.innerWidth < 760 ? 1 : 2
}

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

function initialOf(name) {
  const t = String(name || '').trim()
  return t ? t.slice(0, 1) : '·'
}
function statusChip(st) {
  return { raising: 'is-warn', running: 'is-ok', paused: 'is-info', offline: 'is-info', draft: 'is-info' }[st] || ''
}
function riskChip(r) {
  return { low: 'is-ok', medium: 'is-warn', high: 'is-danger' }[r] || ''
}
function pct(v) {
  if (v === null || v === undefined || v === '') return '—'
  return `${fmt(v)}%`
}
function retClass(v) {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  if (!Number.isFinite(n) || n === 0) return ''
  // 用户习惯：涨红跌绿
  return n > 0 ? 'ret-up' : 'ret-dn'
}
function signTone(v) {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  if (!Number.isFinite(n) || n === 0) return ''
  return n > 0 ? 'danger' : 'brand'
}

const metrics = computed(() => {
  if (!s.value || !s.value.stats) return []
  const st = s.value.stats
  return [
    { key: 'return_total', label: '累计收益率', value: pct(st.return_total), cls: retClass(st.return_total), tone: signTone(st.return_total) },
    { key: 'return_1m', label: '近 1 月', value: pct(st.return_1m), cls: retClass(st.return_1m), tone: signTone(st.return_1m) },
    { key: 'return_3m', label: '近 3 月', value: pct(st.return_3m), cls: retClass(st.return_3m), tone: signTone(st.return_3m) },
    { key: 'return_6m', label: '近 6 月', value: pct(st.return_6m), cls: retClass(st.return_6m), tone: signTone(st.return_6m) },
    { key: 'return_12m', label: '近 12 月', value: pct(st.return_12m), cls: retClass(st.return_12m), tone: signTone(st.return_12m) },
    { key: 'max_drawdown', label: '最大回撤', value: pct(st.max_drawdown), cls: '', tone: '' },
    { key: 'win_rate', label: '胜率', value: pct(st.win_rate), cls: '', tone: '' },
    { key: 'running_days', label: '运行天数', value: st.running_days ?? '—', cls: '', tone: '' },
    { key: 'followers', label: '跟单人数', value: st.followers ?? '—', cls: '', tone: '' },
    { key: 'aum', label: '跟单规模（USDT）', value: st.aum != null ? fmt(st.aum) : '—', cls: '', tone: 'gold' },
  ]
})

const metricMap = computed(() => {
  const map = {}
  for (const m of metrics.value) map[m.key] = m
  return map
})

// 首屏关键指标（只取已有字段）
const keyTiles = computed(() => {
  const m = metricMap.value
  if (!m.return_total) return []
  const base = s.value && s.value.base_capital != null ? `基准资金 ${fmt(s.value.base_capital)} USDT` : ''
  return [
    { label: '累计收益率', value: m.return_total.value, hint: base, tone: m.return_total.tone },
    { label: '最大回撤', value: m.max_drawdown ? m.max_drawdown.value : '—', hint: '', tone: '' },
    { label: '胜率', value: m.win_rate ? m.win_rate.value : '—', hint: '', tone: '' },
    {
      label: '跟单规模（USDT）',
      value: m.aum ? m.aum.value : '—',
      hint: m.followers ? `跟单人数 ${m.followers.value}` : '',
      tone: 'gold',
    },
  ]
})

const DETAIL_KEYS = ['return_1m', 'return_3m', 'return_6m', 'return_12m', 'running_days', 'followers']
const detailMetrics = computed(() =>
  DETAIL_KEYS.map((k) => metricMap.value[k]).filter(Boolean),
)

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

// ---------- 风险揭示书（G3） ----------
function goDisclosure() {
  router.push({ path: '/risk-disclosure', query: { redirect: route.fullPath } })
}

// ---------- 评价 ----------
const canInteract = computed(() => auth.role !== 'super_admin')
const ratings = ref({ count: 0, avg: '0.00', items: [] })
const rateForm = reactive({ score: 0, comment: '' })
const rateSaving = ref(false)

const ratingDesc = computed(() => {
  if (!canInteract.value) return '超管视角只读'
  return '匿名展示；仅在本团队有该策略结算流水的成员可评价'
})

async function loadRatings() {
  try {
    ratings.value = (await api.get(`/catalog/signals/${route.params.id}/ratings`)).data
  } catch (e) {
    /* 详情页主体不受影响，静默失败 */
  }
}

async function submitRating() {
  if (!rateForm.score) {
    ElMessage.warning('请先选择 1~5 星评分')
    return
  }
  rateSaving.value = true
  try {
    await api.post(`/catalog/signals/${route.params.id}/rating`, {
      score: rateForm.score,
      comment: rateForm.comment,
    })
    ElMessage.success('评价已提交')
    rateForm.comment = ''
    await loadRatings()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    rateSaving.value = false
  }
}

// ---------- 举报 ----------
const reportDlg = ref(false)
const reportSaving = ref(false)
const reportForm = reactive({ kind: 'other', detail: '' })

function openReport() {
  Object.assign(reportForm, { kind: 'other', detail: '' })
  reportDlg.value = true
}

async function submitReport() {
  reportSaving.value = true
  try {
    await api.post(`/catalog/signals/${route.params.id}/report`, {
      kind: reportForm.kind,
      detail: reportForm.detail,
    })
    ElMessage.success('举报已提交，平台会尽快核实')
    reportDlg.value = false
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    reportSaving.value = false
  }
}

onMounted(async () => {
  syncCols()
  window.addEventListener('resize', syncCols)
  loading.value = true
  try {
    s.value = (await api.get(`/catalog/signals/${route.params.id}`)).data
    // 漏斗埋点（P2-1）：详情访问，fire-and-forget
    trackEvents([{ signal_id: s.value.id, event_type: 'detail_view' }])
    loadRatings()
  } catch (e) {
    if (!(e && e.response && e.response.status === 404)) ElMessage.error(errMsg(e))
    s.value = null
  } finally {
    loading.value = false
  }
})

function onFollowClick() {
  trackEvents([{ signal_id: s.value.id, event_type: 'follow_click' }])
}

function onCooperationContact() {
  trackEvents([{ signal_id: s.value.id, event_type: 'cooperation_contact' }])
  ElMessageBox.alert(
    '已记录你的合作意向。请联系你的团队长或平台客服，平台会安排合作券商（EC Markets / 德普 Doo Prime / 山海证券 ZFX）开户对接；历史业绩可作为参考材料迁移。',
    '合作开户咨询',
    { confirmButtonText: '知道了' },
  ).catch(() => {})
}

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncCols)
})
</script>

<style scoped>
.sd-head {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-4);
  min-width: 0;
}

.sd-logo {
  width: 56px;
  height: 56px;
  flex: none;
  border-radius: var(--r-md);
  border: 1px solid var(--line);
  background: var(--surface);
  object-fit: contain;
}

.sd-logo-fb {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--brand-050);
  color: var(--brand-700);
  font-size: var(--fs-xl);
  font-weight: 600;
}

.sd-headmain {
  min-width: 0;
}

.sd-tags {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  flex-wrap: wrap;
  margin-top: var(--sp-2);
}

.pamm-link {
  display: inline-flex;
  text-decoration: none;
}

.pamm-link:hover {
  text-decoration: none;
}

.pamm-link :deep(.app-icon) {
  margin-left: 4px;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  overflow: hidden;
}

.metric-cell {
  min-width: 0;
  padding: 10px 12px;
  background: var(--surface);
}

.metric-label {
  font-size: var(--fs-xs);
  color: var(--text-3);
  white-space: nowrap;
}

.metric-val {
  margin-top: var(--sp-1);
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.note {
  margin-top: var(--sp-3);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}

.curve-wrap {
  padding: 12px 12px 8px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
}

.curve-svg {
  display: block;
  width: 100%;
  height: 160px;
}

.curve-base {
  stroke: var(--line-strong);
}

.curve-line {
  stroke: var(--brand-600);
}

.curve-dot {
  fill: var(--brand-600);
}

.curve-axis {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  margin-top: var(--sp-1);
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.curve-table {
  margin-top: var(--sp-3);
}

.kv-wrap :deep(.el-descriptions__content) {
  overflow-wrap: anywhere;
}

.sym {
  margin-right: var(--sp-1);
}

.wrap-any {
  overflow-wrap: anywhere;
}

.inline-link {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  margin-left: var(--sp-2);
  font-size: var(--fs-sm);
}

.prose-title {
  margin-bottom: var(--sp-1);
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-1);
}

.prose {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: var(--fs-md);
  line-height: 1.65;
  color: var(--text-2);
}

.ret-up {
  color: var(--danger);
}

.ret-dn {
  color: var(--ok);
}

.lock-alert {
  margin-bottom: var(--sp-3);
}

.lock-btn {
  margin-left: var(--sp-2);
}

.rate-head {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.rate-avg {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.rate-num {
  font-size: var(--fs-xl);
  font-weight: 600;
  color: var(--text-1);
}

.rate-form {
  margin-top: var(--sp-3);
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.rate-form-row {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.rate-label {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.rate-form-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  flex-wrap: wrap;
  font-size: var(--fs-xs);
}

.rate-list {
  margin-top: var(--sp-3);
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.rate-item {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.rate-time {
  font-size: var(--fs-xs);
}

.rate-comment {
  flex-basis: 100%;
  margin: 0;
  font-size: var(--fs-sm);
  line-height: 1.6;
  color: var(--text-2);
  overflow-wrap: anywhere;
}

@media (max-width: 1100px) {
  .metric-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .sd-head {
    gap: var(--sp-3);
  }

  .sd-logo {
    width: 44px;
    height: 44px;
  }

  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .curve-svg {
    height: 140px;
  }
}
</style>
