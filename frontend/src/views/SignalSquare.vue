<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">信号源广场</h1>
        <p class="page-desc">
          选择中意的信号源后跳转券商 PAMM 页面跟随；榜单只按公开规则排序，不构成投资建议。
        </p>
      </div>
      <div class="page-actions">
        <el-button v-if="locked" type="warning" plain @click="goDisclosure">
          <AppIcon name="alert-triangle" :size="15" /><span class="btn-label">签署风险揭示书</span>
        </el-button>
      </div>
    </div>

    <el-tabs v-model="tab" class="sq-tabs">
      <!-- ===================== 广场列表 ===================== -->
      <el-tab-pane label="全部信号" name="all">
        <div class="period-bar">
          <el-select v-model="f.broker_id" clearable placeholder="全部券商" style="width: 160px" @change="applyFilter">
            <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.id" />
          </el-select>
          <el-select v-model="f.risk_level" clearable placeholder="风险等级" style="width: 124px" @change="applyFilter">
            <el-option label="低风险" value="low" />
            <el-option label="中风险" value="medium" />
            <el-option label="高风险" value="high" />
          </el-select>
          <el-select v-model="f.status" clearable placeholder="状态" style="width: 118px" @change="applyFilter">
            <el-option label="募集中" value="raising" />
            <el-option label="运行中" value="running" />
            <el-option label="暂停" value="paused" />
          </el-select>
          <el-select v-model="f.verification_level" clearable placeholder="验证等级" style="width: 124px" @change="applyFilter">
            <el-option label="L2 券商对账" value="L2" />
            <el-option label="L3 对账+权属" value="L3" />
          </el-select>
          <el-select v-model="f.sort" placeholder="排序" style="width: 132px" @change="applyFilter">
            <el-option label="运营推荐" value="default" />
            <el-option label="综合分" value="score" />
            <el-option label="累计收益" value="return" />
            <el-option label="回撤最小" value="drawdown" />
            <el-option label="最新上架" value="new" />
            <el-option label="运行天数" value="running_days" />
            <el-option label="跟单人数" value="followers" />
          </el-select>
          <el-input
            v-model="f.q"
            clearable
            placeholder="搜索名称 / 编号 / 策略"
            style="width: 220px"
            @keyup.enter="applyFilter"
            @clear="applyFilter"
          >
            <template #prefix><AppIcon name="search" :size="15" /></template>
          </el-input>
          <el-button @click="resetFilter">重置</el-button>
        </div>

        <!-- 未签署风险揭示书 -->
        <el-alert v-if="locked && !loading" type="warning" :closable="false" show-icon class="lock-bar">
          <template #title>
            <span>尚未签署《信号广场风险揭示书》：仅展示目录级信息（名称 / 策略类型 / 风险等级 / 徽章），业绩数字、净值曲线与跟单链接已隐藏。</span>
            <el-button size="small" type="primary" class="lock-btn" @click="goDisclosure">阅读并签署</el-button>
          </template>
        </el-alert>

        <div v-if="loading" class="sig-grid" aria-hidden="true">
          <div v-for="i in 6" :key="i" class="sig-card is-sk">
            <div class="sig-head">
              <span class="sk sig-logo-sk"></span>
              <span class="sk sk-line" style="width: 52%"></span>
            </div>
            <span class="sk sk-line" style="width: 68%"></span>
            <span class="sk sk-line" style="width: 92%"></span>
            <span class="sk sk-line" style="width: 80%"></span>
          </div>
        </div>

        <SectionCard v-else-if="!items.length" title="信号源">
          <EmptyState
            title="暂无符合条件的信号源"
            desc="可以清空券商、风险等级、状态与关键词后重新查看；也可以去「榜单」看看综合排名。"
          />
        </SectionCard>

        <template v-else>
          <div class="sig-grid">
            <article v-for="s in items" :key="s.id" class="sig-card">
              <header class="sig-head">
                <img v-if="s.logo_url" :src="s.logo_url" alt="" class="sig-logo" />
                <span v-else class="sig-logo sig-logo-fb">{{ initialOf(s.name) }}</span>
                <div class="sig-title">
                  <h3 class="sig-name">{{ s.name }}</h3>
                  <div class="sig-code num">
                    编号 {{ s.code }}
                    <template v-if="s.rating && s.rating.count">
                      · 评分 {{ s.rating.avg }}（{{ s.rating.count }}）
                    </template>
                  </div>
                </div>
                <span class="chip" :class="statusChip(s.status)">{{ STATUS_LABEL[s.status] || s.status }}</span>
              </header>

              <div class="sig-tags">
                <span class="chip" :class="riskChip(s.risk_level)">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</span>
                <span v-if="s.broker" class="chip">{{ s.broker.name }}</span>
                <span v-if="s.broker && s.followable === false" class="chip is-info">仅业绩展示</span>
                <span v-if="s.history_source === 'imported_verified'" class="chip is-ok">历史导入 · 已核验</span>
                <span v-else-if="s.history_source === 'imported_unverified'" class="chip is-warn">历史导入 · 待核验</span>
                <span v-if="s.strategy_type" class="chip">{{ s.strategy_type }}</span>
                <span v-if="s.verification_level && s.verification_level !== 'L0'" class="chip is-brand">
                  {{ s.verification_level }}
                </span>
              </div>

              <p class="sig-summary">{{ s.summary || s.description || '暂无简介' }}</p>

              <dl v-if="s.has_stats && s.stats" class="sig-stats">
                <div class="sig-stat">
                  <dt>累计收益</dt>
                  <dd class="num" :class="retClass(s.stats.return_total)">{{ pct(s.stats.return_total) }}</dd>
                </div>
                <div class="sig-stat">
                  <dt>最大回撤</dt>
                  <dd class="num">{{ pct(s.stats.max_drawdown) }}</dd>
                </div>
                <div class="sig-stat">
                  <dt>胜率</dt>
                  <dd class="num">{{ pct(s.stats.win_rate) }}</dd>
                </div>
                <div class="sig-stat">
                  <dt>运行天数</dt>
                  <dd class="num">{{ s.stats.running_days ?? '—' }}</dd>
                </div>
              </dl>
              <div v-else-if="s.stats_locked" class="sig-nostats sig-locked">
                <AppIcon name="lock" :size="13" />
                <span>业绩数据需先签署风险揭示书后查看</span>
              </div>
              <div v-else class="sig-nostats">业绩数据待接入</div>

              <footer class="sig-foot">
                <div class="muted">最低跟随 {{ fmt(s.min_follow_amount) }} USDT</div>
                <div class="sig-actions">
                  <el-button size="small" @click="goDetail(s)">查看详情</el-button>
                  <a
                    v-if="s.pamm_url"
                    class="pamm-btn"
                    :href="s.pamm_url"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <el-button size="small" type="primary">
                      选择该信号源<AppIcon name="link" :size="13" />
                    </el-button>
                  </a>
                </div>
              </footer>
            </article>
          </div>

          <div class="pager-row">
            <span class="muted">共 {{ total }} 个信号源</span>
            <el-pagination
              background
              layout="prev, pager, next"
              :total="total"
              :page-size="size"
              :current-page="page"
              hide-on-single-page
              @current-change="onPage"
            />
          </div>
        </template>
      </el-tab-pane>

      <!-- ===================== 榜单 ===================== -->
      <el-tab-pane label="榜单" name="board">
        <div class="period-bar">
          <el-radio-group v-model="board" @change="loadBoard">
            <el-radio-button v-for="b in boardOptions" :key="b.key" :value="b.key">
              {{ b.label }}
            </el-radio-button>
          </el-radio-group>
        </div>

        <el-alert v-if="boardLocked && !boardLoading" type="warning" :closable="false" show-icon class="lock-bar">
          <template #title>
            <span>未签署风险揭示书：榜单只显示榜单位次与目录级信息，综合分 / 因子 / 利润数据已隐藏。</span>
            <el-button size="small" type="primary" class="lock-btn" @click="goDisclosure">阅读并签署</el-button>
          </template>
        </el-alert>

        <SectionCard :title="`${boardLabel} · 规则版本 ${rulesVersion || 'v1'}`" desc="入选门槛与权重见「规则」页签">
          <div class="table-wrap">
            <el-table :data="boardItems" v-loading="boardLoading" size="small" stripe>
              <el-table-column label="名次" width="72" align="center">
                <template #default="{ row }">
                  <span class="rank-badge" :class="{ 'is-top': row.rank <= 3 }">{{ row.rank }}</span>
                </template>
              </el-table-column>
              <el-table-column label="信号源" min-width="200">
                <template #default="{ row }">
                  <div class="sig-cell">
                    <div class="sig-name">{{ row.name }}</div>
                    <div class="sig-code num">
                      {{ row.code }}
                      <template v-if="row.broker"> · {{ row.broker.name }}</template>
                    </div>
                  </div>
                </template>
              </el-table-column>
              <el-table-column label="综合分" width="96" align="right">
                <template #default="{ row }">
                  <span class="num">{{ row.score != null ? row.score : '—' }}</span>
                  <span v-if="row.abnormal" class="chip is-warn flag-chip">异常降权</span>
                </template>
              </el-table-column>
              <el-table-column label="累计收益" width="104" align="right">
                <template #default="{ row }">
                  <span class="num" :class="retClass(row.stats && row.stats.return_total)">
                    {{ row.stats_locked ? '—' : pct(row.stats && row.stats.return_total) }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="最大回撤" width="104" align="right">
                <template #default="{ row }">
                  <span class="num">{{ row.stats_locked ? '—' : pct(row.stats && row.stats.max_drawdown) }}</span>
                </template>
              </el-table-column>
              <el-table-column v-if="board === 'profit'" label="为客户创造利润" width="140" align="right">
                <template #default="{ row }">
                  <span class="num">{{ row.profit_total != null ? fmt(row.profit_total) : '—' }}</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="120">
                <template #default="{ row }">
                  <el-button size="small" text @click="goDetail(row)">查看详情</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <EmptyState
                  v-if="!boardLoading"
                  title="该榜单暂无入选信号源"
                  desc="榜单有硬门槛（验证等级 L2+、券商对账自动业绩、已结算 ≥2 期、运行 ≥60 天、最大回撤 ≤30%、非过期数据）。"
                />
              </template>
            </el-table>
          </div>
        </SectionCard>
      </el-tab-pane>

      <!-- ===================== 规则 ===================== -->
      <el-tab-pane label="规则" name="rules">
        <template v-if="rules">
          <SectionCard title="入选门槛" desc="全部满足才进入榜单；不达标仍可在广场展示">
            <div class="table-wrap">
              <el-table :data="thresholdRows" size="small" border>
                <el-table-column prop="label" label="条件" min-width="200" />
                <el-table-column prop="value" label="要求" width="180">
                  <template #default="{ row }"><span class="num">{{ row.value }}</span></template>
                </el-table-column>
              </el-table>
            </div>
          </SectionCard>

          <SectionCard title="综合分权重" :desc="`权重合计 1.0 · 异常规则：${rules.abnormality_rule && rules.abnormality_rule.note}`">
            <div class="table-wrap">
              <el-table :data="weightRows" size="small" border>
                <el-table-column prop="label" label="因子" min-width="180" />
                <el-table-column prop="weight" label="权重" width="120">
                  <template #default="{ row }"><span class="num">{{ row.weight }}</span></template>
                </el-table-column>
              </el-table>
            </div>
          </SectionCard>

          <SectionCard title="验证等级" desc="等级越高，可信度越高；L0/L1 不参与榜单排名">
            <div class="table-wrap">
              <el-table :data="rules.verification_levels || []" size="small" border>
                <el-table-column prop="level" label="等级" width="90" />
                <el-table-column prop="label" label="说明" min-width="220" />
                <el-table-column label="进榜" width="90">
                  <template #default="{ row }">
                    <span class="chip" :class="row.in_board ? 'is-ok' : 'is-info'">
                      {{ row.in_board ? '可进榜' : '不进榜' }}
                    </span>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </SectionCard>

          <el-alert type="info" :closable="false" show-icon class="rule-disclaimer" :title="rules.disclaimer" />
        </template>
        <div v-else v-loading="rulesLoading" class="sk-block" style="height: 160px"></div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { trackEvents } from '../tracking'
import { fmt } from '../store'
import AppIcon from '../components/AppIcon.vue'
import SectionCard from '../components/SectionCard.vue'
import EmptyState from '../components/EmptyState.vue'

const STATUS_LABEL = { raising: '募集中', running: '运行中', paused: '暂停' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }
const FACTOR_LABEL = {
  stability: '收益稳定性',
  drawdown_control: '回撤控制',
  maturity: '成熟度',
  verification: '验证等级',
  followers: '跟单热度',
}

const route = useRoute()
const router = useRouter()

const tab = ref('all')

// ---------- 广场 ----------
const items = ref([])
const brokers = ref([])
const loading = ref(true)
const locked = ref(false)
const total = ref(0)
const page = ref(1)
const size = 12
const f = reactive({
  broker_id: null,
  risk_level: '',
  status: '',
  verification_level: '',
  sort: 'default',
  q: '',
})

function buildParams() {
  const p = { paged: true, page: page.value, size, sort: f.sort || 'default' }
  if (f.broker_id) p.broker_id = f.broker_id
  if (f.risk_level) p.risk_level = f.risk_level
  if (f.status) p.status = f.status
  if (f.verification_level) p.verification_level = f.verification_level
  if (f.q && f.q.trim()) p.q = f.q.trim()
  return p
}

async function loadAll() {
  loading.value = true
  try {
    const { data } = await api.get('/catalog/signals', { params: buildParams() })
    items.value = data.items || []
    total.value = data.total || 0
    locked.value = items.value.length ? !!items.value[0].stats_locked : locked.value
    // 漏斗埋点（P2-1）：当前页卡片曝光，fire-and-forget
    trackEvents(items.value.map((s) => ({ signal_id: s.id, event_type: 'square_view' })))
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
  loadAll()
}

function onPage(p) {
  page.value = p
  loadAll()
}

function resetFilter() {
  Object.assign(f, { broker_id: null, risk_level: '', status: '', verification_level: '', sort: 'default', q: '' })
  applyFilter()
}

// ---------- 榜单 ----------
const board = ref('score')
const boardItems = ref([])
const boardLoading = ref(false)
const boardLocked = ref(false)
const boardLabel = ref('综合榜')
const rulesVersion = ref('v1')
const boardOptions = ref([
  { key: 'score', label: '综合榜' },
  { key: 'return', label: '收益榜' },
  { key: 'drawdown', label: '回撤榜' },
  { key: 'new', label: '新秀榜' },
  { key: 'profit', label: '为客户创造利润榜' },
])

async function loadBoard() {
  boardLoading.value = true
  try {
    const { data } = await api.get('/catalog/signals/leaderboard', { params: { board: board.value, limit: 50 } })
    boardItems.value = data.items || []
    boardLocked.value = !!data.stats_locked
    boardLabel.value = data.board_label || '榜单'
    rulesVersion.value = data.rules_version || 'v1'
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    boardLoading.value = false
  }
}

// ---------- 规则 ----------
const rules = ref(null)
const rulesLoading = ref(false)

async function loadRules() {
  if (rules.value) return
  rulesLoading.value = true
  try {
    rules.value = (await api.get('/catalog/signals/rules')).data
    if (rules.value && Array.isArray(rules.value.boards) && rules.value.boards.length) {
      boardOptions.value = rules.value.boards.map((b) => ({ key: b.key, label: b.label }))
    }
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    rulesLoading.value = false
  }
}

const thresholdRows = computed(() => {
  if (!rules.value) return []
  const t = rules.value.thresholds || {}
  return [
    { label: '验证等级', value: `≥ ${t.min_verification_level || 'L2'}` },
    { label: '业绩来源', value: t.require_stats_source === 'auto' ? '券商对账自动计算' : t.require_stats_source || '—' },
    { label: '已结算周期', value: `≥ ${t.min_periods ?? 2} 期` },
    { label: '运行天数', value: `≥ ${t.min_running_days ?? 60} 天` },
    { label: '最大回撤', value: `≤ ${t.max_drawdown_pct ?? 30}%` },
    { label: '新秀榜上限', value: `< ${t.new_signal_max_days ?? 180} 天` },
    { label: '单期异常阈值', value: `> ${t.max_single_period_return_pct ?? 15}%` },
  ]
})

const weightRows = computed(() => {
  if (!rules.value) return []
  const w = rules.value.score_weights || {}
  return Object.keys(w).map((k) => ({ label: FACTOR_LABEL[k] || k, weight: w[k] }))
})

// ---------- 通用 ----------
function initialOf(name) {
  const s = String(name || '').trim()
  return s ? s.slice(0, 1) : '·'
}
function statusChip(st) {
  return { raising: 'is-warn', running: 'is-ok', paused: 'is-info' }[st] || ''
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
  return n > 0 ? 'ret-up' : 'ret-dn'
}
function goDetail(s) {
  router.push(`/signals/${s.id}`)
}
function goDisclosure() {
  router.push({ path: '/risk-disclosure', query: { redirect: route.fullPath } })
}

watch(tab, (t) => {
  if (t === 'board' && !boardItems.value.length) loadBoard()
  if (t === 'rules') loadRules()
  if (t === 'all' && !items.value.length) loadAll()
})

onMounted(async () => {
  await Promise.all([loadAll(), api.get('/catalog/brokers').then((r) => (brokers.value = r.data)).catch(() => {})])
})
</script>

<style scoped>
.sq-tabs :deep(.el-tabs__header) {
  margin-bottom: var(--sp-3);
}

.lock-bar {
  margin-bottom: var(--sp-3);
}

.lock-btn {
  margin-left: var(--sp-2);
}

.sig-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--sp-3);
  align-items: stretch;
}

.sig-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  min-width: 0;
  padding: 14px 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-1);
  transition: transform 0.16s var(--ease-out);
}

.sig-card:not(.is-sk):hover {
  transform: translateY(-1px);
}

.sig-head {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  min-width: 0;
}

.sig-logo {
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--surface);
  object-fit: contain;
}

.sig-logo-fb {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--brand-050);
  color: var(--brand-700);
  font-size: var(--fs-lg);
  font-weight: 600;
}

.sig-logo-sk {
  width: 40px;
  height: 40px;
  border-radius: var(--r-sm);
  flex: none;
}

.sig-title {
  flex: 1;
  min-width: 0;
}

.sig-name {
  font-size: var(--fs-md);
  font-weight: 600;
  line-height: 1.35;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.sig-code {
  margin-top: 2px;
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.sig-tags {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  flex-wrap: wrap;
  min-height: 22px;
}

.sig-summary {
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--text-2);
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  min-height: calc(1.55em * 2);
}

.sig-stats {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  overflow: hidden;
}

.sig-stat {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-2);
  padding: 7px 10px;
  background: var(--surface-2);
  min-width: 0;
}

.sig-stat dt {
  font-size: var(--fs-xs);
  color: var(--text-3);
  white-space: nowrap;
}

.sig-stat dd {
  margin: 0;
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.sig-nostats {
  padding: 8px 10px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--r-sm);
  background: var(--surface-2);
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.sig-locked {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
}

.sig-foot {
  margin-top: auto;
  padding-top: var(--sp-2);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.sig-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.pamm-btn {
  display: inline-flex;
  text-decoration: none;
}

.pamm-btn:hover {
  text-decoration: none;
}

.pamm-btn :deep(.app-icon) {
  margin-left: 4px;
}

.ret-up {
  color: var(--danger);
}

.ret-dn {
  color: var(--ok);
}

.pager-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
  margin-top: var(--sp-3);
  font-size: var(--fs-sm);
}

.sig-cell {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.rank-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 24px;
  padding: 0 6px;
  border-radius: 999px;
  background: var(--surface-2);
  border: 1px solid var(--line);
  font-size: var(--fs-xs);
  font-weight: 600;
  color: var(--text-2);
}

.rank-badge.is-top {
  background: var(--brand-050, var(--surface-2));
  border-color: var(--gold-500, var(--line-strong));
  color: var(--brand-700, var(--text-1));
}

.flag-chip {
  margin-left: 4px;
}

.rule-disclaimer {
  margin-top: var(--sp-3);
}

@media (max-width: 768px) {
  .sig-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
