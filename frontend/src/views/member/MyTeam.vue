<template>
  <el-card>
    <div class="bar">
      <h3>我的团队</h3>
      <el-button type="primary" @click="openCreate">发展直推</el-button>
    </div>
    <el-table :data="tree" v-loading="loading" row-key="node_id" :tree-props="{ children: 'children' }" default-expand-all stripe>
      <el-table-column label="成员" min-width="200">
        <template #default="{ row }">
          {{ row.display_name }}（{{ row.username }}）
          <el-tag v-if="row.suspect" size="small" type="danger" style="margin-left: 6px">同源嫌疑</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="node_id" label="节点ID" width="90" />
      <el-table-column label="直推人数" width="90">
        <template #default="{ row }">{{ (row.children || []).length }}</template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dlg" title="发展直推（注册在我的节点下）" width="420px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="登录账号"><el-input v-model="form.username" /></el-form-item>
        <el-form-item label="登录密码"><el-input v-model="form.password" show-password placeholder="至少 8 位，含字母与数字" /></el-form-item>
        <el-form-item label="显示名称"><el-input v-model="form.display_name" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">创建</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { passwordError } from '../../password'

const tree = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const form = reactive({ username: '', password: '', display_name: '' })

async function load() {
  loading.value = true
  try {
    tree.value = (await api.get('/members/tree')).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { username: '', password: '', display_name: '' })
  dlg.value = true
}

async function submit() {
  if (!form.username || !form.password) {
    ElMessage.warning('请填写账号和密码')
    return
  }
  const pwErr = passwordError(form.password)
  if (pwErr) {
    ElMessage.warning(pwErr)
    return
  }
  saving.value = true
  try {
    await api.post('/members', { ...form })
    ElMessage.success('已发展直推')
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
