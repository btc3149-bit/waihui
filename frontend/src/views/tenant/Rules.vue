<template>
  <el-card>
    <div class="bar">
      <h3>计酬参数（默认继承平台模板，范围内可覆盖）</h3>
      <div>
        <el-button @click="load">重置</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存覆盖</el-button>
      </div>
    </div>
    <p class="muted">覆盖受平台约束：L1 不得低于 15%，门控不得降低，payout_cap 不得提高。留空保存即清除覆盖。</p>
    <h4>当前覆盖配置（JSON）</h4>
    <el-input v-model="text" type="textarea" :rows="8" style="font-family: monospace" placeholder='{"grade_rates": {"1": "0.16"}}' />
    <h4 style="margin-top: 16px">合并后的生效参数</h4>
    <el-input :model-value="JSON.stringify(effective, null, 2)" type="textarea" :rows="18" readonly style="font-family: monospace" />
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { auth } from '../../store'

const text = ref('')
const effective = ref({})
const saving = ref(false)

async function load() {
  try {
    const r = (await api.get(`/tenants/${auth.tenantId}/rules`)).data
    text.value = r.override ? JSON.stringify(r.override, null, 2) : ''
    effective.value = r.effective
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function save() {
  let cfg = {}
  if (text.value.trim()) {
    try {
      cfg = JSON.parse(text.value)
    } catch (e) {
      ElMessage.error('JSON 格式错误：' + e.message)
      return
    }
  }
  saving.value = true
  try {
    await api.put(`/tenants/${auth.tenantId}/rules`, { config: cfg })
    ElMessage.success('已保存')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
