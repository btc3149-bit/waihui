<template>
  <div>
    <el-card>
      <div class="bar">
        <h3>信号源广场</h3>
        <span class="muted">共 {{ filtered.length }} 个信号源 · 选择中意的信号源后跳转券商 PAMM 页面跟随</span>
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
        <el-input v-model="fKw" clearable placeholder="搜索名称 / 编号 / 策略" style="width: 200px" />
        <el-button @click="resetFilter">重置</el-button>
      </div>

      <el-empty v-if="!loading && !filtered.length" description="暂无可展示的信号源" />
      <el-row v-else :gutter="12" v-loading="loading">
        <el-col v-for="s in filtered" :key="s.id" :xs="24" :sm="12" :md="8" style="margin-bottom: 12px">
          <div class="sig-card">
            <div class="sig-head">
              <img v-if="s.logo_url" :src="s.logo_url" alt="" class="sig-logo" />
              <span v-else class="sig-logo sig-logo-fallback">{{ s.name.slice(0, 1) }}</span>
              <div class="sig-title">
                <div class="sig-name">{{ s.name }}</div>
                <div class="muted">编号 {{ s.code }}</div>
              </div>
              <el-tag :type="STATUS_TAG[s.status] || 'info'" size="small">{{ STATUS_LABEL[s.status] || s.status }}</el-tag>
            </div>

            <div class="sig-tags">
              <el-tag :type="RISK_TAG[s.risk_level]" size="small" effect="plain" style="margin-right: 4px">{{ RISK_LABEL[s.risk_level] || s.risk_level }}</el-tag>
              <el-tag v-if="s.broker" size="small" type="info" style="margin-right: 4px">{{ s.broker.name }}</el-tag>
              <el-tag v-if="s.strategy_type" size="small" style="margin-right: 4px">{{ s.strategy_type }}</el-tag>
            </div>

            <div class="sig-summary">{{ s.summary || s.description || '暂无简介' }}</div>

            <div v-if="s.has_stats" class="sig-stats">
              <div class="stat">
                <div class="stat-label">累计收益</div>
                <div class="stat-val" :class="retClass(s.stats.return_total)">{{ pct(s.stats.return_total) }}</div>
              </div>
              <div class="stat">
                <div class="stat-label">最大回撤</div>
                <div class="stat-val">{{ pct(s.stats.max_drawdown) }}</div>
              </div>
              <div class="stat">
                <div class="stat-label">胜率</div>
                <div class="stat-val">{{ pct(s.stats.win_rate) }}</div>
              </div>
              <div class="stat">
                <div class="stat-label">运行天数</div>
                <div class="stat-val">{{ s.stats.running_days ?? '—' }}</div>
              </div>
            </div>
            <div v-else class="sig-nostats muted">业绩数据待接入</div>

            <div class="sig-foot">
              <div class="muted">最低跟随 {{ fmt(s.min_follow_amount) }} USDT</div>
              <div class="sig-actions">
                <el-button size="small" @click="goDetail(s)">查看详情</el-button>
                <a v-if="s.pamm_url" :href="s.pamm_url" target="_blank" rel="noopener noreferrer" class="pamm-btn">
                  <el-button size="small" type="primary">选择该信号源 ↗</el-button>
                </a>
              </div>
            </div>
          </div>
        </el-col>
      </el-row>
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { fmt } from '../store'

const STATUS_LABEL = { raising: '募集中', running: '运行中', paused: '暂停' }
const STATUS_TAG = { raising: 'warning', running: 'success', paused: 'info' }
const RISK_LABEL = { low: '低风险', medium: '中风险', high: '高风险' }
const RISK_TAG = { low: 'success', medium: 'warning', high: 'danger' }

const router = useRouter()
const rows = ref([])
const brokers = ref([])
const loading = ref(false)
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

function pct(v) {
  if (v === null || v === undefined || v === '') return '—'
  return `${fmt(v)}%`
}
function retClass(v) {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  if (!Number.isFinite(n) || n === 0) return ''
  // 用户习惯：涨红跌绿
  return n > 0 ? 'up' : 'down'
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
.sig-card {
  border: 1px solid #e6ebf1;
  border-radius: 8px;
  padding: 12px;
  height: 100%;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
}
.sig-head { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }
.sig-logo { width: 40px; height: 40px; border-radius: 8px; object-fit: contain; flex: none; }
.sig-logo-fallback {
  display: inline-flex; align-items: center; justify-content: center;
  background: #eef2f7; color: #4a5a6a; font-weight: 600; font-size: 18px;
}
.sig-title { flex: 1; min-width: 0; }
.sig-name { font-weight: 600; font-size: 15px; overflow-wrap: anywhere; }
.sig-tags { margin-bottom: 6px; min-height: 24px; }
.sig-summary { color: #5a6675; font-size: 13px; line-height: 1.5; min-height: 38px; overflow-wrap: anywhere; }
.sig-stats {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px;
  background: #f7f9fb; border-radius: 6px; padding: 8px; margin: 6px 0;
}
.stat { text-align: center; }
.stat-label { font-size: 12px; color: #8a95a3; }
.stat-val { font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.stat-val.up { color: #e34d4d; }
.stat-val.down { color: #2f9e44; }
.sig-nostats { font-size: 12px; margin: 6px 0; }
.sig-foot { margin-top: auto; padding-top: 8px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.sig-actions { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.pamm-btn { text-decoration: none; }
</style>
