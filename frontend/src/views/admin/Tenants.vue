<template>
  <el-card>
    <div class="bar">
      <h3>租户管理</h3>
      <el-button type="primary" @click="openCreate">新建团队长租户</el-button>
    </div>
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column prop="name" label="团队名称" />
      <el-table-column prop="code" label="编码" width="140" />
      <el-table-column label="结算路线" width="150">
        <template #default="{ row }">
          <el-tag :type="row.platform_route === 'cascade' ? 'success' : 'warning'">
            {{ row.platform_route === 'cascade' ? '券商 cascade' : '平台代收代付' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'danger'">
            {{ row.status === 'active' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="套餐" width="110">
        <template #default="{ row }">{{ row.billing_plan }}</template>
      </el-table-column>
      <el-table-column label="配额（推广员 / 节点）" width="170">
        <template #default="{ row }">{{ row.max_members }} / {{ row.max_nodes }}</template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" width="220" />
      <el-table-column label="操作" width="320">
        <template #default="{ row }">
          <el-button size="small" :type="row.status === 'active' ? 'warning' : 'success'" @click="toggle(row)">
            {{ row.status === 'active' ? '停用' : '启用' }}
          </el-button>
          <el-button size="small" @click="issueCred(row)">签发 API 凭证</el-button>
          <el-button size="small" @click="openQuota(row)">配额</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="quotaDlg" title="计费套餐与配额（留位）" width="440px">
      <el-form :model="quotaForm" label-width="110px">
        <el-form-item label="套餐">
          <el-select v-model="quotaForm.billing_plan" style="width: 100%">
            <el-option label="free（免费）" value="free" />
            <el-option label="pro（专业）" value="pro" />
            <el-option label="enterprise（企业）" value="enterprise" />
          </el-select>
        </el-form-item>
        <el-form-item label="推广员上限"><el-input-number v-model="quotaForm.max_members" :min="0" /></el-form-item>
        <el-form-item label="节点上限"><el-input-number v-model="quotaForm.max_nodes" :min="0" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="quotaDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveQuota">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="credDlg" title="API 凭证（明文只显示一次）" width="560px">
      <p class="muted">
        给 MT5 connector 用：放到 Windows VPS 的环境变量 FOREX_CONNECTOR_API_KEY，不要写进配置文件或仓库。
      </p>
      <el-input :model-value="credKey" readonly style="font-family: monospace" />
      <template #footer>
        <el-button type="primary" @click="credDlg = false">我已保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="dlg" title="新建团队长租户" width="480px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="团队名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="租户编码"><el-input v-model="form.code" placeholder="小写字母/数字，如 team-a" /></el-form-item>
        <el-form-item label="团队长账号"><el-input v-model="form.leader_username" /></el-form-item>
        <el-form-item label="团队长密码"><el-input v-model="form.leader_password" show-password /></el-form-item>
        <el-form-item label="结算路线">
          <el-select v-model="form.platform_route" style="width: 100%">
            <el-option label="平台代收代付（escrow）" value="escrow" />
            <el-option label="券商 cascade" value="cascade" />
          </el-select>
        </el-form-item>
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
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'

const rows = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const credDlg = ref(false)
const credKey = ref('')
const quotaDlg = ref(false)
const quotaForm = reactive({ id: null, billing_plan: 'free', max_members: 1000, max_nodes: 10000 })
const form = reactive({ name: '', code: '', leader_username: '', leader_password: '', platform_route: 'escrow' })

async function load() {
  loading.value = true
  try {
    rows.value = (await api.get('/tenants')).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { name: '', code: '', leader_username: '', leader_password: '', platform_route: 'escrow' })
  dlg.value = true
}

async function submit() {
  if (!form.name || !form.code || !form.leader_username || !form.leader_password) {
    ElMessage.warning('请填写完整')
    return
  }
  saving.value = true
  try {
    await api.post('/tenants', { ...form })
    ElMessage.success('租户已创建，团队长可登录子端')
    dlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function toggle(row) {
  const next = row.status === 'active' ? 'disabled' : 'active'
  try {
    await ElMessageBox.confirm(`确认${next === 'disabled' ? '停用' : '启用'}租户「${row.name}」？`, '提示')
    await api.patch(`/tenants/${row.id}`, { status: next })
    ElMessage.success('已更新')
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(errMsg(e))
  }
}

function openQuota(row) {
  Object.assign(quotaForm, {
    id: row.id,
    billing_plan: row.billing_plan || 'free',
    max_members: row.max_members ?? 1000,
    max_nodes: row.max_nodes ?? 10000,
  })
  quotaDlg.value = true
}

async function saveQuota() {
  saving.value = true
  try {
    await api.patch(`/tenants/${quotaForm.id}`, {
      billing_plan: quotaForm.billing_plan,
      max_members: quotaForm.max_members,
      max_nodes: quotaForm.max_nodes,
    })
    ElMessage.success('配额已更新')
    quotaDlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function issueCred(row) {
  try {
    await ElMessageBox.confirm(`为租户「${row.name}」签发新的 API 凭证？`, '提示')
    const r = await api.post(`/tenants/${row.id}/api-credentials`)
    credKey.value = r.data.key
    credDlg.value = true
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(errMsg(e))
  }
}

onMounted(load)
</script>
