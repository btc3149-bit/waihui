<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">我的收款地址</h1>
        <p class="page-desc">用于平台向你打款 USDT 的地址绑定与变更。</p>
      </div>
    </div>

    <div class="notice">
      <span class="notice-icon"><AppIcon name="clock" :size="16" /></span>
      <p class="notice-text">首次绑定即生效并锁定；修改地址需要 48 小时冷静期。请只填写你自己的地址。</p>
    </div>

    <SectionCard title="当前绑定" desc="展示当前生效与待生效的收款地址。">
      <div v-if="loading" class="stack-sm">
        <span class="sk sk-line" style="width: 32%"></span>
        <div class="sk-block sk-addr"></div>
      </div>

      <div v-else-if="addr" class="addr-grid">
        <div class="addr-cell">
          <div class="addr-label">当前生效地址</div>
          <div v-if="addr.active_address" class="addr-box" :title="addr.active_address">
            <span v-for="(seg, i) in segments(addr.active_address)" :key="i" class="addr-seg">{{ seg }}</span>
          </div>
          <div v-else class="addr-none">未绑定</div>
          <div class="addr-meta">
            <span class="chip" :class="chainChip(addr.chain)">{{ addr.chain }}</span>
          </div>
        </div>

        <div class="addr-cell">
          <div class="addr-label">待生效地址</div>
          <div v-if="addr.pending_address" class="addr-box is-pending" :title="addr.pending_address">
            <span v-for="(seg, i) in segments(addr.pending_address)" :key="i" class="addr-seg">{{ seg }}</span>
          </div>
          <div v-else class="addr-none">—</div>
          <div class="addr-meta muted">生效时间：{{ fmtTime(addr.pending_effective_at) }}</div>
        </div>
      </div>

      <EmptyState
        v-else
        title="尚未绑定收款地址"
        desc="在下方填写 USDT 收款地址并选择链类型，保存后即可查看绑定结果。"
      />
    </SectionCard>

    <SectionCard title="绑定 / 修改地址" desc="请核对链类型与地址是否一致，保存后请留意上方的当前绑定状态。">
      <div v-if="nodeId">
        <el-form label-position="top" class="addr-form" @submit.prevent>
          <el-form-item label="USDT 收款地址" class="addr-field">
            <el-input v-model="address" placeholder="USDT 收款地址" @keyup.enter="save" />
          </el-form-item>
          <el-form-item label="链类型" class="chain-field">
            <el-select v-model="chain">
              <el-option label="TRC20" value="TRC20" />
              <el-option label="ERC20" value="ERC20" />
              <el-option label="BEP20" value="BEP20" />
            </el-select>
          </el-form-item>
        </el-form>
        <div class="form-actions">
          <el-button type="primary" :loading="saving" @click="save">保存地址</el-button>
        </div>
      </div>

      <EmptyState
        v-else-if="!loading"
        title="未找到你的节点"
        desc="当前账号下没有可用的节点记录，暂时无法设置收款地址；请联系团队长确认归属。"
      />
    </SectionCard>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const nodeId = ref(null)
const addr = ref(null)
const address = ref('')
const chain = ref('TRC20')
const saving = ref(false)
const loading = ref(true)

// 纯展示：地址按 8 位分段，便于逐段核对；完整值保留在 title 上
function segments(value) {
  const s = String(value || '')
  const out = []
  for (let i = 0; i < s.length; i += 8) out.push(s.slice(i, i + 8))
  return out
}
function chainChip(c) {
  if (!c) return ''
  return c === 'TRC20' ? 'is-brand' : 'is-info'
}

async function load() {
  loading.value = true
  try {
    const members = (await api.get('/members')).data
    if (!members.length) return
    nodeId.value = members[0].node_id
    addr.value = (await api.get(`/payouts/address/${nodeId.value}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!address.value.trim()) {
    ElMessage.warning('请填写地址')
    return
  }
  saving.value = true
  try {
    addr.value = (await api.put(`/payouts/address/${nodeId.value}`, { address: address.value.trim(), chain: chain.value })).data
    address.value = ''
    ElMessage.success('已保存')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.notice {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
  padding: 12px 14px;
  border-radius: var(--r-md);
  background: var(--gold-050);
  border: 1px solid color-mix(in srgb, var(--gold-600) 26%, var(--surface));
}

.notice-icon {
  display: inline-flex;
  align-items: center;
  color: var(--gold-600);
  flex: none;
  margin-top: 1px;
}

.notice-text {
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--text-1);
  min-width: 0;
}

.sk-addr {
  height: 64px;
  min-height: 64px;
}

.addr-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--sp-4);
}

.addr-cell {
  min-width: 0;
}

.addr-label {
  font-size: var(--fs-xs);
  letter-spacing: 0.02em;
  color: var(--text-3);
  margin-bottom: var(--sp-1);
}

.addr-box {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--sp-2);
  padding: 10px 12px;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--surface-2);
  min-width: 0;
}

.addr-box.is-pending {
  border-style: dashed;
  border-color: var(--line-strong);
  background: var(--surface);
}

.addr-seg {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
  line-height: 1.5;
  color: var(--text-1);
  letter-spacing: 0.01em;
}

.addr-none {
  padding: 10px 12px;
  border-radius: var(--r-sm);
  border: 1px dashed var(--line-strong);
  background: var(--surface-2);
  color: var(--text-3);
  font-size: var(--fs-sm);
}

.addr-meta {
  margin-top: var(--sp-2);
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.addr-form {
  display: flex;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.addr-field {
  flex: 1 1 320px;
  min-width: 0;
  margin-bottom: 0;
}

.chain-field {
  flex: 0 0 150px;
  width: 150px;
  margin-bottom: 0;
}

.chain-field :deep(.el-select) {
  width: 100%;
}

.form-actions {
  margin-top: var(--sp-4);
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

@media (max-width: 768px) {
  .addr-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--sp-3);
  }

  .chain-field {
    flex: 1 1 100%;
    width: 100%;
  }
}
</style>
