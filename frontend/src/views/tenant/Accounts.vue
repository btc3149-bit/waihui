<template>
  <el-card>
    <div class="bar">
      <h3>交易账户（挂在成员节点下，不占树位）</h3>
      <el-button type="primary" @click="openCreate">新增账户</el-button>
    </div>
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="member_node_id" label="节点ID" width="90" />
      <el-table-column prop="broker" label="券商" width="140" />
      <el-table-column prop="account_no" label="账户号" />
      <el-table-column prop="master_account" label="master 账户" />
    </el-table>

    <el-dialog v-model="dlg" title="新增交易账户" width="460px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="归属节点">
          <el-select v-model="form.member_node_id" filterable style="width: 100%">
            <el-option v-for="m in members" :key="m.node_id" :label="`${m.display_name}（${m.username}）`" :value="m.node_id" />
          </el-select>
        </el-form-item>
        <el-form-item label="券商">
          <el-select v-model="form.broker" filterable allow-create default-first-option placeholder="选择或输入券商" style="width: 100%">
            <el-option v-for="b in brokers" :key="b.id" :label="b.name" :value="b.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="账户号"><el-input v-model="form.account_no" /></el-form-item>
        <el-form-item label="master账户"><el-input v-model="form.master_account" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'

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
