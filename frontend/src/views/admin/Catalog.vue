<template>
  <el-card>
    <div class="bar">
      <h3>接入管理（券商 / 交易所）</h3>
      <span class="muted">全平台所有成员可见；停用后对三端隐藏</span>
    </div>

    <el-tabs v-model="tab">
      <!-- ============ 券商 ============ -->
      <el-tab-pane label="券商" name="brokers">
        <div class="bar">
          <span class="muted">已接入 {{ brokers.length }} 家券商</span>
          <el-button type="primary" @click="openBroker()">新增券商</el-button>
        </div>
        <el-table :data="brokers" v-loading="loading" stripe size="small">
          <el-table-column label="Logo" width="72">
            <template #default="{ row }">
              <img v-if="row.logo_url" :src="row.logo_url" alt="" class="cat-logo" />
              <span v-else class="cat-logo cat-logo-fallback">{{ row.name.slice(0, 1) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="名称" min-width="140" />
          <el-table-column prop="code" label="编码" width="120" />
          <el-table-column label="对接方式" min-width="220">
            <template #default="{ row }">
              <el-tag v-for="m in row.access_modes" :key="m" size="small" style="margin-right: 4px">{{ modeLabel(m) }}</el-tag>
              <span v-if="!row.access_modes.length" class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column label="官网" min-width="180">
            <template #default="{ row }">
              <a v-if="row.website" :href="row.website" target="_blank" rel="noopener noreferrer">{{ row.website }}</a>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="sort_order" label="排序" width="70" />
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" size="small">{{ row.status === 'enabled' ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openBroker(row)">编辑</el-button>
              <el-button size="small" link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggleBroker(row)">
                {{ row.status === 'enabled' ? '停用' : '启用' }}
              </el-button>
              <el-button size="small" link type="danger" @click="removeBroker(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============ 交易所 ============ -->
      <el-tab-pane label="交易所" name="exchanges">
        <div class="bar">
          <span class="muted">已接入 {{ exchanges.length }} 家交易所</span>
          <el-button type="primary" @click="openExchange()">新增交易所</el-button>
        </div>
        <el-table :data="exchanges" v-loading="loading" stripe size="small">
          <el-table-column label="Logo" width="72">
            <template #default="{ row }">
              <img v-if="row.logo_url" :src="row.logo_url" alt="" class="cat-logo" />
              <span v-else class="cat-logo cat-logo-fallback">{{ row.name.slice(0, 1) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="name" label="名称" min-width="140" />
          <el-table-column prop="code" label="编码" width="120" />
          <el-table-column label="支持打款链" min-width="220">
            <template #default="{ row }">
              <el-tag v-for="c in row.payout_chains" :key="c" size="small" type="warning" style="margin-right: 4px">{{ c }}</el-tag>
              <span v-if="!row.payout_chains.length" class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column label="官网" min-width="180">
            <template #default="{ row }">
              <a v-if="row.website" :href="row.website" target="_blank" rel="noopener noreferrer">{{ row.website }}</a>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="sort_order" label="排序" width="70" />
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" size="small">{{ row.status === 'enabled' ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="openExchange(row)">编辑</el-button>
              <el-button size="small" link :type="row.status === 'enabled' ? 'warning' : 'success'" @click="toggleExchange(row)">
                {{ row.status === 'enabled' ? '停用' : '启用' }}
              </el-button>
              <el-button size="small" link type="danger" @click="removeExchange(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- ============ 券商编辑弹窗 ============ -->
    <el-dialog v-model="bDlg" :title="bForm.id ? '编辑券商' : '新增券商'" width="540px">
      <el-form :model="bForm" label-width="90px">
        <el-form-item label="名称" required><el-input v-model="bForm.name" maxlength="80" placeholder="如 EC Markets" /></el-form-item>
        <el-form-item label="编码" required><el-input v-model="bForm.code" maxlength="40" placeholder="小写字母/数字/_/-，如 ecmarkets" /></el-form-item>
        <el-form-item label="Logo 地址"><el-input v-model="bForm.logo_url" maxlength="500" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="官网"><el-input v-model="bForm.website" maxlength="300" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="对接方式">
          <el-checkbox-group v-model="bForm.access_modes">
            <el-checkbox v-for="(label, key) in MODE_LABEL" :key="key" :value="key">{{ label }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="排序"><el-input-number v-model="bForm.sort_order" :min="-9999" :max="9999" /></el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="bForm.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="简介"><el-input v-model="bForm.description" type="textarea" :rows="3" maxlength="2000" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveBroker">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 交易所编辑弹窗 ============ -->
    <el-dialog v-model="eDlg" :title="eForm.id ? '编辑交易所' : '新增交易所'" width="540px">
      <el-form :model="eForm" label-width="100px">
        <el-form-item label="名称" required><el-input v-model="eForm.name" maxlength="80" placeholder="如 Binance 币安" /></el-form-item>
        <el-form-item label="编码" required><el-input v-model="eForm.code" maxlength="40" placeholder="小写字母/数字/_/-，如 binance" /></el-form-item>
        <el-form-item label="Logo 地址"><el-input v-model="eForm.logo_url" maxlength="500" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="官网"><el-input v-model="eForm.website" maxlength="300" placeholder="https://…（可留空）" /></el-form-item>
        <el-form-item label="支持打款链">
          <el-checkbox-group v-model="eForm.payout_chains">
            <el-checkbox v-for="c in CHAINS" :key="c" :value="c">{{ c }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="排序"><el-input-number v-model="eForm.sort_order" :min="-9999" :max="9999" /></el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="eForm.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="简介"><el-input v-model="eForm.description" type="textarea" :rows="3" maxlength="2000" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="eDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveExchange">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { errMsg } from '../../api'

const MODE_LABEL = { mt5: 'MT5 只读', pamm_api: 'PAMM API', csv: 'CSV 导入', manual: '手动录入' }
const CHAINS = ['TRC20', 'ERC20', 'BEP20']

const tab = ref('brokers')
const loading = ref(false)
const saving = ref(false)
const brokers = ref([])
const exchanges = ref([])
const bDlg = ref(false)
const eDlg = ref(false)

const bForm = reactive({
  id: null, name: '', code: '', logo_url: '', website: '', access_modes: [], status: 'enabled', description: '', sort_order: 0,
})
const eForm = reactive({
  id: null, name: '', code: '', logo_url: '', website: '', payout_chains: [], status: 'enabled', description: '', sort_order: 0,
})

function modeLabel(m) {
  return MODE_LABEL[m] || m
}

async function load() {
  loading.value = true
  try {
    const [b, e] = await Promise.all([api.get('/platform/brokers'), api.get('/platform/exchanges')])
    brokers.value = b.data
    exchanges.value = e.data
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

function openBroker(row) {
  Object.assign(bForm, row
    ? { id: row.id, name: row.name, code: row.code, logo_url: row.logo_url, website: row.website, access_modes: [...row.access_modes], status: row.status, description: row.description, sort_order: row.sort_order }
    : { id: null, name: '', code: '', logo_url: '', website: '', access_modes: ['mt5'], status: 'enabled', description: '', sort_order: 0 })
  bDlg.value = true
}

async function saveBroker() {
  if (!bForm.name.trim() || !bForm.code.trim()) {
    ElMessage.warning('请填写名称和编码')
    return
  }
  const payload = {
    name: bForm.name.trim(), code: bForm.code.trim(), logo_url: bForm.logo_url.trim(), website: bForm.website.trim(),
    access_modes: bForm.access_modes, status: bForm.status, description: bForm.description, sort_order: bForm.sort_order || 0,
  }
  saving.value = true
  try {
    if (bForm.id) await api.patch(`/platform/brokers/${bForm.id}`, payload)
    else await api.post('/platform/brokers', payload)
    ElMessage.success('券商已保存')
    bDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function toggleBroker(row) {
  try {
    await api.patch(`/platform/brokers/${row.id}`, { status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    ElMessage.success(row.status === 'enabled' ? '已停用（三端隐藏）' : '已启用（三端可见）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeBroker(row) {
  try {
    await ElMessageBox.confirm(`删除券商「${row.name}」？删除后不可恢复（历史结算单里的券商文本不受影响）。`, '确认删除', { type: 'warning' })
  } catch (e) {
    return
  }
  try {
    await api.delete(`/platform/brokers/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

function openExchange(row) {
  Object.assign(eForm, row
    ? { id: row.id, name: row.name, code: row.code, logo_url: row.logo_url, website: row.website, payout_chains: [...row.payout_chains], status: row.status, description: row.description, sort_order: row.sort_order }
    : { id: null, name: '', code: '', logo_url: '', website: '', payout_chains: ['TRC20', 'ERC20', 'BEP20'], status: 'enabled', description: '', sort_order: 0 })
  eDlg.value = true
}

async function saveExchange() {
  if (!eForm.name.trim() || !eForm.code.trim()) {
    ElMessage.warning('请填写名称和编码')
    return
  }
  const payload = {
    name: eForm.name.trim(), code: eForm.code.trim(), logo_url: eForm.logo_url.trim(), website: eForm.website.trim(),
    payout_chains: eForm.payout_chains, status: eForm.status, description: eForm.description, sort_order: eForm.sort_order || 0,
  }
  saving.value = true
  try {
    if (eForm.id) await api.patch(`/platform/exchanges/${eForm.id}`, payload)
    else await api.post('/platform/exchanges', payload)
    ElMessage.success('交易所已保存')
    eDlg.value = false
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function toggleExchange(row) {
  try {
    await api.patch(`/platform/exchanges/${row.id}`, { status: row.status === 'enabled' ? 'disabled' : 'enabled' })
    ElMessage.success(row.status === 'enabled' ? '已停用（三端隐藏）' : '已启用（三端可见）')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

async function removeExchange(row) {
  try {
    await ElMessageBox.confirm(`删除交易所「${row.name}」？删除后不可恢复。`, '确认删除', { type: 'warning' })
  } catch (e) {
    return
  }
  try {
    await api.delete(`/platform/exchanges/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    ElMessage.error(errMsg(err))
  }
}

onMounted(load)
</script>

<style scoped>
.cat-logo {
  width: 32px;
  height: 32px;
  border-radius: 6px;
  object-fit: contain;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  vertical-align: middle;
}
.cat-logo-fallback {
  background: #eef2f7;
  color: #4a5a6a;
  font-weight: 600;
}
</style>
