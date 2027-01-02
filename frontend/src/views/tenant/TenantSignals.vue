<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">团队信号</h1>
        <p class="page-desc">
          本租户会员自助上架的信号与审核进度（只读视角）。团队长不能修改或代会员提交；分成比例属平台商务信息，此处不展示。
        </p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="load">
          <AppIcon name="refresh" :size="15" /><span class="btn-label">刷新</span>
        </el-button>
        <el-button type="primary" plain @click="$router.push('/tenant/signals')">
          <AppIcon name="signal" :size="15" /><span class="btn-label">信号源广场</span>
        </el-button>
      </div>
    </header>

    <div class="stat-grid">
      <StatTile label="会员信号" :value="rows.length" hint="本租户会员创建的全部信号" />
      <StatTile label="待审核" :value="counts.pending" tone="warn" hint="已提交，等平台审核" />
      <StatTile label="已通过" :value="counts.approved" tone="gold" hint="含已上架 / 暂停 / 下架" />
      <StatTile label="已退回" :value="counts.rejected" tone="danger" hint="需会员修改后重新提交" />
    </div>

    <SectionCard title="团队信号列表" :desc="`共 ${filtered.length} 条${filtered.length !== rows.length ? `（总计 ${rows.length}）` : ''}`">
      <div class="filter-row">
        <el-select v-model="reviewFilter" size="small" style="width: 140px">
          <el-option label="全部审核状态" value="all" />
          <el-option label="未提交" value="none" />
          <el-option label="待审核" value="pending" />
          <el-option label="已通过" value="approved" />
          <el-option label="已退回" value="rejected" />
        </el-select>
        <el-select v-model="statusFilter" size="small" style="width: 140px">
          <el-option label="全部上架状态" value="all" />
          <el-option label="草稿" value="draft" />
          <el-option label="募集中" value="raising" />
          <el-option label="运行中" value="running" />
          <el-option label="已暂停" value="paused" />
          <el-option label="已下线" value="offline" />
        </el-select>
        <el-input v-model="keyword" size="small" clearable placeholder="名称 / 编号 / master / 作者" style="width: 240px" />
      </div>

      <div class="table-wrap">
        <el-table :data="filtered" v-loading="loading" stripe size="small">
          <el-table-column label="信号" min-width="210">
            <template #default="{ row }">
              <div class="sig-cell">
                <div class="sig-name">{{ row.name }}</div>
                <div class="sig-code num">编号 {{ row.code }}</div>
                <div class="chip-row">
                  <span class="chip" :class="statusChip(row.status)">{{ STATUS_LABEL[row.status] || row.status }}</span>
                  <span class="chip" :class="reviewChip(row.review_status)">
                    {{ REVIEW_LABEL[row.review_status] || row.review_status }}
                  </span>
                  <span v-for="f in row.flags || []" :key="f" class="chip is-danger">{{ f }}</span>
                </div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="作者" min-width="140">
            <template #default="{ row }">
              <div class="bind-cell">
                <div>{{ authorName(row.owner_user_id) }}</div>
                <div class="num muted">用户 #{{ row.owner_user_id ?? '—' }}</div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="绑定" min-width="160">
            <template #default="{ row }">
              <div class="bind-cell">
                <div>{{ row.broker ? row.broker.name : '未选择券商' }}</div>
                <div class="num muted">{{ row.master_account || '未填 master 账户' }}</div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="审核进度" min-width="180">
            <template #default="{ row }">
              <div class="bind-cell">
                <div v-if="row.submitted_at" class="muted">提交 {{ fmtTime(row.submitted_at) }}</div>
                <div v-if="row.reviewed_at" class="muted">审核 {{ fmtTime(row.reviewed_at) }}</div>
                <div v-if="row.review_status === 'rejected' && row.reject_reason" class="reject">
                  退回原因：{{ row.reject_reason }}
                </div>
                <div v-if="!row.submitted_at && row.review_status !== 'rejected'" class="muted">尚未提交</div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="业绩（自动聚合）" min-width="200">
            <template #default="{ row }">
              <div v-if="row.has_stats" class="perf-cell">
                <span class="perf-item">
                  累计 <b class="num">{{ pct(row.stats.return_total) }}</b>
                </span>
                <span class="perf-item">
                  最大回撤 <b class="num">{{ pct(row.stats.max_drawdown) }}</b>
                </span>
                <span class="perf-item">
                  运行 <b class="num">{{ row.stats.running_days ?? '—' }}</b> 天
                </span>
              </div>
              <span v-else class="muted">暂无业绩数据</span>
            </template>
          </el-table-column>

          <el-table-column label="等级" width="82" align="center">
            <template #default="{ row }">
              <span class="chip">{{ row.verification_level || '—' }}</span>
            </template>
          </el-table-column>

          <el-table-column label="版本" width="72" align="center">
            <template #default="{ row }"><span class="num">v{{ row.version || 1 }}</span></template>
          </el-table-column>

          <el-table-column label="操作" width="96">
            <template #default="{ row }">
              <el-button size="small" text type="primary" @click="$router.push(`/signals/${row.id}`)">
                查看详情
              </el-button>
            </template>
          </el-table-column>

          <template #empty>
            <EmptyState
              v-if="!loading"
              :title="rows.length ? '没有符合条件的信号' : '本租户还没有会员信号'"
              :desc="
                rows.length
                  ? '调整上面的筛选条件或清空关键词再看。'
                  : '会员在「我的信号」里创建草稿并提交审核后，这里会显示其审核进度。'
              "
            />
          </template>
        </el-table>
      </div>
    </SectionCard>

    <p class="page-tip">
      团队长视角仅用于了解团队上架情况：不能编辑、提交、暂停或下架会员的信号（这些动作只由作者本人与平台完成）。
    </p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api, { errMsg } from '../../api'
import { fmtTime } from '../../store'
import AppIcon from '../../components/AppIcon.vue'
import StatTile from '../../components/StatTile.vue'
import SectionCard from '../../components/SectionCard.vue'
import EmptyState from '../../components/EmptyState.vue'

const STATUS_LABEL = { draft: '草稿', raising: '募集中', running: '运行中', paused: '已暂停', offline: '已下线' }
const REVIEW_LABEL = { none: '未提交', pending: '待审核', approved: '已通过', rejected: '已退回' }

const rows = ref([])
const members = ref([])
const loading = ref(true)
const reviewFilter = ref('all')
const statusFilter = ref('all')
const keyword = ref('')

function statusChip(st) {
  return { draft: 'is-info', raising: 'is-warn', running: 'is-ok', paused: 'is-info', offline: 'is-danger' }[st] || ''
}
function reviewChip(rs) {
  return { none: '', pending: 'is-warn', approved: 'is-ok', rejected: 'is-danger' }[rs] || ''
}
function pct(v) {
  if (v === null || v === undefined || v === '') return '—'
  const s = String(v)
  return `${s}%`
}
function authorName(uid) {
  const m = members.value.find((x) => x.user_id === uid)
  if (!m) return uid ? `用户 #${uid}` : '—'
  return m.display_name ? `${m.display_name}（${m.username}）` : m.username
}

const counts = computed(() => {
  const c = { pending: 0, approved: 0, rejected: 0 }
  for (const r of rows.value) {
    if (r.review_status === 'pending') c.pending += 1
    else if (r.review_status === 'approved') c.approved += 1
    else if (r.review_status === 'rejected') c.rejected += 1
  }
  return c
})

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return rows.value.filter((r) => {
    if (reviewFilter.value !== 'all' && r.review_status !== reviewFilter.value) return false
    if (statusFilter.value !== 'all' && r.status !== statusFilter.value) return false
    if (!kw) return true
    const hay = [
      r.name,
      r.code,
      r.master_account,
      r.broker ? r.broker.name : '',
      authorName(r.owner_user_id),
      ...(r.tags || []),
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
    return hay.includes(kw)
  })
})

async function load() {
  loading.value = true
  try {
    const [s, m] = await Promise.all([
      api.get('/tenant/signals'),
      api.get('/members').catch(() => ({ data: [] })),
    ])
    rows.value = s.data
    members.value = m.data || []
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin-bottom: var(--sp-3);
}

.sig-cell,
.bind-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.sig-name {
  font-weight: 600;
  color: var(--text-1);
  overflow-wrap: anywhere;
}

.sig-code {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.chip-row {
  display: flex;
  gap: var(--sp-1);
  flex-wrap: wrap;
  margin-top: 2px;
}

.reject {
  font-size: var(--fs-xs);
  line-height: 1.5;
  color: var(--danger);
  overflow-wrap: anywhere;
}

.perf-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 4px var(--sp-2);
  font-size: var(--fs-xs);
  color: var(--text-2);
}

.perf-item b {
  color: var(--text-1);
}

.page-tip {
  margin: 0;
  font-size: var(--fs-xs);
  line-height: 1.6;
  color: var(--text-3);
}
</style>
