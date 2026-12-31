<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">信号源广场</h1>
        <p class="page-desc">
          共 {{ filtered.length }} 个信号源 · 选择中意的信号源后跳转券商 PAMM 页面跟随
        </p>
      </div>
    </div>

    <div class="period-bar">
      <el-select v-model="fBroker" clearable placeholder="全部券商" style="width: 170px">
        <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.id" />
      </el-select>
      <el-select v-model="fRisk" clearable placeholder="风险等级" style="width: 130px">
        <el-option label="低风险" value="low" />
        <el-option label="中风险" value="medium" />
        <el-option label="高风险" value="high" />
      </el-select>
      <el-select v-model="fStatus" clearable placeholder="状态" style="width: 130px">
        <el-option label="募集中" value="raising" />
        <el-option label="运行中" value="running" />
        <el-option label="暂停" value="paused" />
      </el-select>
      <el-input v-model="fKw" clearable placeholder="搜索名称 / 编号 / 策略" style="width: 220px">
        <template #prefix><AppIcon name="search" :size="15" /></template>
      </el-input>
      <el-button @click="resetFilter">重置</el-button>
    </div>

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

    <SectionCard v-else-if="!filtered.length" title="信号源">
      <EmptyState
        title="暂无可展示的信号源"
        desc="当前筛选条件下没有匹配的信号源；可以点『重置』清空券商、风险等级、状态与关键词后再查看。"
      />
    </SectionCard>

    <div v-else class="sig-grid">
      <article v-for="s in filtered" :key="s.id" class="sig-card">
        <header class="sig-head">
          <img v-if="s.logo_url" :src="s.logo_url" alt="" class="sig-logo" />
          <span v-else class="sig-logo sig-logo-fb">{{ initialOf(s.name) }}</span>
          <div class="sig-title">
            <h3 class="sig-name">{{ s.name }}</h3>
            <div class="sig-code num">编号 {{ s.code }}</div>
          </div>
          <span class="chip" :class="statusChip(s.status)">{{ STATUS_LABEL[s.status] || s.status }}</span>
        </header>

        <div class="sig-tags">
          <span class="chip" :class="riskChip(s.risk_level)">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</span>
          <span v-if="s.broker" class="chip">{{ s.broker.name }}</span>
          <span v-if="s.strategy_type" class="chip">{{ s.strategy_type }}</span>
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
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { fmt } from '../store'
import AppIcon from '../components/AppIcon.vue'
import SectionCard from '../components/SectionCard.vue'
import EmptyState from '../components/EmptyState.vue'

const STATUS_LABEL = { raising: '募集中', running: '运行中', paused: '暂停' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }

const router = useRouter()
const rows = ref([])
const brokers = ref([])
const loading = ref(true)
const fBroker = ref(null)
const fRisk = ref('')
const fStatus = ref('')
const fKw = ref('')

const filtered = computed(() => {
  const kw = fKw.value.trim().toLowerCase()
  return rows.value.filter((s) => {
    if (fBroker.value && s.broker_id !== fBroker.value) return false
    if (fRisk.value && s.risk_level !== fRisk.value) return false
    if (fStatus.value && s.status !== fStatus.value) return false
    if (kw) {
      const hay = [s.name, s.code, s.strategy_type, s.summary].join(' ').toLowerCase()
      if (!hay.includes(kw)) return false
    }
    return true
  })
})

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
  // 用户习惯：涨红跌绿
  return n > 0 ? 'ret-up' : 'ret-dn'
}
function resetFilter() {
  fBroker.value = null
  fRisk.value = ''
  fStatus.value = ''
  fKw.value = ''
}
function goDetail(s) {
  router.push(`/signals/${s.id}`)
}

onMounted(async () => {
  loading.value = true
  try {
    const [s, b] = await Promise.all([api.get('/catalog/signals'), api.get('/catalog/brokers')])
    rows.value = s.data
    brokers.value = b.data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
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

.sig-card.is-sk {
  gap: var(--sp-2);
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

.ret-up {
  color: var(--danger);
}

.ret-dn {
  color: var(--ok);
}

.pamm-btn :deep(.app-icon) {
  margin-left: 4px;
}

@media (max-width: 768px) {
  .sig-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
