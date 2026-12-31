<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">计酬参数</h1>
        <p class="page-desc">默认继承平台模板，租户可在平台允许的范围内覆盖。左侧是你要写的覆盖，右侧是合并后的最终结果。</p>
      </div>
      <div class="page-actions">
        <el-button @click="load">
          <span class="btn-icon"><AppIcon name="refresh" :size="15" /><span>重置</span></span>
        </el-button>
        <el-button type="primary" :loading="saving" @click="save">
          <span class="btn-icon"><AppIcon name="check" :size="15" /><span>保存覆盖</span></span>
        </el-button>
      </div>
    </header>

    <div class="hint-block">
      <span class="hint-icon"><AppIcon name="shield" :size="16" /></span>
      <p class="hint-text">覆盖受平台约束：L1 不得低于 15%，门控不得降低，payout_cap 不得提高。留空保存即清除覆盖。</p>
    </div>

    <div class="rule-grid">
      <SectionCard title="本租户覆盖配置（可编辑）" desc="只写需要改的字段；保存时按 JSON 整体提交。">
        <div class="field">
          <label class="field-label" for="rule-override">覆盖内容（JSON）</label>
          <el-input
            id="rule-override"
            v-model="text"
            type="textarea"
            :rows="16"
            class="mono-input"
            placeholder='{"grade_rates": {"1": "0.16"}}'
          />
          <p class="field-note">
            留空保存即清除覆盖，回到平台模板默认值。保存成功后下方「合并后的生效参数」会同步刷新。
          </p>
        </div>
      </SectionCard>

      <SectionCard title="合并后的生效参数（只读）" desc="平台模板 + 本租户覆盖后的最终取值，不可在此修改。">
        <div class="stack">
          <div v-if="switchTiles.length" class="rule-summary">
            <div v-for="it in switchTiles" :key="it.label" class="summary-item">
              <span class="summary-label">{{ it.label }}</span>
              <span class="summary-value num">{{ it.value }}</span>
            </div>
          </div>

          <div v-if="rateRows.length" class="table-wrap">
            <el-table :data="rateRows" size="small" border>
              <el-table-column prop="gen" label="代数" width="80" />
              <el-table-column label="费率" width="100" align="right">
                <template #default="{ row }"><span class="num">{{ row.rate }}</span></template>
              </el-table-column>
              <el-table-column label="解锁条件（活跃直推数）">
                <template #default="{ row }"><span class="num">{{ row.gate }}</span></template>
              </el-table-column>
            </el-table>
          </div>

          <div class="field">
            <label class="field-label" for="rule-effective">完整生效参数（只读 JSON）</label>
            <el-input
              id="rule-effective"
              :model-value="JSON.stringify(effective, null, 2)"
              type="textarea"
              :rows="14"
              readonly
              class="mono-input is-readonly"
            />
          </div>
        </div>
      </SectionCard>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { auth } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'

const text = ref('')
const effective = ref({})
const saving = ref(false)

function pct(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? (n * 100).toFixed(0) + '%' : String(v)
}
function onOff(v) {
  if (v === null || v === undefined) return '—'
  return v ? '开启' : '关闭'
}

// 纯展示：把生效参数摊平成表格与摘要，便于核对（不做任何计算改写）
const rateRows = computed(() => {
  const cfg = effective.value || {}
  const rates = { ...(cfg.grade_rates || {}), ...(cfg.tier_extra_rates || {}) }
  const gates = { ...(cfg.grade_gates || {}), ...(cfg.tier_extra_gates || {}) }
  return Object.keys(rates)
    .sort((a, b) => Number(a) - Number(b))
    .map((k) => ({
      gen: 'L' + k,
      rate: pct(rates[k]),
      gate: gates[k] === undefined || gates[k] === null ? '—' : '≥ ' + gates[k],
    }))
})

const switchTiles = computed(() => {
  const cfg = effective.value || {}
  if (!Object.keys(cfg).length) return []
  return [
    { label: '匹配奖比例', value: pct(cfg.matching_rate) },
    { label: '总拨出封顶', value: pct(cfg.payout_cap) },
    { label: '匹配奖开关', value: onOff(cfg.matching_enabled) },
    { label: '活跃门控', value: onOff(cfg.active_gate_enabled) },
    { label: '动态压缩', value: onOff(cfg.dynamic_compression) },
    { label: '晋级机制', value: onOff(cfg.tier_enabled) },
  ]
})

async function load() {
  try {
    const r = (await api.get(`/tenants/${auth.tenantId}/rules`)).data
    text.value = r.override ? JSON.stringify(r.override, null, 2) : ''
    effective.value = r.effective
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function save() {
  let cfg = {}
  if (text.value.trim()) {
    try {
      cfg = JSON.parse(text.value)
    } catch (e) {
      ElMessage.error('JSON 格式错误：' + e.message)
      return
    }
  }
  saving.value = true
  try {
    await api.put(`/tenants/${auth.tenantId}/rules`, { config: cfg })
    ElMessage.success('已保存')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.btn-icon {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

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

.rule-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--sp-4);
  align-items: start;
}

.field-label {
  display: block;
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

.mono-input :deep(.el-textarea__inner) {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  line-height: 1.6;
}

.mono-input.is-readonly :deep(.el-textarea__inner) {
  background: var(--surface-2);
  color: var(--text-2);
}

.rule-summary {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: var(--sp-2);
}

.summary-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface-2);
  min-width: 0;
}

.summary-label {
  font-size: var(--fs-xs);
  color: var(--text-3);
  line-height: 1.4;
}

.summary-value {
  font-size: var(--fs-lg);
  font-weight: 600;
  color: var(--text-1);
  line-height: 1.3;
}

@media (max-width: 1100px) {
  .rule-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
