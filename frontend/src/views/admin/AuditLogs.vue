<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">审计日志</h1>
        <p class="page-desc">平台级操作留痕：打款、结算、风控处置与租户管理都会落一条审计记录。</p>
      </div>
    </div>

    <div class="period-bar">
      <el-input
        v-model="tenantId"
        placeholder="租户ID（留空 = 全部）"
        clearable
        style="width: 170px"
        @keyup.enter="load"
      />
      <el-input
        v-model="action"
        placeholder="动作前缀，如 payout / tenant / risk"
        clearable
        style="width: 280px"
        @keyup.enter="load"
      />
      <el-button type="primary" :loading="loading" @click="load">查询</el-button>
      <span class="muted">本次返回 {{ rows.length }} 条（上限 300 条）</span>
    </div>

    <SectionCard title="日志明细" desc="时间按本地时区显示；详情过长时鼠标悬停可看全文">
      <div class="table-wrap">
        <el-table :data="rows" v-loading="loading" size="small">
          <el-table-column prop="id" label="ID" width="76" align="right">
            <template #default="{ row }"><span class="num">{{ row.id }}</span></template>
          </el-table-column>
          <el-table-column label="时间" width="164">
            <template #default="{ row }">
              <span class="num time">{{ fmtTime(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="tenant_id" label="租户ID" width="90" align="right">
            <template #default="{ row }"><span class="num">{{ row.tenant_id }}</span></template>
          </el-table-column>
          <el-table-column prop="actor_username" label="操作人" width="130">
            <template #default="{ row }">
              <span class="entity">{{ row.actor_username }}</span>
            </template>
          </el-table-column>
          <el-table-column label="动作" width="220">
            <template #default="{ row }">
              <span class="chip mono-chip" :title="row.action">{{ row.action }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="detail" label="详情" min-width="240">
            <template #default="{ row }">
              <span class="detail-text" :title="row.detail">{{ row.detail }}</span>
            </template>
          </el-table-column>

          <template #empty>
            <EmptyState
              title="没有匹配的审计记录"
              desc="当前筛选（租户ID / 动作前缀）下没有日志。清空其中一个条件，或换个前缀试试，例如 payout、tenant、risk。"
            >
              <el-button size="small" @click="resetFilter">清空筛选</el-button>
            </EmptyState>
          </template>
        </el-table>
      </div>
    </SectionCard>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const tenantId = ref('')
const action = ref('')
const rows = ref([])
const loading = ref(false)

// 仅 UI 便利：清空两个筛选条件后重新查询
function resetFilter() {
  tenantId.value = ''
  action.value = ''
  load()
}

async function load() {
  loading.value = true
  try {
    const q = new URLSearchParams()
    if (tenantId.value) q.set('tenant_id', tenantId.value)
    if (action.value) q.set('action', action.value)
    q.set('limit', '300')
    rows.value = (await api.get(`/platform/audit-logs?${q.toString()}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.time {
  white-space: nowrap;
  color: var(--text-2);
}

.entity {
  font-weight: 500;
  color: var(--text-1);
}

.mono-chip {
  max-width: 100%;
  font-family: var(--font-mono);
  font-size: var(--fs-xs);
  letter-spacing: -0.01em;
  overflow: hidden;
  text-overflow: ellipsis;
}

.detail-text {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: var(--text-2);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

@media (max-width: 768px) {
  .period-bar > .el-input {
    width: 100% !important;
  }
}
</style>
