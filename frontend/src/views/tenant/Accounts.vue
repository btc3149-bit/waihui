<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">交易账户</h1>
        <p class="page-desc">交易账户挂在成员节点下，不占树位。一个节点可挂多个券商账户，账户号是结算单里的匹配键。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">
          <span class="btn-icon"><AppIcon name="plus" :size="15" /><span>新增账户</span></span>
        </el-button>
      </div>
    </header>

    <div v-if="rows.length || loading" class="table-wrap">
      <el-table :data="rows" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="70" class-name="num" />
        <el-table-column prop="member_node_id" label="节点ID" width="90" class-name="num" />
        <el-table-column label="券商 / master 账户" min-width="220">
          <template #default="{ row }">
            <div class="cell-broker">{{ row.broker }}</div>
            <div class="cell-master num">{{ row.master_account || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="account_no" label="账户号" min-width="200">
          <template #default="{ row }"><span class="num account-no">{{ row.account_no }}</span></template>
        </el-table-column>
      </el-table>
    </div>
    <EmptyState
      v-else
      title="还没有挂载交易账户"
      desc="先确认归属树里已有成员节点，再为成员的券商账户建立挂载；结算导入时用账户号识别归属。"
    >
      <el-button type="primary" @click="openCreate">新增账户</el-button>
    </EmptyState>

    <el-dialog v-model="dlg" title="新增交易账户" width="480px">
      <el-form :model="form" label-position="top">
        <div class="form-group">
          <div class="form-group-title">归属</div>
          <el-form-item label="归属节点">
            <el-select v-model="form.member_node_id" filterable placeholder="选择成员节点" style="width: 100%">
              <el-option v-for="m in members" :key="m.node_id" :label="`${m.display_name}（${m.username}）`" :value="m.node_id" />
            </el-select>
          </el-form-item>
          <el-form-item label="券商">
            <el-select v-model="form.broker" filterable allow-create default-first-option placeholder="选择或输入券商" style="width: 100%">
              <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.name" />
            </el-select>
          </el-form-item>
        </div>
        <div class="form-group">
          <div class="form-group-title">账户标识</div>
          <el-form-item label="账户号">
            <el-input v-model="form.account_no" class="mono-input" placeholder="结算单中的 investor 账户号" />
          </el-form-item>
          <el-form-item label="master 账户">
            <el-input v-model="form.master_account" class="mono-input" placeholder="可选" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import AppIcon from '../../components/AppIcon.vue'
import EmptyState from '../../components/EmptyState.vue'

const rows = ref([])
const members = ref([])
const brokers = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const form = reactive({ member_node_id: null, broker: '', account_no: '', master_account: '' })

async function load() {
  loading.value = true
  try {
    const [a, m, b] = await Promise.all([api.get('/accounts'), api.get('/members'), api.get('/catalog/brokers')])
    rows.value = a.data
    members.value = m.data
    brokers.value = b.data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { member_node_id: members.value[0] ? members.value[0].node_id : null, broker: brokers.value[0] ? brokers.value[0].name : '', account_no: '', master_account: '' })
  dlg.value = true
}

async function submit() {
  if (!form.member_node_id || !form.broker || !form.account_no) {
    ElMessage.warning('请填写完整')
    return
  }
  saving.value = true
  try {
    await api.post('/accounts', { ...form })
    ElMessage.success('账户已保存')
    dlg.value = false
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

.cell-broker {
  font-weight: 600;
  color: var(--text-1);
  line-height: 1.4;
}

.cell-master {
  margin-top: 2px;
  font-size: var(--fs-xs);
  color: var(--text-3);
  line-height: 1.4;
  word-break: break-all;
}

.account-no {
  font-size: var(--fs-md);
  word-break: break-all;
}

.form-group + .form-group {
  margin-top: var(--sp-2);
  padding-top: var(--sp-3);
  border-top: 1px dashed var(--line);
}

.form-group-title {
  margin-bottom: var(--sp-2);
  font-size: var(--fs-xs);
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--text-3);
}

.form-group :deep(.el-form-item) {
  margin-bottom: var(--sp-3);
}

.form-group :deep(.el-form-item:last-child) {
  margin-bottom: 0;
}

.mono-input :deep(.el-input__inner) {
  font-family: var(--font-mono);
  letter-spacing: -0.01em;
}
</style>
