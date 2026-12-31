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
        <template #default="{ row }">{{ planLabel(row.billing_plan) }}</template>
      </el-table-column>
      <el-table-column label="配额（推广员 / 节点）" width="170">
        <template #default="{ row }">{{ row.max_members }} / {{ row.max_nodes }}</template>
      </el-table-column>
      <el-table-column label="创建时间" width="160"><template #default="{ row }">{{ fmtTime(row.created_at) }}</template></el-table-column>
      <el-table-column label="操作" width="420">
        <template #default="{ row }">
          <el-button size="small" :type="row.status === 'active' ? 'warning' : 'success'" @click="toggle(row)">
            {{ row.status === 'active' ? '停用' : '启用' }}
          </el-button>
          <el-button size="small" @click="issueCred(row)">签发 API 凭证</el-button>
          <el-button size="small" @click="openQuota(row)">配额</el-button>
          <el-button size="small" @click="openUsers(row)">用户 / 重置密码</el-button>
          <el-button size="small" @click="openProbe(row)">接口自检</el-button>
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
        同一个凭证也用于 PAMM API 推送（POST /api/v1/pamm/settlements，X-API-Key 头）。
      </p>
      <el-input :model-value="credKey" readonly style="font-family: monospace" />
      <template #footer>
        <el-button @click="probeFromCred">接口自检</el-button>
        <el-button type="primary" @click="credDlg = false">我已保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="probeDlg" :title="`接口自检：${probeTenant.name || ''}`" width="520px">
      <el-form :model="probeForm" label-width="110px">
        <el-form-item label="接口">
          <el-select v-model="probeForm.kind" style="width: 100%">
            <el-option label="MT5 connector（/connector/whoami）" value="connector" />
            <el-option label="PAMM API（/pamm/whoami）" value="pamm" />
          </el-select>
        </el-form-item>
        <el-form-item label="API 凭证">
          <el-input v-model="probeForm.key" show-password placeholder="fx_ 开头的凭证（X-API-Key）" style="font-family: monospace" />
        </el-form-item>
      </el-form>
      <pre v-if="probeResult" class="probe-result">{{ probeResult }}</pre>
      <template #footer>
        <el-button @click="probeDlg = false">关闭</el-button>
        <el-button type="primary" :loading="probeLoading" @click="runProbe">自检</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="usersDlg" :title="`租户用户：${usersTenant.name || ''}`" width="620px">
      <el-table :data="users" v-loading="usersLoading" stripe size="small">
        <el-table-column prop="id" label="用户ID" width="80" />
        <el-table-column prop="username" label="账号" />
        <el-table-column prop="display_name" label="显示名称" />
        <el-table-column label="角色" width="110">
          <template #default="{ row }">{{ row.role === 'tenant_leader' ? '团队长' : row.role === 'promoter' ? '推广员' : row.role }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110">
          <template #default="{ row }">
            <el-button size="small" @click="openReset(row)">重置密码</el-button>
          </template>
        </el-table-column>
      </el-table>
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

    <el-dialog v-model="dlg" title="新建团队长租户" width="480px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="团队名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="租户编码"><el-input v-model="form.code" placeholder="小写字母/数字，如 team-a" /></el-form-item>
        <el-form-item label="团队长账号"><el-input v-model="form.leader_username" /></el-form-item>
        <el-form-item label="团队长密码"><el-input v-model="form.leader_password" show-password placeholder="至少 8 位，含字母与数字" /></el-form-item>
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
import { fmtTime, planLabel } from '../../store'
import { passwordError } from '../../password'

const rows = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const credDlg = ref(false)
const credKey = ref('')
const quotaDlg = ref(false)
const quotaForm = reactive({ id: null, billing_plan: 'free', max_members: 1000, max_nodes: 10000 })
const form = reactive({ name: '', code: '', leader_username: '', leader_password: '', platform_route: 'escrow' })
const usersDlg = ref(false)
const usersLoading = ref(false)
const usersTenant = reactive({ id: null, name: '' })
const users = ref([])
const resetDlg = ref(false)
const resetTarget = reactive({ tenant_id: null, user_id: null, username: '' })
const resetForm = reactive({ new_password: '', confirm: '' })
const probeDlg = ref(false)
const probeLoading = ref(false)
const probeTenant = reactive({ id: null, name: '' })
const probeForm = reactive({ kind: 'connector', key: '' })
const probeResult = ref('')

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
  const pwErr = passwordError(form.leader_password)
  if (pwErr) {
    ElMessage.warning(pwErr)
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

async function openUsers(row) {
  Object.assign(usersTenant, { id: row.id, name: row.name })
  users.value = []
  usersDlg.value = true
  usersLoading.value = true
  try {
    users.value = (await api.get(`/tenants/${row.id}/users`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    usersLoading.value = false
  }
}

function openReset(user) {
  Object.assign(resetTarget, { tenant_id: usersTenant.id, user_id: user.id, username: user.username })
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
    await api.put(`/tenants/${resetTarget.tenant_id}/users/${resetTarget.user_id}/reset-password`, {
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

function openProbe(row) {
  Object.assign(probeTenant, { id: row.id, name: row.name })
  Object.assign(probeForm, { kind: 'connector', key: '' })
  probeResult.value = ''
  probeDlg.value = true
}

function probeFromCred() {
  Object.assign(probeTenant, { id: null, name: '刚签发的凭证' })
  Object.assign(probeForm, { kind: 'connector', key: credKey.value })
  probeResult.value = ''
  probeDlg.value = true
}

async function runProbe() {
  const key = (probeForm.key || '').trim()
  if (!key) {
    ElMessage.warning('请填写 API 凭证')
    return
  }
  probeLoading.value = true
  probeResult.value = ''
  try {
    // 自检用的假 Key 会返回 401，这里显式跳过全局 401 登出拦截（否则会把超管踢下线）
    const hdr = { headers: { 'X-API-Key': key }, skipAuthRedirect: true }
    const r = probeForm.kind === 'pamm'
      ? await api.get('/pamm/whoami', hdr)
      : await api.get('/connector/whoami', hdr)
    probeResult.value = JSON.stringify(r.data, null, 2)
    ElMessage.success('凭证有效，租户启用')
  } catch (e) {
    probeResult.value = errMsg(e)
    ElMessage.error(errMsg(e))
  } finally {
    probeLoading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.probe-result {
  background: #f5f7fa;
  border: 1px solid #e4e7ed;
  border-radius: 4px;
  padding: 8px 10px;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}
</style>
