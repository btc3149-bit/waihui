<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">我的交易账户</h1>
        <p class="page-desc">账户由团队长统一挂载，如需新增请联系你的团队长。</p>
      </div>
    </div>

    <div class="stat-grid">
      <StatTile
        v-for="t in tiles"
        :key="t.label"
        :label="t.label"
        :value="t.value"
        :hint="t.hint"
        :tone="t.tone"
        :loading="loading"
      />
    </div>

    <SectionCard title="已挂载账户" desc="券商 + 账户号 + master 账户">
      <div class="table-wrap">
        <el-table :data="rows" v-loading="loading" stripe>
          <el-table-column prop="id" label="ID" width="72" align="right">
            <template #default="{ row }"><span class="num">{{ row.id }}</span></template>
          </el-table-column>
          <el-table-column prop="broker" label="券商" min-width="140">
            <template #default="{ row }">
              <span class="acct-broker-name">{{ row.broker }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="account_no" label="账户号" min-width="200">
            <template #default="{ row }"><span class="num acct-no">{{ row.account_no }}</span></template>
          </el-table-column>
          <el-table-column prop="master_account" label="master 账户" min-width="200">
            <template #default="{ row }"><span class="num acct-no">{{ row.master_account || '—' }}</span></template>
          </el-table-column>
          <template #empty>
            <EmptyState
              v-if="!loading"
              title="还没有交易账户"
              desc="交易账户由团队长统一挂载；如需新增，请联系你的团队长在本节点下挂载账户。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const rows = ref([])
const loading = ref(true)

const tiles = computed(() => {
  const brokers = new Set(rows.value.map((r) => r.broker).filter(Boolean))
  return [
    { label: '已挂载账户', value: String(rows.value.length), hint: '挂在我节点下的交易账户', tone: 'brand' },
    { label: '涉及券商', value: String(brokers.size), hint: '上述账户覆盖的券商数量', tone: '' },
  ]
})

onMounted(async () => {
  loading.value = true
  try {
    rows.value = (await api.get('/accounts')).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.acct-broker-name {
  font-weight: 500;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.acct-no {
  font-size: var(--fs-sm);
  overflow-wrap: anywhere;
}
</style>
