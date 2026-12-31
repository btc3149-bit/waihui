<template>
  <el-card>
    <div class="bar">
      <h3>归属树（一人一节点 · 父节点注册时锁定）</h3>
      <el-button type="primary" @click="openCreate">发展成员</el-button>
    </div>
    <el-table
      :data="tree"
      v-loading="loading"
      row-key="node_id"
      :tree-props="{ children: 'children' }"
      default-expand-all
      stripe
    >
      <el-table-column label="成员" min-width="200">
        <template #default="{ row }">
          {{ row.display_name }}（{{ row.username }}）
          <el-tag v-if="row.role === 'tenant_leader'" size="small" type="warning" style="margin-left: 6px">团队长</el-tag>
          <el-tag v-if="row.suspect" size="small" type="danger" style="margin-left: 6px">同源嫌疑</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="node_id" label="节点ID" width="90" />
      <el-table-column prop="parent_node_id" label="上级节点" width="90" />
      <el-table-column label="等级" width="90">
        <template #default="{ row }">
          <el-tag :type="row.tier === 'Gold' ? 'warning' : row.tier === 'Silver' ? 'success' : 'info'" size="small">
            {{ row.tier || 'Regular' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="直推人数" width="90">
        <template #default="{ row }">{{ (row.children || []).length }}</template>
      </el-table-column>
      <el-table-column label="状态" width="80">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">{{ row.status === 'active' ? '正常' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="110">
        <template #default="{ row }">
          <el-button v-if="row.role === 'promoter'" size="small" @click="openReset(row)">重置密码</el-button>
        </template>
      </el-table-column>
    </el-table>

    <h4 style="margin-top: 16px">晋级历史</h4>
    <el-table :data="tierHistory" v-loading="loading" stripe size="small">
      <el-table-column label="时间" width="160"><template #default="{ row }">{{ fmtTime(row.created_at) }}</template></el-table-column>
      <el-table-column prop="username" label="成员" width="160" />
      <el-table-column label="变化" width="180">
        <template #default="{ row }">{{ row.from_tier }} → {{ row.to_tier }}</template>
      </el-table-column>
      <el-table-column prop="period" label="周期" width="100" />
      <el-table-column label="团队累计业绩">
        <template #default="{ row }">{{ fmt(row.qualified_amount) }}</template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dlg" title="发展成员（注册时锁定上级）" width="460px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="上级节点">
          <el-select v-model="form.parent_node_id" filterable style="width: 100%">
            <el-option v-for="m in members" :key="m.node_id" :label="`${m.display_name}（${m.username}）`" :value="m.node_id" />
          </el-select>
        </el-form-item>
        <el-form-item label="登录账号"><el-input v-model="form.username" /></el-form-item>
        <el-form-item label="登录密码"><el-input v-model="form.password" show-password placeholder="至少 8 位，含字母与数字" /></el-form-item>
        <el-form-item label="显示名称"><el-input v-model="form.display_name" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resetDlg" :title="`重置密码：${resetTarget.username || ''}`" width="420px">
      <el-form :model="resetForm" label-width="100px">
        <el-form-item label="新密码"><el-input v-model="resetForm.new_password" show-password placeholder="至少 8 位，含字母与数字" /></el-form-item>
        <el-form-item label="确认新密码"><el-input v-model="resetForm.confirm" show-password /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitReset">重置</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { auth, fmt, fmtTime } from '../../store'
import { passwordError } from '../../password'

const tree = ref([])
const members = ref([])
const tierHistory = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const form = reactive({ parent_node_id: null, username: '', password: '', display_name: '' })
const resetDlg = ref(false)
const resetTarget = reactive({ user_id: null, username: '' })
const resetForm = reactive({ new_password: '', confirm: '' })

async function load() {
  loading.value = true
  try {
    const [treeRes, membersRes, tierRes] = await Promise.all([
      api.get('/members/tree'),
      api.get('/members'),
      api.get(`/tenants/${auth.tenantId}/tier-history`),
    ])
    tree.value = treeRes.data
    members.value = membersRes.data
    tierHistory.value = tierRes.data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { parent_node_id: members.value[0] ? members.value[0].node_id : null, username: '', password: '', display_name: '' })
  dlg.value = true
}

async function submit() {
  if (!form.parent_node_id || !form.username || !form.password) {
    ElMessage.warning('请填写完整')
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
    ElMessage.success('成员已创建，可登录成员端')
    dlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

function openReset(row) {
  Object.assign(resetTarget, { user_id: row.user_id, username: row.username })
  Object.assign(resetForm, { new_password: '', confirm: '' })
  resetDlg.value = true
}

async function submitReset() {
  const err = passwordError(resetForm.new_password)
  if (err) {
    ElMessage.warning(err)
    return
  }
  if (resetForm.new_password !== resetForm.confirm) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  saving.value = true
  try {
    await api.put(`/tenants/${auth.tenantId}/users/${resetTarget.user_id}/reset-password`, {
      new_password: resetForm.new_password,
    })
    ElMessage.success('密码已重置')
    resetDlg.value = false
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
