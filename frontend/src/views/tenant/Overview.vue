<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">子端概览</h1>
        <p class="page-desc">按周期核对业绩费池、级差、匹配、领导奖池与本期应付；数字来自已计算的结算单。</p>
      </div>
    </header>

    <div class="period-bar">
      <span class="filter-label">周期</span>
      <el-input v-model="period" placeholder="YYYY-MM" style="width: 140px" />
      <el-button type="primary" @click="load">
        <span class="btn-icon"><AppIcon name="search" :size="15" /><span>查询</span></span>
      </el-button>
    </div>

    <div class="stat-grid">
      <StatTile label="业绩费池" :value="fmt(s.pool_total)" :loading="loading" />
      <StatTile label="级差合计" :value="fmt(s.grade_total)" :loading="loading" />
      <StatTile label="匹配合计" :value="fmt(s.matching_total)" :loading="loading" />
      <StatTile label="领导奖池" :value="fmt(s.leadership_total)" :loading="loading" />
      <StatTile label="回冲/调整" :value="fmt(s.adjustment_total)" :loading="loading" />
      <StatTile label="本期应付" :value="fmt(s.payable_total)" tone="gold" :loading="loading" />
      <StatTile label="残差（归租户）" :value="fmt(s.residual_total)" tone="brand" :loading="loading" />
    </div>

    <EmptyState
      v-if="loaded && !loading && !hasData"
      title="该周期还没有结算数据"
      :desc="`${period || '当前周期'} 没有可展示的汇总。先到「结算接入」导入结算单并计算本期佣金，再回来查询。`"
    >
      <el-button type="primary" @click="$router.push('/tenant/settlements')">
        <span class="btn-icon"><AppIcon name="plug" :size="15" /><span>前往结算接入</span></span>
      </el-button>
    </EmptyState>

    <SectionCard v-if="cfg" title="当前生效计酬参数" desc="平台模板与本租户覆盖合并后的最终参数">
      <div class="table-wrap param-table">
        <el-table :data="gradeRows" size="small" border>
          <el-table-column prop="gen" label="代数" width="80" />
          <el-table-column prop="rate" label="比例" width="110">
            <template #default="{ row }"><span class="num">{{ row.rate }}</span></template>
          </el-table-column>
          <el-table-column prop="gate" label="解锁条件（活跃直推数）" />
        </el-table>
      </div>
      <p class="muted param-note">
        匹配奖 {{ (Number(cfg.matching_rate) * 100).toFixed(0) }}% × 直推个人级差收入 ｜ 总拨出封顶 {{ (Number(cfg.payout_cap) * 100).toFixed(0) }}%
      </p>
    </SectionCard>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { auth, currentPeriod, fmt } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const period = ref(currentPeriod())
const loading = ref(false)
const loaded = ref(false)
const s = ref({})
const cfg = ref(null)

const hasData = computed(() => Object.keys(s.value || {}).length > 0)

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

<style scoped>
.filter-label {
  font-size: var(--fs-sm);
  color: var(--text-3);
}

.btn-icon {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.param-table {
  max-width: 680px;
}

.param-note {
  margin-top: var(--sp-3);
  line-height: 1.55;
  font-variant-numeric: tabular-nums;
}
</style>
