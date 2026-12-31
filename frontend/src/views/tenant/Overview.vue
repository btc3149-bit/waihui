<template>
  <el-card>
    <div class="period-bar">
      <span>周期</span>
      <el-input v-model="period" placeholder="YYYY-MM" style="width: 140px" />
      <el-button type="primary" @click="load">查询</el-button>
    </div>

    <div class="stat-grid" v-loading="loading">
      <div class="stat"><div class="label">业绩费池</div><div class="value">{{ fmt(s.pool_total) }}</div></div>
      <div class="stat"><div class="label">级差合计</div><div class="value">{{ fmt(s.grade_total) }}</div></div>
      <div class="stat"><div class="label">匹配合计</div><div class="value">{{ fmt(s.matching_total) }}</div></div>
      <div class="stat"><div class="label">领导奖池</div><div class="value">{{ fmt(s.leadership_total) }}</div></div>
      <div class="stat"><div class="label">回冲/调整</div><div class="value">{{ fmt(s.adjustment_total) }}</div></div>
      <div class="stat"><div class="label">本期应付</div><div class="value">{{ fmt(s.payable_total) }}</div></div>
      <div class="stat"><div class="label">残差（归租户）</div><div class="value">{{ fmt(s.residual_total) }}</div></div>
    </div>

    <el-empty v-if="!loaded && !loading" description="输入周期后点查询；没有结算数据时先到「结算接入」导入并计算" />

    <template v-if="cfg">
      <h4>当前生效计酬参数</h4>
      <el-table :data="gradeRows" size="small" border style="max-width: 640px">
        <el-table-column prop="gen" label="代数" width="80" />
        <el-table-column prop="rate" label="比例" width="110" />
        <el-table-column prop="gate" label="解锁条件（活跃直推数）" />
      </el-table>
      <p class="muted" style="margin-top: 8px">
        匹配奖 {{ (Number(cfg.matching_rate) * 100).toFixed(0) }}% × 直推个人级差收入 ｜ 总拨出封顶 {{ (Number(cfg.payout_cap) * 100).toFixed(0) }}%
      </p>
    </template>
  </el-card>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { auth, currentPeriod, fmt } from '../../store'

const period = ref(currentPeriod())
const loading = ref(false)
const loaded = ref(false)
const s = ref({})
const cfg = ref(null)

const gradeRows = computed(() => {
  if (!cfg.value) return []
  return Object.keys(cfg.value.grade_rates).map((k) => ({
    gen: 'L' + k,
    rate: (Number(cfg.value.grade_rates[k]) * 100).toFixed(0) + '%',
    gate: '≥ ' + (cfg.value.grade_gates ? cfg.value.grade_gates[k] ?? '—' : '—'),
  }))
})

async function load() {
  loading.value = true
  loaded.value = false
  try {
    const list = (await api.get(`/ledger/summary?period=${encodeURIComponent(period.value)}`)).data
    s.value = list[0] || {}
    loaded.value = true
    const r = (await api.get(`/tenants/${auth.tenantId}/rules`)).data
    cfg.value = r.effective
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
