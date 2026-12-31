<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">我的团队</h1>
        <p class="page-desc">展示挂在我节点下的归属树，逐级展开可查看每一层的下级成员。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">发展直推</el-button>
      </div>
    </div>

    <div class="stat-grid">
      <StatTile
        v-for="t in tiles"
        :key="t.label"
        :label="t.label"
        :value="t.value"
        :hint="t.hint"
        :tone="t.tone"
        :loading="loading"
      />
    </div>

    <SectionCard title="归属树" desc="节点 ID 与下级人数由系统按父子关系实时统计">
      <div class="table-wrap">
        <el-table
          :data="tree"
          v-loading="loading"
          row-key="node_id"
          :tree-props="{ children: 'children' }"
          default-expand-all
          stripe
        >
          <el-table-column label="成员" min-width="240">
            <template #default="{ row }">
              <div class="member">
                <span class="member-name">{{ row.display_name }}</span>
                <span class="member-user num">{{ row.username }}</span>
                <span v-if="row.role === 'tenant_leader'" class="chip is-brand">团队长</span>
                <span v-if="row.suspect" class="chip is-danger">同源嫌疑</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="会员等级" width="110">
            <template #default="{ row }">
              <span class="chip" :class="tierChip(row.tier)">{{ row.tier || 'Regular' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="node_id" label="节点ID" width="100" align="right">
            <template #default="{ row }"><span class="num">{{ row.node_id }}</span></template>
          </el-table-column>
          <el-table-column label="直推人数" width="110" align="right">
            <template #default="{ row }">
              <span class="num">{{ (row.children || []).length }}</span>
            </template>
          </el-table-column>
          <el-table-column label="下级总人数" width="120" align="right">
            <template #default="{ row }"><span class="num">{{ countAll(row) }}</span></template>
          </el-table-column>
          <template #empty>
            <EmptyState
              v-if="!loading"
              title="还没有归属数据"
              desc="点击右上角『发展直推』，填写登录账号、登录密码（至少 8 位，含字母与数字）与显示名称，即可在我名下创建直推成员。"
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <el-dialog v-model="dlg" title="发展直推（注册在我的节点下）" width="460px">
      <el-form :model="form" label-position="top">
        <el-form-item label="登录账号"><el-input v-model="form.username" /></el-form-item>
        <el-form-item label="登录密码">
          <el-input v-model="form.password" show-password placeholder="至少 8 位，含字母与数字" />
        </el-form-item>
        <el-form-item label="显示名称"><el-input v-model="form.display_name" /></el-form-item>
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
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { passwordError } from '../../password'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const tree = ref([])
const loading = ref(true)
const dlg = ref(false)
const saving = ref(false)
const form = reactive({ username: '', password: '', display_name: '' })

// 纯展示统计：按 children 递归计数（不改接口与字段）
function countAll(node) {
  let n = 0
  for (const c of node.children || []) n += 1 + countAll(c)
  return n
}
function countSuspect(node) {
  let n = node.suspect ? 1 : 0
  for (const c of node.children || []) n += countSuspect(c)
  return n
}
function tierChip(tier) {
  if (tier === 'Gold') return 'is-gold'
  if (tier === 'Silver') return 'is-brand'
  return ''
}

const tiles = computed(() => {
  const roots = tree.value
  const direct = roots.reduce((a, r) => a + (r.children || []).length, 0)
  const sub = roots.reduce((a, r) => a + countAll(r), 0)
  const suspect = roots.reduce((a, r) => a + countSuspect(r), 0)
  return [
    { label: '直推人数', value: String(direct), hint: '直接挂在我节点下的成员', tone: 'brand' },
    { label: '下级总人数', value: String(sub), hint: '含各级下级的全部成员', tone: '' },
    { label: '同源嫌疑', value: String(suspect), hint: '命中同源规则的节点数', tone: suspect ? 'danger' : '' },
  ]
})

async function load() {
  loading.value = true
  try {
    tree.value = (await api.get('/members/tree')).data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { username: '', password: '', display_name: '' })
  dlg.value = true
}

async function submit() {
  if (!form.username || !form.password) {
    ElMessage.warning('请填写账号和密码')
    return
  }
  const pwErr = passwordError(form.password)
  if (pwErr) {
    ElMessage.warning(pwErr)
    return
  }
  saving.value = true
  try {
    await api.post('/members', { ...form })
    ElMessage.success('已发展直推')
    dlg.value = false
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
.member {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  min-width: 0;
}

.member-name {
  font-weight: 500;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.member-user {
  font-size: var(--fs-xs);
  color: var(--text-3);
}
</style>
