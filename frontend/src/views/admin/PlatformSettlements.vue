<template>
  <el-card>
    <div class="period-bar">
      <el-input v-model="period" placeholder="周期 YYYY-MM" style="width: 160px" />
      <el-button type="success" @click="closePeriod" :loading="closing">月结（计算全部租户 + 生成平台结算）</el-button>
      <el-button type="primary" @click="generate" :loading="saving">生成平台结算</el-button>
      <el-button @click="load">刷新</el-button>
    </div>
    <p class="muted">
      平台收入 = 客户利润 20%；团队计酬池 = 结算单业绩费合计。cascade = 券商自动拆分，平台只对账（登记券商上报数，差额为 0 自动置「已对账」）；
      escrow = 平台代收后月结打给团队长。月结会跳过无数据 / 已打款 / 已没收的租户，可重复执行。
    </p>
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="tenant_code" label="租户" width="120" />
      <el-table-column prop="period" label="周期" width="100" />
      <el-table-column label="路线" width="140">
        <template #default="{ row }">
          <el-tag :type="row.route === 'cascade' ? 'success' : 'warning'">
            {{ row.route === 'cascade' ? '券商 cascade' : '平台代收代付' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="客户利润"><template #default="{ row }">{{ fmt(row.customer_profit) }}</template></el-table-column>
      <el-table-column label="平台收入(20%)"><template #default="{ row }">{{ fmt(row.platform_share) }}</template></el-table-column>
      <el-table-column label="团队计酬池"><template #default="{ row }">{{ fmt(row.tenant_pool) }}</template></el-table-column>
      <el-table-column label="券商上报" width="120">
        <template #default="{ row }">{{ row.reported_platform_share != null ? fmt(row.reported_platform_share) : '—' }}</template>
      </el-table-column>
      <el-table-column label="差额" width="110">
        <template #default="{ row }">
          <span v-if="row.reconcile_diff != null" :style="{ color: Number(row.reconcile_diff) === 0 ? '#67c23a' : '#f56c6c' }">
            {{ fmt(row.reconcile_diff) }}
          </span>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="160">
        <template #default="{ row }">
          <el-select :model-value="row.status" size="small" @change="(v) => setStatus(row, v)">
            <el-option label="待处理" value="pending" />
            <el-option label="已对账" value="reconciled" />
            <el-option label="已结算" value="paid" :disabled="row.route === 'cascade'" />
          </el-select>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="110">
        <template #default="{ row }">
          <el-button
            v-if="row.route === 'cascade' && row.status !== 'paid'"
            size="small"
            type="primary"
            link
            @click="openReconcile(row)"
          >
            对账
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="reconcileDlg" title="cascade 对账（登记券商上报数）" width="460px">
      <p class="muted">
        租户 {{ reconcileRow && reconcileRow.tenant_code }} · 周期 {{ reconcileRow && reconcileRow.period }}<br />
        本系统算出平台收入：{{ reconcileRow && fmt(reconcileRow.platform_share) }}
      </p>
      <el-form label-width="110px">
        <el-form-item label="券商上报收入">
          <el-input v-model="reconcileForm.reported_platform_share" placeholder="如 1000.00" />
        </el-form-item>
        <el-form-item label="券商上报池子">
          <el-input v-model="reconcileForm.reported_tenant_pool" placeholder="可留空" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="reconcileForm.note" placeholder="券商月报编号 / 差异说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reconcileDlg = false">取消</el-button>
        <el-button type="primary" :loading="reconciling" @click="doReconcile">提交对账</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { currentPeriod, fmt } from '../../store'

const period = ref(currentPeriod())
const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const closing = ref(false)
const reconcileDlg = ref(false)
const reconcileRow = ref(null)
const reconciling = ref(false)
const reconcileForm = reactive({ reported_platform_share: '', reported_tenant_pool: '', note: '' })

async function load() {
  loading.value = true
  try {
    const q = period.value ? `?period=${encodeURIComponent(period.value)}` : ''
    rows.value = (await api.get(`/platform/settlements${q}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function generate() {
  if (!period.value) {
    ElMessage.warning('请填写周期')
    return
  }
  saving.value = true
  try {
    const r = await api.post('/platform/settlements/generate', { period: period.value })
    ElMessage.success(`已生成 ${r.data.length} 条平台结算`)
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

async function closePeriod() {
  if (!period.value) {
    ElMessage.warning('请填写周期')
    return
  }
  closing.value = true
  try {
    const d = (await api.post(`/platform/periods/${encodeURIComponent(period.value)}/close`)).data
    const skipped = d.skipped.length ? `，跳过 ${d.skipped.length} 个（${d.skipped.map((s) => s.tenant_code).join('、')}）` : ''
    ElMessage.success(`月结完成：计算 ${d.computed.length} 个租户${skipped}，平台结算 ${d.platform_settlements.length} 条`)
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    closing.value = false
  }
}

async function setStatus(row, status) {
  try {
    await api.patch(`/platform/settlements/${row.id}`, { status })
    ElMessage.success('状态已更新')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

function openReconcile(row) {
  reconcileRow.value = row
  reconcileForm.reported_platform_share = row.reported_platform_share ?? row.platform_share ?? ''
  reconcileForm.reported_tenant_pool = row.reported_tenant_pool ?? ''
  reconcileForm.note = row.reconcile_note || ''
  reconcileDlg.value = true
}

async function doReconcile() {
  if (!reconcileForm.reported_platform_share) {
    ElMessage.warning('请填写券商上报收入')
    return
  }
  reconciling.value = true
  try {
    const body = {
      reported_platform_share: reconcileForm.reported_platform_share,
      note: reconcileForm.note || null,
    }
    if (reconcileForm.reported_tenant_pool) body.reported_tenant_pool = reconcileForm.reported_tenant_pool
    const r = (await api.post(`/platform/settlements/${reconcileRow.value.id}/reconcile`, body)).data
    if (r.matched) {
      ElMessage.success('对账一致，已置「已对账」')
    } else {
      ElMessage.warning(`存在差额 ${r.diff}，保持待处理待查`)
    }
    reconcileDlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    reconciling.value = false
  }
}

onMounted(load)
</script>
