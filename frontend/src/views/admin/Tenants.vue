<template>
  <div class="page">
    <header class="page-head">
      <div class="page-heading">
        <h1 class="page-title">租户管理</h1>
        <p class="page-desc">
          平台下的团队长租户：结算路线、计费套餐与配额、API 凭证、租户用户与重置密码都在这里维护。
        </p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="load">
          <AppIcon name="refresh" :size="16" />
          <span class="btn-label">刷新</span>
        </el-button>
        <el-button type="primary" @click="openCreate">
          <AppIcon name="plus" :size="16" />
          <span class="btn-label">新建租户</span>
        </el-button>
      </div>
    </header>

    <div class="stat-grid">
      <StatTile label="租户总数" :value="rows.length" :hint="`停用 ${disabledCount} 个`" :loading="loading" />
      <StatTile label="启用中" :value="activeCount" tone="brand" :hint="activePct" :loading="loading" />
      <StatTile
        label="券商 cascade 路线"
        :value="cascadeCount"
        :hint="`平台代收代付 ${escrowCount} 个`"
        :loading="loading"
      />
      <StatTile
        label="推广员配额合计"
        :value="fmtInt(sumMembers)"
        :hint="`节点配额合计 ${fmtInt(sumNodes)}`"
        :loading="loading"
      />
    </div>

    <div class="table-wrap">
      <el-table :data="rows" v-loading="loading" stripe>
        <el-table-column prop="id" label="ID" width="56" />
        <el-table-column prop="name" label="团队名称" min-width="130">
          <template #default="{ row }">
            <div class="name-cell">
              <span class="cell-name">{{ row.name }}</span>
              <span class="num cell-time">{{ fmtTime(row.created_at) }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="code" label="编码" width="110">
          <template #default="{ row }">
            <span class="num cell-code">{{ row.code }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结算路线" width="136">
          <template #default="{ row }">
            <span class="chip" :class="row.platform_route === 'cascade' ? 'is-ok' : 'is-warn'">
              {{ row.platform_route === 'cascade' ? '券商 cascade' : '平台代收代付' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="76">
          <template #default="{ row }">
            <span class="chip" :class="row.status === 'active' ? 'is-ok' : 'is-danger'">
              {{ row.status === 'active' ? '启用' : '停用' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="套餐" width="96">
          <template #default="{ row }">{{ planLabel(row.billing_plan) }}</template>
        </el-table-column>
        <el-table-column label="配额（推广员/节点）" width="172">
          <template #default="{ row }">
            <div class="quota">
              <div class="quota-row">
                <span class="quota-k">推广员</span>
                <span class="num quota-v" :class="{ 'is-warn': isZero(row.max_members) }">
                  {{ fmtQuota(row.max_members) }}
                </span>
              </div>
              <div class="quota-row">
                <span class="quota-k">节点</span>
                <span class="num quota-v" :class="{ 'is-warn': isZero(row.max_nodes) }">
                  {{ fmtQuota(row.max_nodes) }}
                </span>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <div class="ops">
              <el-button
                size="small"
                link
                :type="row.status === 'active' ? 'warning' : 'success'"
                @click="toggle(row)"
              >
                {{ row.status === 'active' ? '停用' : '启用' }}
              </el-button>
              <el-button size="small" link type="primary" @click="issueCred(row)">签发 API 凭证</el-button>
              <el-button size="small" link @click="openQuota(row)">配额</el-button>
              <el-button size="small" link @click="openUsers(row)">用户 / 重置密码</el-button>
              <el-button size="small" link @click="openProbe(row)">接口自检</el-button>
            </div>
          </template>
        </el-table-column>

        <template #empty>
          <EmptyState
            title="还没有租户"
            desc="先新建一个团队长租户，团队长即可登录子端配置自己的推广员与结算参数。"
          >
            <el-button type="primary" @click="openCreate">
              <AppIcon name="plus" :size="16" />
              <span class="btn-label">新建租户</span>
            </el-button>
          </EmptyState>
        </template>
      </el-table>
    </div>

    <el-dialog v-model="quotaDlg" title="计费套餐与配额" width="480px">
      <el-form :model="quotaForm" label-position="top">
        <el-form-item label="计费套餐">
          <el-select v-model="quotaForm.billing_plan" style="width: 100%">
            <el-option label="free（免费）" value="free" />
            <el-option label="pro（专业）" value="pro" />
            <el-option label="enterprise（企业）" value="enterprise" />
          </el-select>
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="推广员上限">
            <el-input-number v-model="quotaForm.max_members" :min="0" controls-position="right" />
          </el-form-item>
          <el-form-item label="节点上限">
            <el-input-number v-model="quotaForm.max_nodes" :min="0" controls-position="right" />
          </el-form-item>
        </div>
        <p class="muted">上限为 0 表示该维度不能再新增；保存后立即生效。</p>
      </el-form>
      <template #footer>
        <el-button @click="quotaDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveQuota">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="credDlg" title="API 凭证（明文只显示一次）" width="560px">
      <div class="cred-block">
        <p class="muted">
          给 MT5 connector 用：放到 Windows VPS 的环境变量 FOREX_CONNECTOR_API_KEY，不要写进配置文件或仓库。
          同一个凭证也用于 PAMM API 推送（POST /api/v1/pamm/settlements，X-API-Key 头）。
        </p>
        <div>
          <div class="field-label">凭证明文</div>
          <el-input :model-value="credKey" readonly class="mono-input" />
        </div>
      </div>
      <template #footer>
        <el-button @click="probeFromCred">接口自检</el-button>
        <el-button type="primary" @click="credDlg = false">我已保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="probeDlg" :title="`接口自检：${probeTenant.name || ''}`" width="540px">
      <el-form :model="probeForm" label-position="top">
        <el-form-item label="接口">
          <el-select v-model="probeForm.kind" style="width: 100%">
            <el-option label="MT5 connector（/connector/whoami）" value="connector" />
            <el-option label="PAMM API（/pamm/whoami）" value="pamm" />
          </el-select>
        </el-form-item>
        <el-form-item label="API 凭证">
          <el-input
            v-model="probeForm.key"
            show-password
            placeholder="fx_ 开头的凭证（X-API-Key）"
            class="mono-input"
          />
        </el-form-item>
      </el-form>
      <pre v-if="probeResult" class="probe-result">{{ probeResult }}</pre>
      <template #footer>
        <el-button @click="probeDlg = false">关闭</el-button>
        <el-button type="primary" :loading="probeLoading" @click="runProbe">自检</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="usersDlg" :title="`租户用户：${usersTenant.name || ''}`" width="620px">
      <div class="table-wrap">
        <el-table :data="users" v-loading="usersLoading" stripe size="small">
          <el-table-column prop="id" label="用户ID" width="80" />
          <el-table-column prop="username" label="账号" />
          <el-table-column prop="display_name" label="显示名称" />
          <el-table-column label="角色" width="110">
            <template #default="{ row }">
              {{ row.role === 'tenant_leader' ? '团队长' : row.role === 'promoter' ? '推广员' : row.role }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="110">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openReset(row)">重置密码</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState title="该租户下还没有用户" desc="团队长创建租户时自动生成账号，若为空请检查租户创建结果。" />
          </template>
        </el-table>
      </div>
    </el-dialog>

    <el-dialog v-model="resetDlg" :title="`重置密码：${resetTarget.username || ''}`" width="440px">
      <el-form :model="resetForm" label-position="top">
        <el-form-item label="新密码">
          <el-input v-model="resetForm.new_password" show-password placeholder="至少 8 位，含字母与数字" />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input v-model="resetForm.confirm" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitReset">重置</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="dlg" title="新建团队长租户" width="560px">
      <el-form :model="form" label-position="top">
        <div class="group-title">基础信息</div>
        <div class="form-grid">
          <el-form-item label="团队名称">
            <el-input v-model="form.name" />
          </el-form-item>
          <el-form-item label="租户编码">
            <el-input v-model="form.code" placeholder="小写字母/数字，如 team-a" />
          </el-form-item>
        </div>

        <div class="group-title">团队长登录</div>
        <div class="form-grid">
          <el-form-item label="团队长账号">
            <el-input v-model="form.leader_username" />
          </el-form-item>
          <el-form-item label="团队长密码">
            <el-input v-model="form.leader_password" show-password placeholder="至少 8 位，含字母与数字" />
          </el-form-item>
        </div>

        <div class="group-title">结算路线</div>
        <el-form-item label="结算路线">
          <el-select v-model="form.platform_route" style="width: 100%">
            <el-option label="平台代收代付（escrow）" value="escrow" />
            <el-option label="券商 cascade" value="cascade" />
          </el-select>
        </el-form-item>
        <p class="muted">escrow = 平台代收代付，cascade = 券商侧逐层分账；创建后在上表「结算路线」列只读展示。</p>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime, planLabel } from '../../store'
import { passwordError } from '../../password'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import EmptyState from '../../components/EmptyState.vue'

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

// —— 以下仅展示层派生数据（全部来自接口返回的 rows，不新增请求）——
const activeCount = computed(() => rows.value.filter((r) => r.status === 'active').length)
const disabledCount = computed(() => rows.value.filter((r) => r.status !== 'active').length)
const cascadeCount = computed(() => rows.value.filter((r) => r.platform_route === 'cascade').length)
const escrowCount = computed(() => rows.value.length - cascadeCount.value)
const sumMembers = computed(() => rows.value.reduce((s, r) => s + Number(r.max_members || 0), 0))
const sumNodes = computed(() => rows.value.reduce((s, r) => s + Number(r.max_nodes || 0), 0))
const activePct = computed(() =>
  rows.value.length ? `占全部租户 ${Math.round((activeCount.value / rows.value.length) * 100)}%` : '暂无租户',
)
function fmtInt(n) {
  return Number(n || 0).toLocaleString('en-US')
}
function isZero(v) {
  return v !== null && v !== undefined && v !== '' && Number(v) === 0
}
function fmtQuota(v) {
  return v === null || v === undefined || v === '' ? '—' : String(v)
}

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
.page-heading {
  min-width: 0;
}

.btn-label {
  margin-left: 6px;
}

.cell-name {
  font-weight: 600;
  color: var(--text-1);
}

.name-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.name-cell .cell-time {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.cell-code {
  color: var(--text-2);
}

.cell-time {
  color: var(--text-2);
  font-size: var(--fs-xs);
}

.quota {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.quota-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-2);
  font-size: var(--fs-xs);
  line-height: 1.4;
}

.quota-k {
  color: var(--text-3);
}

.quota-v {
  color: var(--text-1);
}

.quota-v.is-warn {
  color: var(--warn);
}

.ops {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--sp-1);
}

.ops :deep(.el-button) {
  height: 22px;
  padding: 0 var(--sp-1);
}

.ops :deep(.el-button + .el-button) {
  margin-left: 0;
}

.group-title {
  margin: var(--sp-4) 0 var(--sp-3);
  padding-bottom: var(--sp-1);
  border-bottom: 1px solid var(--line);
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--text-1);
}

.group-title:first-child {
  margin-top: 0;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 var(--sp-3);
}

.form-grid :deep(.el-input-number) {
  width: 100%;
}

.field-label {
  margin-bottom: var(--sp-1);
  font-size: var(--fs-xs);
  font-weight: 600;
  color: var(--text-2);
}

.mono-input :deep(.el-input__inner) {
  font-family: var(--font-mono);
  font-size: var(--fs-sm);
}

.cred-block {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.probe-result {
  margin: 0;
  max-height: 280px;
  overflow: auto;
  padding: var(--sp-3);
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  font-family: var(--font-mono);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-1);
  white-space: pre-wrap;
  word-break: break-all;
}

@media (max-width: 560px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
