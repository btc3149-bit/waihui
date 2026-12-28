<template>
  <el-card>
    <div class="bar">
      <h3>平台默认参数模板（封版）</h3>
      <div>
        <el-button @click="load">重置</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存模板</el-button>
      </div>
    </div>
    <p class="muted">租户覆盖受平台下限约束（如 L1 ≥ 15%、门控不得降低、payout_cap 不得提高）。</p>
    <el-input v-model="text" type="textarea" :rows="22" style="font-family: monospace" />
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'

const text = ref('')
const saving = ref(false)

async function load() {
  try {
    const cfg = (await api.get('/platform/rules')).data.config
    text.value = JSON.stringify(cfg, null, 2)
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

async function save() {
  let cfg
  try {
    cfg = JSON.parse(text.value)
  } catch (e) {
    ElMessage.error('JSON 格式错误：' + e.message)
    return
  }
  saving.value = true
  try {
    await api.put('/platform/rules', { config: cfg })
    ElMessage.success('平台模板已保存')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
