<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">归属树</h1>
        <p class="page-desc">一人一节点，父节点在注册时锁定，之后不可修改。层级缩进即上下级关系。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">
          <span class="btn-icon"><AppIcon name="plus" :size="15" /><span>发展成员</span></span>
        </el-button>
      </div>
    </header>

    <SectionCard title="成员层级" :desc="`共 ${totalNodes} 个节点 · 顶级节点 ${tree.length} 个`">
      <div v-if="tree.length || loading" class="table-wrap">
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
              <div class="tree-cell" :class="{ 'is-nested': depthOf(row) > 0 }">
                <span class="tree-name">{{ row.display_name }}</span>
                <span class="tree-user num">{{ row.username }}</span>
              </div>
              <div class="tree-tags">
                <span v-if="row.role === 'tenant_leader'" class="chip is-gold">团队长</span>
                <span v-if="row.suspect" class="chip is-danger">
                  <AppIcon name="alert" :size="12" />同源嫌疑
                </span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="node_id" label="节点ID" width="90" class-name="num" />
          <el-table-column prop="parent_node_id" label="上级节点" width="90" class-name="num" />
          <el-table-column label="等级" width="96">
            <template #default="{ row }">
              <span class="chip" :class="tierClass(row.tier)">{{ row.tier || 'Regular' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="直推人数" width="96" class-name="num">
            <template #default="{ row }">{{ (row.children || []).length }}</template>
          </el-table-column>
          <el-table-column label="状态" width="96">
            <template #default="{ row }">
              <span class="chip" :class="row.status === 'active' ? 'is-ok' : 'is-warn'">
                {{ row.status === 'active' ? '正常' : '停用' }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="110">
            <template #default="{ row }">
              <el-button v-if="row.role === 'promoter'" size="small" @click="openReset(row)">重置密码</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <EmptyState
        v-else
        title="归属树还是空的"
        desc="点击右上角「发展成员」，先建立第一个下级节点；节点创建后即可登录成员端。"
      >
        <el-button type="primary" @click="openCreate">发展成员</el-button>
      </EmptyState>
    </SectionCard>

    <SectionCard title="晋级历史" desc="按团队累计业绩触发的等级变化记录">
      <div v-if="tierHistory.length || loading" class="table-wrap">
        <el-table :data="tierHistory" v-loading="loading" stripe size="small">
          <el-table-column label="时间" width="170">
            <template #default="{ row }"><span class="num">{{ fmtTime(row.created_at) }}</span></template>
          </el-table-column>
          <el-table-column prop="username" label="成员" width="160" />
          <el-table-column label="变化" width="200">
            <template #default="{ row }">
              <span class="tier-from">{{ row.from_tier || '—' }}</span>
              <AppIcon name="chevron-right" :size="13" class="tier-arrow" />
              <span class="tier-to">{{ row.to_tier || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="period" label="周期" width="100" class-name="num" />
          <el-table-column label="团队累计业绩" align="right">
            <template #default="{ row }"><span class="num">{{ fmt(row.qualified_amount) }}</span></template>
          </el-table-column>
        </el-table>
      </div>
      <EmptyState v-else title="暂无晋级记录" desc="成员等级随团队累计业绩自动晋级，触发后在此留痕。" />
    </SectionCard>

    <el-dialog v-model="dlg" title="发展成员（注册时锁定上级）" width="480px">
      <el-form :model="form" label-width="86px">
        <el-form-item label="上级节点">
          <el-select v-model="form.parent_node_id" filterable style="width: 100%">
            <el-option v-for="m in members" :key="m.node_id" :label="`${m.display_name}（${m.username}）`" :value="m.node_id" />
          </el-select>
          <p class="field-hint">创建后不可修改上级节点。</p>
        </el-form-item>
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

    <el-dialog v-model="resetDlg" :title="`重置密码：${resetTarget.username || ''}`" width="440px">
      <el-form :model="resetForm" label-width="100px">
        <el-form-item label="新密码">
          <el-input v-model="resetForm.new_password" show-password placeholder="至少 8 位，含字母与数字" />
        </el-form-item>
        <el-form-item label="确认新密码"><el-input v-model="resetForm.confirm" show-password /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetDlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitReset">重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { auth, fmt, fmtTime } from '../../store'
import { passwordError } from '../../password'
import AppIcon from '../../components/AppIcon.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const tree = ref([])
const members = ref([])
const tierHistory = ref([])
const loading = ref(false)
const dlg = ref(false)
const saving = ref(false)
const form = reactive({ parent_node_id: null, username: '', password: '', display_name: '' })
const resetDlg = ref(false)
const resetTarget = reactive({ user_id: null, username: '' })
const resetForm = reactive({ new_password: '', confirm: '' })

// 纯展示：把树展开成 node_id -> 层级深度，用于缩进引导线
const depthMap = computed(() => {
  const map = new Map()
  const walk = (nodes, depth) => {
    ;(nodes || []).forEach((n) => {
      map.set(n.node_id, depth)
      walk(n.children, depth + 1)
    })
  }
  walk(tree.value, 0)
  return map
})

const totalNodes = computed(() => depthMap.value.size)

function depthOf(row) {
  return depthMap.value.get(row.node_id) || 0
}

function tierClass(tier) {
  if (tier === 'Gold') return 'is-gold'
  if (tier === 'Silver') return 'is-info'
  return ''
}

async function load() {
  loading.value = true
  try {
    const [treeRes, membersRes, tierRes] = await Promise.all([
      api.get('/members/tree'),
      api.get('/members'),
      api.get(`/tenants/${auth.tenantId}/tier-history`),
    ])
    tree.value = treeRes.data
    members.value = membersRes.data
    tierHistory.value = tierRes.data
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, { parent_node_id: members.value[0] ? members.value[0].node_id : null, username: '', password: '', display_name: '' })
  dlg.value = true
}

async function submit() {
  if (!form.parent_node_id || !form.username || !form.password) {
    ElMessage.warning('请填写完整')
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
    ElMessage.success('成员已创建，可登录成员端')
    dlg.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}

function openReset(row) {
  Object.assign(resetTarget, { user_id: row.user_id, username: row.username })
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
    await api.put(`/tenants/${auth.tenantId}/users/${resetTarget.user_id}/reset-password`, {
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

onMounted(load)
</script>

<style scoped>
.btn-icon {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.tree-cell {
  display: flex;
  align-items: baseline;
  gap: var(--sp-2);
  min-width: 0;
}

/* 层级引导线：子节点左侧一根竖线 + 轻微内缩 */
.tree-cell.is-nested {
  padding-left: var(--sp-2);
  border-left: 2px solid var(--line-strong);
}

.tree-name {
  font-weight: 600;
  color: var(--text-1);
}

.tree-user {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.tree-tags {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  margin-top: var(--sp-1);
  flex-wrap: wrap;
}

.tree-tags:empty {
  display: none;
}

.tier-from {
  color: var(--text-3);
}

.tier-arrow {
  margin: 0 var(--sp-1);
  color: var(--text-3);
}

.tier-to {
  font-weight: 600;
  color: var(--text-1);
}

.field-hint {
  margin-top: var(--sp-1);
  font-size: var(--fs-xs);
  color: var(--text-3);
  line-height: 1.5;
}

@media (max-width: 768px) {
  .tree-tags {
    margin-top: var(--sp-1);
  }
}
</style>
