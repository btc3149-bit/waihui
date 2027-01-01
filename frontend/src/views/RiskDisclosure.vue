<template>
  <div class="rd-wrap">
    <div class="rd-card">
      <header class="rd-head">
        <div class="rd-brand">外汇会员系统</div>
        <h1 class="rd-title">{{ d.title || '信号广场风险揭示书' }}</h1>
        <p class="rd-sub">
          版本 <span class="num">{{ d.version || '—' }}</span>
          <template v-if="d.acked"> · 已确认于 {{ fmtTime(d.acked_at) }}</template>
        </p>
      </header>

      <div v-if="loading" class="rd-body">
        <div class="sk sk-line" style="width: 88%"></div>
        <div class="sk sk-line" style="width: 96%"></div>
        <div class="sk sk-line" style="width: 72%"></div>
      </div>

      <template v-else>
        <ol class="rd-sections">
          <li v-for="(sec, i) in d.sections || []" :key="i">{{ sec }}</li>
        </ol>

        <p v-if="!d.required" class="rd-hint">
          平台当前未强制要求勾选本揭示书，你仍可阅读后确认留痕。
        </p>

        <label v-if="!d.acked" class="rd-ack">
          <el-checkbox v-model="agree" />
          <span>我已完整阅读并理解以上全部内容，自愿承担跟单交易的全部风险与结果</span>
        </label>

        <div class="rd-actions">
          <template v-if="!d.acked">
            <el-button @click="goBack">返回</el-button>
            <el-button type="primary" :disabled="!agree" :loading="saving" @click="ack">
              确认并继续
            </el-button>
          </template>
          <template v-else>
            <el-button type="primary" @click="goBack">进入信号源广场</el-button>
          </template>
        </div>

        <p class="rd-foot">
          本平台不代客理财、不代客下单、不接触任何资金；历史业绩不代表未来表现，跟单可能亏损全部本金。
        </p>
      </template>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../api'
import { auth, fmtTime } from '../store'

const FALLBACK = auth.role === 'tenant_leader' ? '/tenant/signals' : '/member/signals'
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const saving = ref(false)
const agree = ref(false)
const d = ref({ version: '', title: '', sections: [], required: true, acked: false, acked_at: null })

function nextPath() {
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  return redirect.startsWith('/') ? redirect : FALLBACK
}

function goBack() {
  router.replace(nextPath())
}

async function ack() {
  if (!agree.value) return
  saving.value = true
  try {
    await api.post('/my/risk-disclosure/ack', { version: d.value.version })
    ElMessage.success('已确认，业绩数据已解锁')
    router.replace(nextPath())
  } catch (e) {
    ElMessage.error(errMsg(e))
    await load()
  } finally {
    saving.value = false
  }
}

async function load() {
  loading.value = true
  try {
    d.value = (await api.get('/my/risk-disclosure')).data
    agree.value = false
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.rd-wrap {
  min-height: 100vh;
  min-height: 100dvh;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 32px 16px;
  background: var(--paper);
  overflow-y: auto;
}

.rd-card {
  width: 100%;
  max-width: 760px;
  padding: 28px 28px 22px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--sh-2, 0 12px 32px rgba(16, 24, 40, 0.08));
}

.rd-head {
  padding-bottom: var(--sp-3);
  border-bottom: 1px solid var(--line);
}

.rd-brand {
  font-size: var(--fs-xs);
  letter-spacing: 0.12em;
  color: var(--text-3);
}

.rd-title {
  margin: var(--sp-2) 0 var(--sp-1);
  font-size: var(--fs-xl);
  font-weight: 600;
  color: var(--text-1);
  line-height: 1.35;
}

.rd-sub {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.rd-body {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-3) 0;
}

.rd-sections {
  margin: var(--sp-3) 0 0;
  padding-left: 22px;
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  font-size: var(--fs-md);
  line-height: 1.75;
  color: var(--text-2);
}

.rd-sections li {
  overflow-wrap: anywhere;
}

.rd-hint {
  margin-top: var(--sp-3);
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.rd-ack {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
  margin-top: var(--sp-4, 20px);
  padding: 12px 14px;
  border: 1px solid var(--line-strong, var(--line));
  border-radius: var(--r-sm);
  background: var(--surface-2);
  font-size: var(--fs-sm);
  line-height: 1.6;
  color: var(--text-1);
  cursor: pointer;
}

.rd-ack :deep(.el-checkbox) {
  height: auto;
  margin-top: 2px;
}

.rd-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--sp-2);
  margin-top: var(--sp-4, 20px);
  flex-wrap: wrap;
}

.rd-foot {
  margin-top: var(--sp-3);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}

@media (max-width: 640px) {
  .rd-wrap {
    padding: 12px;
  }

  .rd-card {
    padding: 20px 16px 16px;
  }

  .rd-title {
    font-size: var(--fs-lg);
  }
}
</style>
