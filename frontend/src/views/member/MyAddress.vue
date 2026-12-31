<template>
  <el-card>
    <h3>我的 USDT 收款地址</h3>
    <p class="muted">首次绑定即生效并锁定；修改地址需要 48 小时冷静期。请只填写你自己的地址。</p>
    <el-descriptions v-if="addr" :column="2" border size="small" style="margin-bottom: 12px">
      <el-descriptions-item label="当前生效地址">{{ addr.active_address || '未绑定' }}</el-descriptions-item>
      <el-descriptions-item label="链">{{ addr.chain }}</el-descriptions-item>
      <el-descriptions-item label="待生效地址">{{ addr.pending_address || '—' }}</el-descriptions-item>
      <el-descriptions-item label="生效时间">{{ fmtTime(addr.pending_effective_at) }}</el-descriptions-item>
    </el-descriptions>
    <div class="period-bar" v-if="nodeId">
      <el-input v-model="address" placeholder="USDT 收款地址" style="width: 380px" />
      <el-select v-model="chain" style="width: 120px">
        <el-option label="TRC20" value="TRC20" />
        <el-option label="ERC20" value="ERC20" />
        <el-option label="BEP20" value="BEP20" />
      </el-select>
      <el-button type="primary" :loading="saving" @click="save">保存地址</el-button>
    </div>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'

const nodeId = ref(null)
const addr = ref(null)
const address = ref('')
const chain = ref('TRC20')
const saving = ref(false)

async function load() {
  try {
    const members = (await api.get('/members')).data
    if (!members.length) return
    nodeId.value = members[0].node_id
    addr.value = (await api.get(`/payouts/address/${nodeId.value}`)).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function save() {
  if (!address.value.trim()) {
    ElMessage.warning('请填写地址')
    return
  }
  saving.value = true
  try {
    addr.value = (await api.put(`/payouts/address/${nodeId.value}`, { address: address.value.trim(), chain: chain.value })).data
    address.value = ''
    ElMessage.success('已保存')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
