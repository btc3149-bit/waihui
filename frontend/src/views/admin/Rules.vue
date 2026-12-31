<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">平台默认参数模板（封版）</h1>
        <p class="page-desc">计酬引擎的默认费率、门控、封顶与晋级规则。租户覆盖只能在此模板约束内调整。</p>
      </div>
      <div class="page-actions">
        <el-button @click="load">重置</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存模板</el-button>
      </div>
    </div>

    <p class="muted note">租户覆盖受平台下限约束（如 L1 ≥ 15%、门控不得降低、payout_cap 不得提高）。</p>

    <template v-if="loading">
      <div class="sk-block"></div>
      <div class="sk-block"></div>
    </template>

    <template v-else-if="cfg">
      <SectionCard title="级差费率" desc="L1–L10 各代费率（0 ~ 1），全部代数合计不得超过 0.90">
        <template #actions>
          <span class="chip">租户可覆盖</span>
          <span class="chip" :class="overSum ? 'is-danger' : 'is-gold'">合计 {{ sumText }}</span>
        </template>
        <div v-if="cfg.grade_rates" class="kv-grid">
          <div v-for="k in keysOf(cfg.grade_rates)" :key="k" class="kv">
            <label class="kv-label">L{{ k }}</label>
            <el-input
              size="small"
              :model-value="cfg.grade_rates[k]"
              @update:model-value="(v) => setVal(['grade_rates', k], v)"
            />
          </div>
        </div>
        <p v-else class="muted">模板中缺少 grade_rates 字段。</p>
      </SectionCard>

      <SectionCard title="级差门控" desc="各代所需活跃直推代数（整数），租户不得低于平台模板值">
        <template #actions>
          <span class="chip">租户可覆盖</span>
        </template>
        <div v-if="cfg.grade_gates" class="kv-grid">
          <div v-for="k in keysOf(cfg.grade_gates)" :key="k" class="kv">
            <label class="kv-label">L{{ k }} 门控</label>
            <el-input-number
              size="small"
              :controls="false"
              :min="0"
              :max="99"
              :model-value="Number(cfg.grade_gates[k])"
              @update:model-value="(v) => setVal(['grade_gates', k], v ?? 0)"
            />
          </div>
        </div>
        <p v-else class="muted">模板中缺少 grade_gates 字段。</p>
      </SectionCard>

      <SectionCard title="匹配与开关" desc="匹配奖计提口径与活跃门控总闸">
        <template #actions>
          <span class="chip">租户可覆盖</span>
        </template>
        <div class="kv-grid">
          <div v-if="'matching_rate' in cfg" class="kv">
            <label class="kv-label">匹配奖费率</label>
            <el-input
              size="small"
              :model-value="cfg.matching_rate"
              @update:model-value="(v) => setVal(['matching_rate'], v)"
            />
            <p class="kv-hint muted">直推个人实收级差收入合计 × 该费率（0 ~ 1）</p>
          </div>
          <div v-if="'matching_enabled' in cfg" class="kv kv--switch">
            <label class="kv-label">匹配奖开关</label>
            <el-switch
              :model-value="cfg.matching_enabled"
              @update:model-value="(v) => setVal(['matching_enabled'], v)"
            />
            <p class="kv-hint muted">关闭后不计算匹配奖</p>
          </div>
          <div v-if="'active_gate_enabled' in cfg" class="kv kv--switch">
            <label class="kv-label">活跃门控总闸</label>
            <el-switch
              :model-value="cfg.active_gate_enabled"
              @update:model-value="(v) => setVal(['active_gate_enabled'], v)"
            />
            <p class="kv-hint muted">关闭后不校验级差门控</p>
          </div>
          <div v-if="'dynamic_compression' in cfg" class="kv kv--switch">
            <label class="kv-label">动态压缩</label>
            <el-switch
              :model-value="cfg.dynamic_compression"
              @update:model-value="(v) => setVal(['dynamic_compression'], v)"
            />
            <p class="kv-hint muted">二期能力，默认关闭</p>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="封顶" desc="总拨出上限，超出部分留在租户（残差）">
        <template #actions>
          <span class="chip">租户可覆盖</span>
        </template>
        <div v-if="'payout_cap' in cfg" class="kv-grid">
          <div class="kv">
            <label class="kv-label">拨出封顶比例</label>
            <el-input
              size="small"
              :model-value="cfg.payout_cap"
              @update:model-value="(v) => setVal(['payout_cap'], v)"
            />
            <p class="kv-hint muted">总拨出 ≤ payout_cap × 业绩费池（0 ~ 1）</p>
          </div>
        </div>
        <p v-else class="muted">模板中缺少 payout_cap 字段。</p>
      </SectionCard>

      <SectionCard title="晋升机制" desc="按团队累计业绩费自动晋级，解锁额外代数或费率加成">
        <template #actions>
          <span class="chip">租户可覆盖</span>
          <span v-if="'tier_enabled' in cfg" class="chip" :class="cfg.tier_enabled ? 'is-ok' : ''">
            {{ cfg.tier_enabled ? '已启用' : '未启用' }}
          </span>
          <el-switch
            v-if="'tier_enabled' in cfg"
            :model-value="cfg.tier_enabled"
            @update:model-value="(v) => setVal(['tier_enabled'], v)"
          />
        </template>

        <div v-if="cfg.tier_rules" class="tier-list">
          <div v-for="(rule, name) in cfg.tier_rules" :key="name" class="tier">
            <div class="tier-head">
              <span class="chip is-brand">{{ name }}</span>
              <span class="muted">团队累计业绩费达标即晋级</span>
            </div>
            <div class="kv-grid">
              <div v-for="(val, f) in rule" :key="f" class="kv">
                <label class="kv-label">{{ TIER_FIELD[f] || f }}</label>
                <el-input-number
                  v-if="typeof val === 'number'"
                  size="small"
                  :controls="false"
                  :min="0"
                  :max="10"
                  :model-value="val"
                  @update:model-value="(v) => setVal(['tier_rules', name, f], v ?? 0)"
                />
                <el-input
                  v-else
                  size="small"
                  :model-value="val"
                  @update:model-value="(v) => setVal(['tier_rules', name, f], v)"
                />
              </div>
            </div>
          </div>
        </div>
        <p v-else class="muted">模板中缺少 tier_rules 字段。</p>
      </SectionCard>

      <SectionCard title="晋升解锁代数（L11 起）" desc="Silver / Gold 解锁的额外代数的费率与门控">
        <template #actions>
          <span class="chip">租户可覆盖</span>
        </template>
        <div class="sub-block">
          <h4 class="sub-title">解锁费率</h4>
          <div v-if="cfg.tier_extra_rates" class="kv-grid">
            <div v-for="k in keysOf(cfg.tier_extra_rates)" :key="k" class="kv">
              <label class="kv-label">L{{ k }}</label>
              <el-input
                size="small"
                :model-value="cfg.tier_extra_rates[k]"
                @update:model-value="(v) => setVal(['tier_extra_rates', k], v)"
              />
            </div>
          </div>
          <p v-else class="muted">模板中缺少 tier_extra_rates 字段。</p>
        </div>
        <div class="sub-block">
          <h4 class="sub-title">解锁门控</h4>
          <div v-if="cfg.tier_extra_gates" class="kv-grid">
            <div v-for="k in keysOf(cfg.tier_extra_gates)" :key="k" class="kv">
              <label class="kv-label">L{{ k }} 门控</label>
              <el-input-number
                size="small"
                :controls="false"
                :min="0"
                :max="99"
                :model-value="Number(cfg.tier_extra_gates[k])"
                @update:model-value="(v) => setVal(['tier_extra_gates', k], v ?? 0)"
              />
            </div>
          </div>
          <p v-else class="muted">模板中缺少 tier_extra_gates 字段。</p>
        </div>
      </SectionCard>

      <SectionCard
        v-if="cfg.min_rates"
        title="平台下限约束（min_rates）"
        desc="租户覆盖不得低于这些下限，仅平台侧可改，租户端拿不到该字段"
      >
        <template #actions>
          <span class="chip is-warn">仅平台</span>
        </template>
        <div class="kv-grid">
          <div v-for="k in keysOf(cfg.min_rates)" :key="k" class="kv">
            <label class="kv-label">L{{ k }} 下限</label>
            <el-input
              size="small"
              :model-value="cfg.min_rates[k]"
              @update:model-value="(v) => setVal(['min_rates', k], v)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard
        v-if="extraKeys.length"
        title="未分组字段"
        desc="以下字段不在当前模板分组内，按原文保留，保存时不会被丢弃"
      >
        <dl class="extra-list">
          <div v-for="k in extraKeys" :key="k" class="extra-row">
            <dt class="mono-code">{{ k }}</dt>
            <dd class="extra-val num">{{ stringify(cfg[k]) }}</dd>
          </div>
        </dl>
      </SectionCard>
    </template>

    <div v-else class="parse-err">
      <div class="parse-head">
        <AppIcon name="alert-triangle" :size="16" />
        <span class="parse-title">JSON 格式错误，分组网格暂不可用</span>
      </div>
      <p class="muted">{{ parseError }}</p>
      <p class="muted">在下方「原始 JSON」里修正后网格会自动恢复；保存仍按文本提交。</p>
    </div>

    <SectionCard title="原始 JSON" desc="分组网格的修改实时回写到这里；也可直接编辑文本，保存以文本为准">
      <el-input v-model="text" type="textarea" :rows="18" class="json-area" />
    </SectionCard>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'

const text = ref('')
const saving = ref(false)
// 初始视为加载中：首屏避免把空文本当成「JSON 格式错误」
const loading = ref(true)

const TIER_FIELD = {
  threshold: '晋级门槛（累计业绩费）',
  extra_generations: '解锁额外代数',
  rate_bonus: '费率加成',
  leadership_pool_share: '领导奖池分成',
}

const KNOWN_KEYS = [
  'grade_rates',
  'grade_gates',
  'matching_rate',
  'matching_enabled',
  'payout_cap',
  'active_gate_enabled',
  'dynamic_compression',
  'tier_enabled',
  'tier_rules',
  'tier_extra_rates',
  'tier_extra_gates',
  'min_rates',
]

const parsed = computed(() => {
  try {
    const obj = JSON.parse(text.value)
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) {
      return { ok: false, obj: null, msg: '模板顶层必须是一个 JSON 对象' }
    }
    return { ok: true, obj, msg: '' }
  } catch (e) {
    return { ok: false, obj: null, msg: e.message }
  }
})

const cfg = computed(() => (parsed.value.ok ? parsed.value.obj : null))
const parseError = computed(() => parsed.value.msg)

const extraKeys = computed(() => {
  if (!cfg.value) return []
  return Object.keys(cfg.value).filter((k) => !KNOWN_KEYS.includes(k))
})

// 只读展示：级差费率合计（后端上限 0.90）
const rateSum = computed(() => {
  const rates = cfg.value && cfg.value.grade_rates
  if (!rates || typeof rates !== 'object') return null
  const vals = Object.values(rates).map(Number)
  if (vals.some((n) => !Number.isFinite(n))) return null
  return vals.reduce((a, b) => a + b, 0)
})
const sumText = computed(() => (rateSum.value === null ? '—' : rateSum.value.toFixed(2)))
const overSum = computed(() => rateSum.value !== null && rateSum.value > 0.9)

// 仅展示：按数值排序的键（L1..L10 之类）
function keysOf(o) {
  if (!o || typeof o !== 'object' || Array.isArray(o)) return []
  const ks = Object.keys(o)
  return ks.every((k) => /^\d+$/.test(k))
    ? ks.slice().sort((a, b) => Number(a) - Number(b))
    : ks
}

function stringify(v) {
  try {
    return JSON.stringify(v)
  } catch {
    return String(v)
  }
}

// 网格编辑：改的是同一份 JSON 文本，落盘口径与手改文本完全一致
function setVal(path, value) {
  if (!parsed.value.ok) return
  const obj = JSON.parse(text.value)
  let cur = obj
  for (let i = 0; i < path.length - 1; i += 1) {
    cur = cur[path[i]]
  }
  cur[path[path.length - 1]] = value
  text.value = JSON.stringify(obj, null, 2)
}

async function load() {
  loading.value = true
  try {
    const cfgData = (await api.get('/platform/rules')).data.config
    text.value = JSON.stringify(cfgData, null, 2)
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function save() {
  let cfgOut
  try {
    cfgOut = JSON.parse(text.value)
  } catch (e) {
    ElMessage.error('JSON 格式错误：' + e.message)
    return
  }
  saving.value = true
  try {
    await api.put('/platform/rules', { config: cfgOut })
    ElMessage.success('平台模板已保存')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.note {
  max-width: 96ch;
  line-height: 1.6;
}

/* 键值表单网格 */
.kv-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: var(--sp-3) var(--sp-4);
  align-items: start;
}

.kv {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
}

.kv--switch {
  align-items: flex-start;
}

.kv :deep(.el-input-number) {
  width: 100%;
}

.kv-label {
  font-size: var(--fs-xs);
  font-weight: 500;
  color: var(--text-2);
  line-height: 1.4;
}

.kv-hint {
  font-size: var(--fs-xs);
  line-height: 1.45;
}

/* 晋升分组 */
.tier-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.tier {
  padding: var(--sp-3);
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  min-width: 0;
}

.tier-head {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  margin-bottom: var(--sp-3);
}

.sub-block + .sub-block {
  margin-top: var(--sp-4);
  padding-top: var(--sp-4);
  border-top: 1px solid var(--line);
}

.sub-title {
  margin-bottom: var(--sp-3);
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-2);
}

/* 未分组字段 */
.extra-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin: 0;
}

.extra-row {
  display: flex;
  align-items: baseline;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.extra-val {
  color: var(--text-2);
  font-size: var(--fs-sm);
  overflow-wrap: anywhere;
}

.mono-code {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  color: var(--text-1);
}

/* 解析错误提示 */
.parse-err {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  padding: var(--sp-3) var(--sp-4);
  background: var(--surface);
  border: 1px solid var(--line);
  border-left: 3px solid var(--danger);
  border-radius: var(--r-md);
}

.parse-head {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  color: var(--danger);
}

.parse-title {
  font-size: var(--fs-sm);
  font-weight: 600;
}

/* 原始 JSON 文本框 */
.json-area :deep(.el-textarea__inner) {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  line-height: 1.6;
  color: var(--text-1);
}

@media (max-width: 768px) {
  .kv-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--sp-2) var(--sp-3);
  }
}
</style>
