<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">实名认证</h1>
        <p class="page-desc">
          提交信号审核前必须先完成实名认证（平台人工审核）。证件信息加密存储，页面只展示掩码，明文不落日志、不回接口。
        </p>
      </div>
    </div>

    <div v-if="loading" class="sk-block" style="height: 120px"></div>

    <template v-else>
      <SectionCard title="我的实名状态">
        <div class="ver-row">
          <span class="chip" :class="statusChip(v.status)">{{ STATUS_LABEL[v.status] || v.status }}</span>
          <span class="ver-meta muted">提交于 {{ fmtTime(v.submitted_at) }}</span>
          <span v-if="v.verified_at" class="ver-meta muted">审核于 {{ fmtTime(v.verified_at) }}</span>
        </div>

        <el-descriptions v-if="v.status !== 'none'" :column="1" border size="small" class="ver-desc">
          <el-descriptions-item label="姓名">{{ v.real_name_masked || '—' }}</el-descriptions-item>
          <el-descriptions-item label="证件号">
            <span class="num">{{ v.id_no_masked || '—' }}</span>
          </el-descriptions-item>
        </el-descriptions>

        <el-alert
          v-if="v.status === 'rejected' && v.reject_reason"
          type="error"
          :closable="false"
          show-icon
          class="ver-alert"
          :title="`审核未通过：${v.reject_reason}`"
        />
        <p v-if="v.status === 'pending'" class="note">
          资料已提交，平台审核中。审核通过后即可提交信号审核。
        </p>
        <p v-else-if="v.status === 'verified'" class="note">
          已完成实名认证，可直接在「我的信号」提交上架审核。
        </p>
        <p v-else-if="v.status === 'none'" class="note">
          还没有提交过实名认证。请填写与证件一致的真实姓名与 18 位身份证号。
        </p>
      </SectionCard>

      <SectionCard
        v-if="v.status === 'none' || v.status === 'rejected'"
        :title="v.status === 'rejected' ? '修改并重新提交' : '提交实名认证'"
        desc="平台仅用于信号作者身份核验；证件号 18 位，姓名 2~30 字"
      >
        <el-form :model="form" label-position="top" class="ver-form" @submit.prevent>
          <el-form-item label="真实姓名">
            <el-input v-model="form.real_name" maxlength="30" placeholder="与证件一致的姓名" />
          </el-form-item>
          <el-form-item label="身份证号">
            <el-input v-model="form.id_no" maxlength="18" placeholder="18 位居民身份证号" />
          </el-form-item>
          <div class="ver-actions">
            <el-button type="primary" :loading="saving" @click="submit">提交认证</el-button>
            <el-button @click="load">刷新状态</el-button>
          </div>
        </el-form>
      </SectionCard>
    </template>

    <div class="back-row">
      <el-button @click="$router.push('/member/my-signals')">返回我的信号</el-button>
      <el-button @click="$router.push('/member/signals')">去信号源广场</el-button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'
import SectionCard from '../../components/SectionCard.vue'

const STATUS_LABEL = { none: '未提交', pending: '审核中', verified: '已认证', rejected: '已驳回' }

const loading = ref(true)
const saving = ref(false)
const v = ref({ status: 'none' })
const form = reactive({ real_name: '', id_no: '' })

function statusChip(st) {
  return { none: 'is-info', pending: 'is-warn', verified: 'is-ok', rejected: 'is-danger' }[st] || ''
}

async function load() {
  loading.value = true
  try {
    v.value = (await api.get('/my/verification')).data
    if (v.value.status === 'rejected') {
      form.real_name = ''
      form.id_no = ''
    }
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function submit() {
  const name = form.real_name.trim()
  const idNo = form.id_no.trim()
  if (name.length < 2) {
    ElMessage.warning('请填写真实姓名（至少 2 个字）')
    return
  }
  if (!/^[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]$/.test(idNo)) {
    ElMessage.warning('身份证号格式不正确（应为 18 位）')
    return
  }
  saving.value = true
  try {
    await api.post('/my/verification', { real_name: name, id_no: idNo })
    ElMessage.success('已提交，等待平台审核')
    form.real_name = ''
    form.id_no = ''
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.ver-row {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.ver-meta {
  font-size: var(--fs-xs);
}

.ver-desc {
  margin-top: var(--sp-3);
}

.ver-alert {
  margin-top: var(--sp-3);
}

.ver-form {
  max-width: 420px;
}

.ver-actions {
  display: flex;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.note {
  margin-top: var(--sp-3);
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}

.back-row {
  display: flex;
  gap: var(--sp-2);
  flex-wrap: wrap;
}
</style>
